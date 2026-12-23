# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Tests for pex_compare.py, ba2_extract.py and model_render.py. Standard library only (LZ4 and picture tests skip when those packages aren't installed).

  python -I tests/test_sf_pex_tools.py -v

The fixtures are our own test scripts (tests/fixtures/src), compiled with the Creation Kit compiler and packed
with Archive2 (tests/fixtures/make_fixtures.py). Nothing from the game is in them.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
FIX = os.path.join(TESTS, "fixtures")
PEX = os.path.join(FIX, "pex")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pc = load("pex_compare", os.path.join(ROOT, "pex_compare.py"))
bx = pc.ba2_extract
writer = load("ba2_writer", os.path.join(TESTS, "ba2_writer.py"))
mr = load("model_render", os.path.join(ROOT, "model_render.py"))
nw = load("nif_writer", os.path.join(TESTS, "nif_writer.py"))

try:
    import lz4.block  # noqa: F401
    HAVE_LZ4 = True
except ImportError:
    HAVE_LZ4 = False

try:
    import numpy  # noqa: F401
    from PIL import Image
    HAVE_DRAWING = True
except ImportError:
    HAVE_DRAWING = False


def run(main, *args):
    """(exit code, stdout, stderr) of a tool's main()."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(args))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


def fixture_pex(set_name, script):
    return os.path.join(PEX, set_name, "SfPexToolsTest", f"{script}.pex")


def read(path):
    with open(path, "rb") as f:
        return f.read()


def with_strings(data, changes):
    """A script's bytes with entries of its string table replaced, so every name or text that uses one changes."""
    at = 16

    def text():
        nonlocal at
        size = int.from_bytes(data[at:at + 2], "little")
        at += 2 + size
        return data[at - size:at].decode()

    for _ in range(3):  # source file, user, machine
        text()
    table = at
    at += 2
    strings = [text() for _ in range(int.from_bytes(data[table:at], "little"))]
    assert set(changes) <= set(strings), set(changes) - set(strings)
    new = [changes.get(s, s).encode() for s in strings]
    return data[:table + 2] + b"".join(len(s).to_bytes(2, "little") + s for s in new) + data[at:]


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sfpextest-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, data):
        path = os.path.join(self.tmp, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path


class PexCompare(Temp):
    def test_rebuild_of_same_source_is_same_though_bytes_differ(self):
        self.assertNotEqual(read(fixture_pex("a1", "Alpha")), read(fixture_pex("a2", "Alpha")))
        code, out, _ = run(pc.main, "compare", os.path.join(PEX, "a1"), os.path.join(PEX, "a2"))
        self.assertEqual(code, 0, out)
        self.assertIn("same: SfPexToolsTest/Alpha.pex", out)
        self.assertIn("same: SfPexToolsTest/Beta.pex", out)

    def test_changed_constant_is_reported(self):
        code, out, _ = run(pc.main, "compare", os.path.join(PEX, "a1"), os.path.join(PEX, "b"))
        self.assertEqual(code, 1)
        self.assertIn("DIFFERENT: SfPexToolsTest/Alpha.pex", out)
        self.assertIn("+         0 array_getallmatchingstructs ident:Missions, ident:::t1, str:'Reward', int:250", out)

    def test_temporaries_renumbered_by_the_compiler_still_match(self):
        """Swap two ::tempN names in the string table, as another build may number them, for every pair:
        the listing must not change. (Before the 0.1.0 review fix, 71 of Alpha's 100 swaps gave DIFFERENT.)"""
        for script in ("Alpha", "Beta"):
            data = read(fixture_pex("a1", script))
            base = pc.listing(data, "a", False)
            swaps = 0
            for i in range(21):
                for j in range(i + 1, 21):
                    a, b = b"::temp%d" % i, b"::temp%d" % j
                    pa, pb = bytes([len(a), 0]) + a, bytes([len(b), 0]) + b  # length-prefixed table entries
                    if len(a) != len(b) or pa not in data or pb not in data:
                        continue
                    swapped = data.replace(pa, b"\0\0@@").replace(pb, pa).replace(b"\0\0@@", pb)
                    with self.subTest(script=script, swap=(i, j)):
                        self.assertEqual(pc.listing(swapped, "b", False), base)
                    swaps += 1
            self.assertGreater(swaps, 40)

    def test_build_place_user_and_machine_are_not_compared(self):
        data = read(fixture_pex("a1", "Alpha"))
        other = data.replace(b"\x0c\x00<SUPPRESSED>", b"\x0c\x00amy-on-pc-02", 1)
        self.assertNotEqual(data, other)
        self.assertEqual(pc.listing(data, "a", False), pc.listing(other, "b", False))
        path = self.write("other.pex", other)
        code, out, _ = run(pc.main, "dump", path)
        self.assertIn("# not compared: source path 'Alpha.psc', user 'amy-on-pc-02'", out)

    def test_strings_differing_only_in_invalid_utf8_bytes_are_different(self):
        data = read(fixture_pex("a1", "Alpha"))
        one = data.replace(b"\x06\x00Reward", b"\x06\x00Rew\xffrd", 1)
        two = data.replace(b"\x06\x00Reward", b"\x06\x00Rew\xferd", 1)
        self.assertNotEqual(one, data)
        self.assertNotEqual(one, two)
        self.assertNotEqual(pc.listing(one, "a", False), pc.listing(two, "b", False))
        code, out, _ = run(pc.main, "dump", self.write("odd.pex", one))  # printing such a name must not crash
        self.assertEqual(code, 0, out)

    def test_json_shows_invalid_utf8_bytes_as_text_any_json_reader_accepts(self):
        data = read(fixture_pex("a1", "Alpha"))
        for side, byte in (("one", b"\xff"), ("two", b"\xfe")):
            self.write(os.path.join(side, "Alpha.pex"), data.replace(b"\x06\x00Reward", b"\x06\x00Rew" + byte + b"rd", 1))
        code, out, _ = run(pc.main, "compare", os.path.join(self.tmp, "one"), os.path.join(self.tmp, "two"), "--json")
        self.assertEqual(code, 1, out)
        doc = json.loads(out)
        json.dumps(doc, ensure_ascii=False).encode("utf-8")  # strict readers (serde_json, System.Text.Json) refuse a lone surrogate
        diff = "\n".join(doc["scripts"][0]["diff"])
        self.assertIn("Rew\\xffrd", diff)
        self.assertIn("Rew\\xferd", diff)

    def test_two_files_matching_one_name_are_reported_not_compared(self):
        d = os.path.join(self.tmp, "dup")
        os.makedirs(os.path.join(d, "Scripts", "SfPexToolsTest"))
        os.makedirs(os.path.join(d, "SfPexToolsTest"))
        shutil.copy(fixture_pex("a1", "Alpha"), os.path.join(d, "SfPexToolsTest", "Alpha.pex"))
        shutil.copy(fixture_pex("a2", "Alpha"), os.path.join(d, "Scripts", "SfPexToolsTest", "Alpha.pex"))
        shutil.copy(fixture_pex("a2", "Beta"), os.path.join(d, "SfPexToolsTest", "Beta.pex"))
        code, out, _ = run(pc.main, "compare", d, os.path.join(PEX, "a1"))
        self.assertEqual(code, 2)
        self.assertIn("DUPLICATE: ", out)
        self.assertIn("more than one file matches this name", out)
        self.assertIn("same: SfPexToolsTest/Beta.pex", out)
        code, out, _ = run(pc.main, "compare", d, os.path.join(PEX, "a1"), "--json")
        self.assertEqual(json.loads(out)["counts"], {"duplicate": 1, "same": 1})

    def test_archive_details_reach_the_compare_log(self):
        logf = os.path.join(self.tmp, "c.log")
        run(pc.main, "compare", os.path.join(FIX, "a1.ba2"), os.path.join(PEX, "a2"), "--log", logf)
        with open(logf, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("type GNRL, 2 files, compression zlib", text)
        self.assertIsNone(bx.LOG)

    def test_comment_only_change_needs_ignore_debug(self):
        code, out, _ = run(pc.main, "compare", fixture_pex("a1", "Beta"), fixture_pex("b", "Beta"))
        self.assertEqual(code, 1)
        self.assertIn("debug function", out)
        code, out, _ = run(pc.main, "compare", fixture_pex("a1", "Beta"), fixture_pex("b", "Beta"), "--ignore-debug")
        self.assertEqual(code, 0, out)

    def test_dump_shows_starfield_features(self):
        code, out, _ = run(pc.main, "dump", fixture_pex("a1", "Alpha"))
        self.assertEqual(code, 0)
        for text in ("pex 3.12 game 4", "struct Mission", "guard CountGuard", "lock_guards ident:CountGuard",
                     "try_lock_guards", "array_getallmatchingstructs",
                     "debug structorder SfPexToolsTest:Alpha.Mission ['Name', 'Reward', 'Weight', 'Done']"):
            self.assertIn(text, out)

    def test_dump_of_state_and_property_groups(self):
        code, out, _ = run(pc.main, "dump", fixture_pex("a1", "Beta"))
        self.assertEqual(code, 0)
        self.assertIn("state 'full'", out.lower())
        self.assertIn("debug propertygroup SfPexToolsTest:Beta.'Settings'", out)

    def test_cut_off_file_is_unreadable(self):
        path = self.write("cut.pex", read(fixture_pex("a1", "Alpha"))[:900])
        code, out, _ = run(pc.main, "dump", path)
        self.assertEqual(code, 2)
        self.assertIn("UNREADABLE", out)
        self.assertIn("ends early", out)

    def test_not_a_pex_and_skyrim(self):
        code, out, _ = run(pc.main, "dump", self.write("x.pex", b"hello world, not a script"))
        self.assertEqual(code, 2)
        self.assertIn("not a compiled Papyrus script", out)
        code, out, _ = run(pc.main, "dump", self.write("s.pex", bytes.fromhex("FA57C0DE") + b"\0" * 20))
        self.assertEqual(code, 2)
        self.assertIn("Skyrim", out)

    def test_unreadable_script_inside_compare(self):
        d1 = os.path.join(self.tmp, "one")
        d2 = os.path.join(self.tmp, "two")
        shutil.copytree(os.path.join(PEX, "a1"), d1)
        shutil.copytree(os.path.join(PEX, "a2"), d2)
        with open(os.path.join(d2, "SfPexToolsTest", "Beta.pex"), "r+b") as f:
            f.truncate(100)
        code, out, _ = run(pc.main, "compare", d1, d2)
        self.assertEqual(code, 2)
        self.assertIn("same: SfPexToolsTest/Alpha.pex", out)
        self.assertIn("UNREADABLE: SfPexToolsTest/Beta.pex", out)

    def test_only_in_one_side(self):
        d = os.path.join(self.tmp, "partial", "SfPexToolsTest")
        os.makedirs(d)
        shutil.copy(fixture_pex("a2", "Alpha"), d)
        code, out, _ = run(pc.main, "compare", os.path.join(PEX, "a1"), os.path.join(self.tmp, "partial"))
        self.assertEqual(code, 1)
        self.assertIn("ONLY IN first: SfPexToolsTest/Beta.pex", out)

    def test_file_against_folder_is_refused(self):
        code, _, err = run(pc.main, "compare", fixture_pex("a1", "Alpha"), os.path.join(PEX, "a2"))
        self.assertEqual(code, 2)
        self.assertIn("extract it first", err)

    def test_empty_folders_are_not_a_pass(self):
        os.makedirs(os.path.join(self.tmp, "e1"))
        os.makedirs(os.path.join(self.tmp, "e2"))
        code, _, err = run(pc.main, "compare", os.path.join(self.tmp, "e1"), os.path.join(self.tmp, "e2"))
        self.assertEqual(code, 2)
        self.assertIn("no .pex files", err)

    def test_missing_path(self):
        code, _, err = run(pc.main, "compare", os.path.join(self.tmp, "nope"), os.path.join(PEX, "a1"))
        self.assertEqual(code, 2)
        self.assertIn("no such file or folder", err)

    def test_ba2_against_ba2_and_folder(self):
        code, out, _ = run(pc.main, "compare", os.path.join(FIX, "a1.ba2"), os.path.join(FIX, "b.ba2"),
                           "--ignore-debug")
        self.assertEqual(code, 1)
        self.assertIn("different: sfpextoolstest/alpha.pex", out.lower())  # Archive2 stores names in lower case
        self.assertIn("same: sfpextoolstest/beta.pex", out.lower())
        code, out, _ = run(pc.main, "compare", os.path.join(FIX, "a1.ba2"), os.path.join(PEX, "a2"))
        self.assertEqual(code, 0, out)

    @unittest.skipUnless(HAVE_LZ4, "lz4 not installed")
    def test_lz4_archive_against_folder(self):
        files = [(f"Scripts\\SfPexToolsTest\\{s}.pex", read(fixture_pex("a2", s))) for s in ("Alpha", "Beta")]
        ba2 = self.write("lz4.ba2", writer.gnrl(files, version=3, method="lz4"))
        code, out, _ = run(pc.main, "compare", ba2, os.path.join(PEX, "a1"))
        self.assertEqual(code, 0, out)

    def test_json_output(self):
        code, out, _ = run(pc.main, "compare", os.path.join(PEX, "a1"), os.path.join(PEX, "b"), "--json")
        self.assertEqual(code, 1)
        doc = json.loads(out)
        self.assertEqual(doc["exit_code"], 1)
        self.assertEqual(doc["counts"], {"different": 2})
        self.assertEqual({s["script"] for s in doc["scripts"]}, {"SfPexToolsTest/Alpha.pex", "SfPexToolsTest/Beta.pex"})

    def test_log_file(self):
        logf = os.path.join(self.tmp, "run.log")
        code, _, _ = run(pc.main, "compare", os.path.join(PEX, "a1"), os.path.join(PEX, "a2"), "--log", logf)
        self.assertEqual(code, 0)
        with open(logf, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("pex 3.12 game 4", text)
        self.assertIn("compared SfPexToolsTest/Alpha.pex: same", text)

    def test_bad_arguments(self):
        self.assertEqual(run(pc.main)[0], 2)
        self.assertEqual(run(pc.main, "compare", "only-one")[0], 2)
        self.assertEqual(run(pc.main, "--version")[0], 0)


class ArrayType(unittest.TestCase):
    """The compiler stores the type in `akThings is Form[]` as value type 8; before 0.3.0 such a script was UNREADABLE."""
    SHELF = os.path.join(PEX, "array-type", "SfPexToolsTest", "Shelf.pex")

    def test_dump_shows_the_array_types(self):
        code, out, _ = run(pc.main, "dump", self.SHELF)
        self.assertEqual(code, 0, out)
        tested = [line.split("ident:akThings, ")[1] for line in out.splitlines() if " is ident:" in line]
        self.assertEqual(tested, ["ident:sfpextoolstest:shelf#slot[]", "ident:form[]"])

    def test_compare_sees_a_changed_array_type(self):
        data = read(self.SHELF)
        changed = data.replace(b"\x06\x00form[]", b"\x07\x00actor[]", 1)
        self.assertNotEqual(data, changed)
        self.assertNotEqual(pc.listing(data, "a", False), pc.listing(changed, "b", False))

    def test_summary_reads_it(self):
        code, out, _ = run(pc.main, "summary", self.SHELF)
        self.assertEqual(code, 0, out)
        self.assertIn("  function Int Count(Var[] akThings)", out.splitlines())


class Summary(Temp):
    """`summary` on tests/fixtures/src/summary: PexDoor extends PexDoorBase, so the expected lines can be read there."""
    DOORS = os.path.join(PEX, "summary")

    def test_folder_lists_every_script_after_one_total(self):
        code, out, err = run(pc.main, "summary", self.DOORS)
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[0], "2 scripts, 4 events, 3 functions, 3 calls to their own functions, 12 calls to others")
        self.assertEqual(lines[2], "       2  quest.SetStage  (in 1 script)")  # the most called function first
        text = """\
SfPexToolsTest/PexDoor.pex: SfPexToolsTest:PexDoor extends SfPexToolsTest:PexDoorBase
  property quest DoorQuest
  variable Int[] Codes
  event Actor.OnLocationChange(actor akSender, location akOldLoc, location akNewLoc)
    ObjectReference.MoveTo
    SfPexToolsTest:PexDoorBase.Note
  event OnLoad()
    game.GetPlayer
    ObjectReference.RegisterForRemoteEvent
    ObjectReference.StartTimer
  event OnTimer(Int aiTimerID)
    ObjectReference.SetOpen
    quest.SetStage  x2
  event OnActivate(objectreference akActionRef)  (state Locked)
    SfPexToolsTest:PexDoorBase.Note
  function CleanUp()
    SfPexToolsTest:PexDoorBase.CleanUp
    ObjectReference.GetFormID
    debug.ExecuteConsole

SfPexToolsTest/PexDoorBase.pex: SfPexToolsTest:PexDoorBase extends ObjectReference
  property Float Delay = 0.1
  property ObjectReference Marker
  property Int OpenStage = 20  const
  function CleanUp()
    ObjectReference.DisableNoWait
    ObjectReference.Delete
  function Note(String asText)
    debug.Trace
"""
        self.assertTrue(out.endswith(text), out)

    def test_defaults_states_and_property_code(self):
        code, out, _ = run(pc.main, "summary", os.path.join(FIX, "a1.ba2"))
        self.assertEqual(code, 0)
        for line in ('  property String Label = "alpha"', "  property Int MaxCount = 5  const", "  property Int Limit = 3",
                     "  variable Int SeenCount = 0", "  property get Seen", "  function Note(String asName)  (state Full)"):
            self.assertIn(line, out.splitlines())

    def test_a_read_only_property_shows_its_value(self):
        """The compiler keeps an AutoReadOnly value in the property's Get function. A Get that does more has no value to
        show, and neither has a property that can also be set."""
        sign = os.path.join(PEX, "read-only")
        code, out, _ = run(pc.main, "summary", sign)
        self.assertEqual(code, 0)
        self.assertEqual([line[11:] for line in out.splitlines() if line.startswith("  property ") and " get " not in line
                          and " set " not in line],
                         ['String Blank = ""', "Int Height = 5  const", "Int Hooks", "Int Lines = -3", "Bool Lit = True",
                          "Int Nails", "form Nothing", "Int Screws", "Float Share = 0.1", "Float Whole = 2.0",
                          'String Words = "Mind the \\"gap\\""'])
        found = json.loads(run(pc.main, "summary", sign, "--json")[1])["scripts"][0]["objects"][0]["properties"]
        self.assertEqual({p["name"]: p["default"] for p in found if not p["auto"]},
                         {"Blank": "", "Hooks": None, "Lines": -3, "Lit": True, "Nails": None, "Nothing": None,
                          "Screws": None, "Share": 0.1, "Whole": 2.0, "Words": 'Mind the "gap"'})

    def test_one_script_alone_does_not_guess_what_its_parent_has(self):
        code, out, _ = run(pc.main, "summary", os.path.join(self.DOORS, "SfPexToolsTest", "PexDoor.pex"))
        self.assertEqual(code, 0)
        self.assertIn("(? is a property of a parent script that wasn't read)", out)
        self.assertIn("    ?.MoveTo", out.splitlines())

    def test_calls_shows_what_each_call_is_made_on_and_with(self):
        code, out, _ = run(pc.main, "summary", self.DOORS, "--calls", "setopen, Quest.SetStage,CleanUp,executeconsole")
        self.assertEqual(code, 0)
        self.assertEqual(out, """\
2 scripts, 5 matching calls in 2 functions of 1 script

SfPexToolsTest/PexDoor.pex
  event OnTimer(Int aiTimerID)
    SetOpen((aiTimerID > 1) && (Codes.Length > 2))  [ObjectReference.SetOpen]
    DoorQuest.SetStage(OpenStage + (Codes[aiTimerID] * 2))  [quest.SetStage]
    DoorQuest.SetStage(100)  [quest.SetStage]
  function CleanUp()
    Parent.CleanUp()  [SfPexToolsTest:PexDoorBase.CleanUp]
    debug.ExecuteConsole("prid " + GetFormID())  [debug.ExecuteConsole]
""")

    def test_two_versions_of_a_script_each_know_their_own_functions(self):
        """The options of a download. Only the second version has Again, and calls it."""
        for option, version in (("A", "details"), ("B", "details-changed")):
            shutil.copytree(os.path.join(PEX, version), os.path.join(self.tmp, "mod", option))
        code, out, _ = run(pc.main, "summary", os.path.join(self.tmp, "mod"), "--calls", "Again", "--json")
        self.assertEqual((code, [(c["script"], c["own"]) for m in json.loads(out)["matches"] for c in m["calls"]]),
                         (0, [("SfPexToolsTest:Lamp", True)]))

    def test_calls_names_the_same_function_on_other_types(self):
        """Form has GetFormID and ObjectReference inherits it, which only the game's scripts show."""
        code, out, _ = run(pc.main, "summary", self.DOORS, "--calls", "Form.GetFormID,quest.SetStage")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[:2], ["2 scripts, 2 matching calls in 1 function of 1 script",
                                                "not shown, because they are on other types: ObjectReference.GetFormID"])
        doc = json.loads(run(pc.main, "summary", self.DOORS, "--calls", "Form.SetStage", "--json")[1])
        self.assertEqual((doc["matches"], doc["other_types"]), ([], [{"script": "quest", "function": "SetStage", "count": 2}]))

    def test_calls_refs_finds_moves_disables_and_deletes(self):
        code, out, _ = run(pc.main, "summary", self.DOORS, "--calls", "refs")
        self.assertEqual(code, 0)
        self.assertEqual([line.split("(")[0].strip() for line in out.splitlines() if line.startswith("    ")],
                         ["Marker.MoveTo", "Marker.DisableNoWait", "Marker.Delete"])

    def test_calls_refs_finds_docking_and_snapping_into_furniture(self):
        door = read(os.path.join(self.DOORS, "SfPexToolsTest", "PexDoor.pex"))
        for name in ("InstantDock", "InstantUndock", "TryToInstantDock", "SnapIntoInteraction"):
            path = self.write("PexDoor.pex", with_strings(door, {"MoveTo": name}))
            out = run(pc.main, "summary", path, "--calls", "refs")[1]
            self.assertIn(f".{name}(akSender", out)

    def test_calls_shows_the_start_of_a_long_call(self):
        """`--calls` lists calls and compares nothing, so the first 497 characters are enough."""
        door = read(os.path.join(self.DOORS, "SfPexToolsTest", "PexDoor.pex"))
        for size, shown in ((492, 'Note("' + "x" * 492 + '")'), (493, 'Note("' + "x" * 491 + "..."),
                            (9000, 'Note("' + "x" * 491 + "...")):
            with self.subTest(size=size):
                path = self.write("PexDoor.pex", with_strings(door, {"moved": "x" * size}))
                out = run(pc.main, "summary", path, "--calls", "Note")[1]
                self.assertIn(f"\n    {shown}  [", out)
                doc = json.loads(run(pc.main, "summary", path, "--calls", "Note", "--json")[1])
                self.assertIn(shown, [c["text"] for m in doc["matches"] for c in m["calls"]])

    def test_calls_with_no_match_and_with_no_name(self):
        code, out, _ = run(pc.main, "summary", self.DOORS, "--calls", "NoSuchFunction")
        self.assertEqual((code, out), (0, "2 scripts, 0 matching calls in 0 functions of 0 scripts\n"))
        code, _, err = run(pc.main, "summary", self.DOORS, "--calls", " ,")
        self.assertEqual(code, 2)
        self.assertIn("at least one function name", err)

    def test_json(self):
        code, out, _ = run(pc.main, "summary", self.DOORS, "--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["exit_code"], doc["counts"], doc["problems"]), (0, 0, {"read": 2}, []))
        self.assertEqual(doc["calls"][0], {"script": "quest", "function": "SetStage", "count": 2, "in_scripts": 1})
        door, base = (s["objects"][0] for s in doc["scripts"])
        self.assertEqual(base["properties"][0],
                         {"name": "Delay", "type": "Float", "auto": True, "default": 0.1, "const": False})
        timer = next(f for f in door["functions"] if f["name"] == "OnTimer")
        self.assertEqual((timer["kind"], timer["params"]), ("event", [{"name": "aiTimerID", "type": "Int"}]))
        self.assertEqual(timer["calls"][1], {"script": "quest", "function": "SetStage", "count": 2, "own": False})
        # The total is the sum of what the functions show.
        self.assertEqual(sum(c["count"] for c in doc["calls"]),
                         sum(c["count"] for o in (door, base) for f in o["functions"] for c in f["calls"] if not c["own"]))
        code, out, _ = run(pc.main, "summary", self.DOORS, "--json", "--calls", "Delete")
        self.assertEqual([c["text"] for m in json.loads(out)["matches"] for c in m["calls"]], ["Marker.Delete()"])

    def test_unreadable_and_duplicate_scripts_are_named_and_the_rest_still_listed(self):
        d = os.path.join(self.tmp, "mixed")
        shutil.copytree(os.path.join(PEX, "a1"), d)
        os.makedirs(os.path.join(d, "Scripts", "SfPexToolsTest"))
        shutil.copy(fixture_pex("a2", "Alpha"), os.path.join(d, "Scripts", "SfPexToolsTest"))
        self.write(os.path.join("mixed", "Cut.pex"), read(fixture_pex("a1", "Alpha"))[:900])
        code, out, _ = run(pc.main, "summary", d)
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("3 scripts: 1 duplicate, 1 read, 1 unreadable, 0 events"), out)
        self.assertIn("UNREADABLE: Cut.pex  (", out)
        self.assertIn("DUPLICATE: SfPexToolsTest/Alpha.pex  (more than one file", out)
        self.assertIn("SfPexToolsTest/Beta.pex: SfPexToolsTest:Beta extends ScriptObject", out)
        self.assertEqual(json.loads(run(pc.main, "summary", d, "--json")[1])["counts"],
                         {"duplicate": 1, "read": 1, "unreadable": 1})

    def test_nothing_to_summarize(self):
        code, _, err = run(pc.main, "summary", self.tmp)
        self.assertEqual(code, 2)
        self.assertIn("no .pex files", err)

    def test_control_characters_in_names_and_text_are_shown_escaped(self):
        data = read(os.path.join(self.DOORS, "SfPexToolsTest", "PexDoor.pex"))
        path = self.write("PexDoor.pex", data.replace(b"\x06\x00Locked", b"\x06\x00l\x1b[1md", 1).replace(b"Codes", b"C\r\nes"))
        for extra in ((), ("--calls", "Note")):
            code, out, _ = run(pc.main, "summary", path, *extra)
            self.assertEqual(code, 0)
            self.assertNotIn("\x1b", out)
            self.assertNotIn("\r", out)
        self.assertIn('Note("l\\x1b[1md")', out)


class SummaryAgainst(Temp):
    """`summary --against`: src/summary-changed is a changed copy of src/summary, so the expected lines can be read there."""
    OLD, NEW, OPTIMIZED = (os.path.join(PEX, n) for n in ("summary", "summary-changed", "summary-changed-optimized"))

    def door(self, where):
        return os.path.join(where, "SfPexToolsTest", "PexDoor.pex")

    def test_lists_only_real_changes(self):
        code, out, err = run(pc.main, "summary", self.NEW, "--against", self.OLD)
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(out, """\
3 scripts: 1 changed, 1 new, 1 changed only in Debug.Trace calls

CHANGED: SfPexToolsTest/PexDoor.pex
  - state Locked
  + property globalvariable KeepOpen
  + struct member Int Visit.Count = 1
  + guard DoorGuard
  changed event Actor.OnLocationChange(actor akSender, location akOldLoc, location akNewLoc)
    the same calls: a value, a condition or the order changed
  changed function CleanUp()
    + IsDisabled()  [ObjectReference.IsDisabled]
  added function Bool Knock(Int aiTimes)
    + Note("Knock")  [SfPexToolsTest:PexDoorBase.Note]
  changed event OnTimer(Int aiTimerID)
    - DoorQuest.SetStage(100)  [quest.SetStage]
    + KeepOpen.GetValue()  [globalvariable.GetValue]
    + DoorQuest.SetStage(200)  [quest.SetStage]
  removed event OnActivate(objectreference akActionRef)  (state Locked)
    - Note("Locked")  [SfPexToolsTest:PexDoorBase.Note]
  1 function changed only in Debug.Trace calls

ONLY TRACES: SfPexToolsTest/PexDoorBase.pex
  2 functions changed only in Debug.Trace calls

NEW: SfPexToolsTest/Window.pex
""")

    def test_the_other_way_round_swaps_added_and_removed(self):
        code, out, _ = run(pc.main, "summary", self.OLD, "--against", self.NEW)
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("2 scripts: 1 changed, 1 changed only in Debug.Trace calls (1 script only in the original)\n"), out)
        for line in ("  - guard DoorGuard", "  removed function Bool Knock(Int aiTimes)",
                     "  added event OnActivate(objectreference akActionRef)  (state Locked)"):
            self.assertIn(line, out.splitlines())

    def test_only_trace_calls_changed_is_not_a_change(self):
        """OnLoad gained a trace, a condition around nothing but a trace, and the code that builds their text."""
        new, old = [], []
        pc.read_pex_bytes(read(self.door(self.NEW)), "new", new)
        pc.read_pex_bytes(read(self.door(self.OLD)), "old", old)
        new, old = (next(f for f in o[0]["functions"] if f["name"] == "OnLoad") for o in (new, old))
        self.assertGreater(len(new["code"]), len(old["code"]) + 10)
        self.assertEqual(pc._comparable(new | {"code": pc._settled(new)}), pc._comparable(old | {"code": pc._settled(old)}))

    def test_the_number_of_a_temporary_that_nothing_sets_is_not_a_change(self):
        """`Return Warn(asText)` in a BetaOnly function, compiled with -release: the call to the DebugOnly function Warn
        is gone and what it returned is still read. The variable's number depends on the rest of the script."""
        def lines(name, returns="Bool"):
            return pc._comparable({"params": [], "locals": [(name, returns), ("::temp1", "Int"), ("Count", "Int")], "code": [
                ("iadd", [("ident", "::temp1"), ("ident", "Count"), ("int", 1)]),
                ("assign", [("ident", "Count"), ("ident", "::temp1")]), ("return", [("ident", name)])]})
        self.assertEqual(lines("::temp5"), lines("::temp12"))
        self.assertNotEqual(lines("::temp5"), lines("::temp12", "Int"))
        self.assertNotEqual(lines("::temp5"), lines("::temp1"))

    def test_a_script_changed_only_in_trace_calls_exits_0(self):
        new, old = (os.path.join(where, "SfPexToolsTest", "PexDoorBase.pex") for where in (self.NEW, self.OLD))
        self.assertEqual(run(pc.main, "summary", new, "--against", old)[:2], (0, """\
1 script: 1 changed only in Debug.Trace calls

ONLY TRACES: PexDoorBase.pex
  2 functions changed only in Debug.Trace calls
"""))

    def test_a_changed_default_is_shown(self):
        old = os.path.join(self.OLD, "SfPexToolsTest", "PexDoorBase.pex")
        data = read(old)
        self.assertEqual(data.count(b"\x03\x14\x00\x00\x00"), 1)  # the whole number 20
        new = self.write("PexDoorBase.pex", data.replace(b"\x03\x14\x00\x00\x00", b"\x03\x1e\x00\x00\x00"))
        self.assertEqual(run(pc.main, "summary", new, "--against", old)[:2], (1, """\
1 script: 1 changed

CHANGED: PexDoorBase.pex
  - property Int OpenStage = 20  const
  + property Int OpenStage = 30  const
"""))

    def test_a_changed_read_only_value_is_shown(self):
        old = os.path.join(PEX, "read-only", "SfPexToolsTest", "Sign.pex")
        new = self.write("Sign.pex", with_strings(read(old), {'Mind the "gap"': "Mind the step"}))
        code, out, _ = run(pc.main, "summary", new, "--against", old)
        self.assertEqual(code, 1)
        self.assertIn('  - property String Words = "Mind the \\"gap\\""\n  + property String Words = "Mind the step"\n', out)

    def test_two_files_that_differ_only_in_the_scripts_name(self):
        old = os.path.join(self.OLD, "SfPexToolsTest", "PexDoorBase.pex")
        new = self.write("Gate.pex", with_strings(read(old), {"SfPexToolsTest:PexDoorBase": "SfPexToolsTest:Gate"}))
        self.assertEqual(run(pc.main, "summary", new, "--against", old)[:2], (1, """\
1 script: 1 changed

CHANGED: Gate.pex
  - script SfPexToolsTest:PexDoorBase
  + script SfPexToolsTest:Gate
"""))

    def test_two_script_names_are_two_types(self):
        """What names the script's own type shows as changed too, with both names, and hides nothing."""
        old = os.path.join(PEX, "details", "SfPexToolsTest", "Lamp.pex")
        new = self.write("Gate.pex", with_strings(read(old), {"SfPexToolsTest:Lamp": "SfPexToolsTest:Gate",
                                                              "IsDisabled": "IsDeleted"}))
        code, out, _ = run(pc.main, "summary", new, "--against", old)
        self.assertEqual(code, 1)
        self.assertIn("  - script SfPexToolsTest:Lamp\n  + script SfPexToolsTest:Gate\n", out)
        self.assertIn("    - Blink(2.0, (left > 1) || akRef.IsDisabled())  [SfPexToolsTest:Lamp.Blink]\n", out)
        self.assertIn("    + Blink(2.0, (left > 1) || akRef.IsDeleted())  [SfPexToolsTest:Gate.Blink]\n", out)
        for sign, name in (("-", "Lamp"), ("+", "Gate")):  # a call that nobody touched, in the same function
            self.assertRegex(out, rf"\n    \{sign} Blink\(5\.0.*\[SfPexToolsTest:{name}\.Blink\]\n")

    def test_the_compilers_optimizer_changes_nothing(self):
        code, out, _ = run(pc.main, "compare", self.NEW, self.OPTIMIZED)
        self.assertIn("DIFFERENT: SfPexToolsTest/Window.pex", out)
        self.assertEqual(run(pc.main, "summary", self.NEW, "--against", self.OPTIMIZED)[:2], (0, "3 scripts: 3 the same\n"))

    def test_every_changed_value_name_and_operator_is_seen(self):
        """One change at a time in Window's code, compiled both ways: none may be taken for the optimizer's doing."""
        swaps = {"cmp_gt": "cmp_ge", "cmp_lt": "cmp_le", "cmp_eq": "cmp_lt", "iadd": "isub", "jmpf": "jmpt", "jmpt": "jmpf"}
        for where in (self.NEW, self.OPTIMIZED):
            objects = []
            pc.read_pex_bytes(read(os.path.join(where, "SfPexToolsTest", "Window.pex")), "w", objects)
            fn = next(f for f in objects[0]["functions"] if f["name"] == "Check")

            def comparable(code):
                return pc._comparable(fn | {"code": pc._settled(fn | {"code": code})})

            base, tried = comparable(fn["code"]), 0
            for i, (op, args) in enumerate(fn["code"]):
                changed = [(swaps[op], args)] if op in swaps else []
                for n, (kind, v) in enumerate(args):
                    if kind == "int" and not (op in pc.JUMPS and n == pc.JUMPS[op]):
                        changed.append((op, args[:n] + [(kind, 0 if v else 1)] + args[n + 1:]))
                    if kind == "ident" and not v.startswith("::"):
                        changed.append((op, args[:n] + [(kind, v + "2")] + args[n + 1:]))
                for new in changed:
                    with self.subTest(where=os.path.basename(where), number=i, op=op, new=new):
                        tried += 1
                        self.assertNotEqual(comparable(fn["code"][:i] + [new] + fn["code"][i + 1:]), base)
            self.assertGreater(tried, 40)

    def test_small_changes_that_are_easy_to_miss(self):
        """The original is compiled with the optimizer and the changed copy without it. Flash, Check, Look and Count are
        the same in both: Look keeps a result that nothing reads, Flash passes whole numbers as Floats next to
        conditions (a && b), also in a loop, Check has a = a && b, and Count declares `Int i` twice, which the compiler
        numbers after Again's. Report changed only its trace text. Announce builds that text up in a variable, which
        shows as a change (a known limit). Begin calls the Start of another type."""
        new, old = (os.path.join(PEX, name) for name in ("details-changed", "details"))
        code, out, err = run(pc.main, "summary", new, "--against", old)
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(out, """\
1 script: 1 changed

CHANGED: SfPexToolsTest/Lamp.pex
  - property Bool bOpen  (flags (2, 7))
  + property Bool bOpen  (flags (0, 7))
  - state Done
  added function Again(Int aiCount)
    + SetScale(I)  [ObjectReference.SetScale]  x2
  changed function Announce()
    the same calls: a value, a condition or the order changed
  changed function Begin(form akForm)
    - akForm.Start()  [quest.Start]
    + akForm.Start()  [scene.Start]
  changed function Forget(ObjectReference akRef)
    - akRef.MoveTo(tempRef, 0.0, 0.0, 0.0, True, False)  [ObjectReference.MoveTo]
    + akRef.MoveTo(tempLast, 0.0, 0.0, 0.0, True, False)  [ObjectReference.MoveTo]
  changed function Remember(ObjectReference akRef)
    the same calls: a value, a condition or the order changed
  added function Repeat()
    + Again(2)  [SfPexToolsTest:Lamp.Again]
  changed function Int Twice(Int aiCount)  global
    was function Int Twice(Int aiCount)
  1 function changed only in Debug.Trace calls
""")
        doc = json.loads(run(pc.main, "summary", new, "--against", old, "--json")[1])
        self.assertEqual([f["name"] for f in doc["scripts"][0]["functions"] if f["global"]], ["Twice"])

    def test_a_property_called_temp_something_keeps_its_name(self):
        """Its variable, ::tempRef_var, is not one of the compiler's own (::temp0)."""
        old, new = (run(pc.main, "dump", fixture_pex(name, "Lamp"), "--ignore-debug")[1] for name in ("details", "details-changed"))
        self.assertIn("assign ident:::tempRef_var, ident:akRef", old)
        self.assertNotIn("assign ident:::tempRef_var, ident:akRef", new)
        self.assertIn("assign ident:::tempLast_var, ident:akRef", new)
        self.assertIn("callmethod ident:IsEnabled, ident:self, ident:::t", old)

    def test_a_call_that_no_script_read_has_keeps_its_script(self):
        """A function that a script extender adds: every parent was read, and none has it."""
        objects = []
        for name in ("PexDoor", "PexDoorBase"):
            pc.read_pex_bytes(read(os.path.join(self.OLD, "SfPexToolsTest", f"{name}.pex")), name, objects)
        objects[1]["extends"] = ""
        pc._add_calls(objects, False)
        calls = {(c["script"], c["function"], c["own"]) for fn in objects[0]["functions"] for c in fn["calls"]}
        self.assertNotIn("", {script for script, _, _ in calls})
        self.assertIn(("quest", "SetStage", False), calls)

    def test_a_damaged_original_is_named(self):
        cut = self.write("cut.pex", read(self.door(self.OLD))[:700])
        code, out, _ = run(pc.main, "summary", self.door(self.NEW), "--against", cut)
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("1 script: 1 unreadable\n\nUNREADABLE: PexDoor.pex  (" + cut), out)

    def test_a_damaged_original_that_matches_no_script_is_named(self):
        """It has only its path to go by, so the script it belongs to looks new."""
        old = os.path.join(self.tmp, "old")
        shutil.copytree(self.OLD, old)
        os.remove(self.door(old))
        cut = self.write(os.path.join("old", "backup.pex"), read(self.door(self.OLD))[:700])
        code, out, _ = run(pc.main, "summary", self.NEW, "--against", old)
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("4 scripts: 2 new, 1 changed only in Debug.Trace calls, 1 unreadable\n"), out)
        self.assertIn(f"UNREADABLE: backup.pex  ({cut}", out)
        doc = json.loads(run(pc.main, "summary", self.NEW, "--against", old, "--json")[1])
        self.assertEqual((doc["exit_code"], doc["only_in_original"]), (2, []))

    def test_an_original_held_twice_that_matches_no_script_is_named(self):
        """Neither file is read, because both match one name, so the script inside them looks new."""
        for name in ("door1.pex", "Scripts/door1.pex"):
            self.write(os.path.join("old", name), read(self.door(self.OLD)))
        new, old = self.door(self.NEW), os.path.join(self.tmp, "old")
        code, out, _ = run(pc.main, "summary", new, "--against", old)
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("2 scripts: 1 new, 1 duplicate\n"), out)
        self.assertIn("\nDUPLICATE: door1.pex  (more than one file matches this name: ", out)
        doc = json.loads(run(pc.main, "summary", new, "--against", old, "--json")[1])
        self.assertEqual((doc["exit_code"], doc["only_in_original"]), (2, []))
        self.assertEqual([s["status"] for s in doc["scripts"]], ["new", "duplicate"])

    def test_a_damaged_script_is_not_a_duplicate(self):
        """The damaged file has only its path to go by, and that is the name inside another file."""
        for side in ("new", "old"):
            self.write(os.path.join(side, "SfPexToolsTest", "PexDoor.pex"), read(self.door(self.OLD))[:700])
            self.write(os.path.join(side, "copy.pex"), read(self.door(self.OLD)))
        new, old = os.path.join(self.tmp, "new"), os.path.join(self.tmp, "old")
        for a, b, count in ((new, self.OLD, 1), (self.door(self.OLD), old, 1), (new, old, 2)):
            with self.subTest(a=a, b=b):
                code, out, _ = run(pc.main, "summary", a, "--against", b)
                self.assertEqual(code, 2)
                self.assertTrue(out.startswith(f"{count + 1} scripts: 1 the same, {count} unreadable"), out)
                self.assertEqual(out.count("\nUNREADABLE: SfPexToolsTest/PexDoor.pex  ("), count, out)

    def test_a_script_in_which_two_names_are_the_same_is_refused(self):
        """One of the two could hide a change in the other. The compiler never makes such a script."""
        base, door = (os.path.join(self.OLD, "SfPexToolsTest", f"{n}.pex") for n in ("PexDoorBase", "PexDoor"))
        lamp, window = fixture_pex("details", "Lamp"), os.path.join(self.NEW, "SfPexToolsTest", "Window.pex")
        for path, changes, what in ((base, {"CleanUp": "note"}, "functions called note"),
                                    (base, {"Delay": "OpenStage"}, "properties called OpenStage"),
                                    (base, {"::Delay_var": "::Marker_var"}, "variables called ::Marker_var")):
            with self.subTest(what=what):
                bad = self.write("bad.pex", with_strings(read(path), changes))
                error = f"({bad}: it has two {what}, which the compiler never makes, so a change could be hidden; " \
                        "use compare, which compares every instruction)"
                for new, old in ((bad, path), (path, bad)):
                    code, out, err = run(pc.main, "summary", new, "--against", old)
                    self.assertEqual((code, err), (2, ""))
                    self.assertEqual(out, f"1 script: 1 unreadable\n\nUNREADABLE: {os.path.basename(new)}  {error}\n")
                self.assertEqual(run(pc.main, "summary", bad)[0], 0)
        for path in (base, door, lamp, window):  # none of these has a doubled name, though one name has several uses
            self.assertEqual(run(pc.main, "summary", path, "--against", path)[0], 0)

    def test_which_names_clash(self):
        """A name clashes only with another of its own kind in one place."""
        def script(**parts):
            empty = {"properties": [], "variables": [], "members": [], "functions": []}
            return empty | {k: [{"autovar": None, "state": "", "kind": "function"} | x for x in v] for k, v in parts.items()}

        name = {"name": "Lock"}
        fine = script(properties=[name | {"autovar": "::Lock_var"}], variables=[{"name": "::Lock_var"}, name],
                      members=[{"name": "Visit.Lock"}, {"name": "Stay.Lock"}],
                      functions=[name, name | {"state": "Busy"}, name | {"kind": "get"}, name | {"kind": "set"}])
        self.assertIsNone(pc._doubled_name(fine))
        for parts, what in (({"members": [{"name": "Visit.Lock"}, {"name": "visit.lock"}]}, "struct members called visit.lock"),
                            ({"functions": [name, name | {"kind": "event"}]}, "functions called Lock"),
                            ({"variables": [name, {"name": "::lock_var"}]}, "variables called ::lock_var")):
            self.assertEqual(pc._doubled_name(script(**parts)), what)

    def test_a_folder_against_one_script_is_refused(self):
        code, out, err = run(pc.main, "summary", self.NEW, "--against", self.door(self.OLD))
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, f"error: {self.door(self.OLD)} is one script, so give one script to compare with it, "
                              f"not {self.NEW}\n")

    def test_any_folder_that_holds_the_scripts_works(self):
        whole = run(pc.main, "summary", self.NEW, "--against", self.OLD)[1]
        inner = os.path.join(self.NEW, "SfPexToolsTest")
        code, out, _ = run(pc.main, "summary", inner, "--against", os.path.join(self.OLD, "SfPexToolsTest"))
        self.assertEqual((code, out), (1, whole.replace(": SfPexToolsTest/", ": ")))
        self.assertEqual(run(pc.main, "summary", inner, "--against", self.OLD)[:2], (code, out))

    def test_two_files_that_hold_the_same_script(self):
        mod = os.path.join(self.tmp, "mod")
        for option in ("A", "B"):
            shutil.copytree(self.OLD, os.path.join(mod, option, "Scripts"))
        os.remove(os.path.join(mod, "B", "Scripts", "SfPexToolsTest", "PexDoorBase.pex"))
        code, out, _ = run(pc.main, "summary", mod, "--against", self.OLD)
        self.assertEqual((code, out), (2, """\
2 scripts: 1 the same, 1 duplicate

DUPLICATE: A/Scripts/SfPexToolsTest/PexDoor.pex  (more than one file holds this script: \
A/Scripts/SfPexToolsTest/PexDoor.pex, B/Scripts/SfPexToolsTest/PexDoor.pex)
"""))

    def test_a_script_in_a_namespace_called_scripts_is_its_own_script(self):
        """The folder Scripts is left out of a file's path, never out of the name a script has inside."""
        name = "SfPexToolsTest:PexDoor"
        plain = read(self.door(self.OLD))
        spaced = with_strings(plain, {name: f"Scripts:{name}"})
        files = [("Scripts/SfPexToolsTest/PexDoor.pex", plain), ("Scripts/Scripts/SfPexToolsTest/PexDoor.pex", spaced)]
        for stored, data in files:
            self.write(os.path.join("mod", stored), data)
        mod = os.path.join(self.tmp, "mod")
        archive = self.write("mod.ba2", writer.gnrl(files))
        for new, old in ((mod, mod), (archive, archive), (mod, archive)):
            with self.subTest(new=new, old=old):
                self.assertEqual(run(pc.main, "summary", new, "--against", old)[:2], (0, "2 scripts: 2 the same\n"))

    def test_foo_beside_scripts_foo_in_one_folder_is_a_duplicate_by_path(self):
        """A documented limit (README): files are told apart by path before the name inside is read."""
        name = "SfPexToolsTest:PexDoor"
        plain = read(self.door(self.OLD))
        self.write("flat/SfPexToolsTest/PexDoor.pex", plain)
        self.write("flat/Scripts/SfPexToolsTest/PexDoor.pex", with_strings(plain, {name: f"Scripts:{name}"}))
        flat = os.path.join(self.tmp, "flat")
        code, out, _ = run(pc.main, "summary", flat, "--against", flat)
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("1 script: 1 duplicate\n"), out)

    def test_a_mod_folder_with_data_scripts(self):
        mod = os.path.join(self.tmp, "mod")
        shutil.copytree(self.OLD, os.path.join(mod, "Data", "Scripts"))
        self.assertEqual(run(pc.main, "summary", mod, "--against", self.OLD)[:2], (0, "2 scripts: 2 the same\n"))
        self.assertEqual(run(pc.main, "compare", mod, self.OLD)[0], 0)

    def test_spelling_is_not_a_change(self):
        data = read(self.door(self.OLD))
        path = self.write("PexDoor.pex", data.replace(b"OnLocationChange", b"onlocationCHANGE").replace(b"moved", b"Moved"))
        self.assertEqual(run(pc.main, "compare", path, self.door(self.OLD))[0], 1)
        self.assertEqual(run(pc.main, "summary", path, "--against", self.door(self.OLD))[:2], (0, "1 script: 1 the same\n"))

    def test_a_heading_spelled_differently_gets_no_was_line(self):
        data = read(self.door(self.OLD))
        self.assertEqual(data.count(b"\x03\x64\x00\x00\x00"), 1)  # the whole number 100
        data = data.replace(b"\x03\x64\x00\x00\x00", b"\x03\x65\x00\x00\x00")
        new = self.write("PexDoor.pex", with_strings(data, {"aiTimerID": "AITimerId"}))
        self.assertEqual(run(pc.main, "summary", new, "--against", self.door(self.OLD))[:2], (1, """\
1 script: 1 changed

CHANGED: PexDoor.pex
  changed event OnTimer(Int AITimerId)
    - DoorQuest.SetStage(100)  [quest.SetStage]
    + DoorQuest.SetStage(101)  [quest.SetStage]
"""))

    def test_a_trace_text_changed_only_at_its_end(self):
        """However long the text of a Debug.Trace call is, a change in it counts."""
        base, text = os.path.join(self.NEW, "SfPexToolsTest", "PexDoorBase.pex"), "[SfPexToolsTest] note"
        for size in (30, 600):
            with self.subTest(size=size):
                old, new = (self.write(f"{end}.pex", with_strings(read(base), {text: "x" * (size - 1) + end}))
                            for end in "ab")
                self.assertEqual(run(pc.main, "summary", new, "--against", old)[:2], (0, """\
1 script: 1 changed only in Debug.Trace calls

ONLY TRACES: b.pex
  1 function changed only in Debug.Trace calls
"""))
                doc = json.loads(run(pc.main, "summary", new, "--against", old, "--json")[1])
                self.assertEqual((doc["exit_code"], doc["counts"], doc["scripts"][0]["only_traces"]),
                                 (0, {"only-traces": 1}, 1))

    def test_a_later_piece_of_a_long_trace_text_changed(self):
        """The text is joined from pieces, and the one that changed comes after 600 other characters."""
        long = {"[SfPexToolsTest] loading, delay ": "x" * 600}
        old = self.write("old.pex", with_strings(read(self.door(self.NEW)), long))
        new = self.write("new.pex", with_strings(read(self.door(self.NEW)), long | {", codes ": ", numbers "}))
        self.assertEqual(run(pc.main, "summary", new, "--against", old)[:2], (0, """\
1 script: 1 changed only in Debug.Trace calls

ONLY TRACES: new.pex
  1 function changed only in Debug.Trace calls
"""))

    def test_a_long_call_that_changed_is_shown_whole(self):
        old, new = (self.write(f"{end}.pex", with_strings(read(self.door(self.OLD)), {"moved": "x" * 599 + end}))
                    for end in "ab")
        was, now = (f'Note("{"x" * 599}{end}")' for end in "ab")
        self.assertEqual(run(pc.main, "summary", new, "--against", old)[:2], (1, f"""\
1 script: 1 changed

CHANGED: b.pex
  changed event Actor.OnLocationChange(actor akSender, location akOldLoc, location akNewLoc)
    - {was}  [SfPexToolsTest:PexDoorBase.Note]
    + {now}  [SfPexToolsTest:PexDoorBase.Note]
"""))
        code, out, _ = run(pc.main, "summary", new, "--against", old, "--json")
        self.assertEqual((code, [(c["change"], c["text"]) for c in json.loads(out)["scripts"][0]["functions"][0]["calls"]]),
                         (1, [("removed", was), ("added", now)]))

    def test_json_says_that_no_call_was_cut(self):
        """`calls_cut` could be true in 0.5.1. A script that reads it still finds it, and it is always false."""
        short, long = self.door(self.OLD), self.write("long.pex",
                                                      with_strings(read(self.door(self.OLD)), {"moved": "x" * 600}))
        for new, old in ((short, long), (long, short), (self.NEW, self.OLD)):
            with self.subTest(new=new, old=old):
                doc = json.loads(run(pc.main, "summary", new, "--against", old, "--json")[1])
                self.assertEqual({f["calls_cut"] for s in doc["scripts"] for f in s.get("functions", [])}, {False})

    def test_code_that_builds_endless_texts_is_refused(self):
        """Hand-made: each instruction joins the last result to itself, or one call is given a long text many times."""
        def temp(n):
            return "ident", f"::temp{n}"

        def refused(times, args):
            code = [("strcat", [temp(0), ("str", "abcdefgh"), ("str", "ijklmnop")])]
            code += [("strcat", [temp(n + 1), temp(n), temp(n)]) for n in range(times)]
            code.append(("callstatic", [("ident", "debug"), ("ident", "Trace"), ("ident", "::NoneVar"), *[temp(times)] * args]))
            fn = {"name": "Knock", "params": [], "locals": [], "code": code}
            with self.assertRaises(ValueError) as caught:
                pc._calls({"name": "SfPexToolsTest:Gate", "extends": "", "variables": []}, fn, True)
            self.assertEqual(str(caught.exception), "SfPexToolsTest:Gate: the code of Knock builds texts too long to compare "
                                                    "here; use compare, which compares every instruction")
        refused(60, 1)
        refused(18, 60_000)  # 4 million characters, 60,000 times

    def test_a_refused_script_ends_the_comparison_and_nothing_else(self):
        door = self.door(self.OLD)
        listed = run(pc.main, "summary", door, "--calls", "Note")
        self.assertEqual(listed[0], 0)
        with mock.patch.object(pc, "MAX_BUILT", 20):
            code, out, err = run(pc.main, "summary", door, "--against", door)
            self.assertEqual((code, out), (2, ""))
            self.assertRegex(err, r"\Aerror: SfPexToolsTest:PexDoor: the code of \S+ builds texts too long to compare here; "
                                  r"use compare, which compares every instruction\n\Z")
            self.assertEqual(run(pc.main, "summary", door, "--calls", "Note"), listed)
            self.assertEqual(run(pc.main, "compare", door, door)[0], 0)

    def test_one_script_against_a_folder_is_found_by_its_own_name(self):
        path = self.write("copied.pex", read(self.door(self.NEW)))
        code, out, _ = run(pc.main, "summary", path, "--against", self.OLD)
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("1 script: 1 changed (1 script only in the original)\n\nCHANGED: copied.pex\n"), out)
        # Its parent is read from the original, so what it inherits has a name.
        self.assertIn("[SfPexToolsTest:PexDoorBase.Note]", out)
        self.assertNotIn("?", out)

    def test_changed_flags_and_parameters_are_shown(self):
        base, objects = [], []
        for found in (base, objects):
            pc.read_pex_bytes(read(self.door(self.OLD)), "d", found)
        objects[0]["properties"][0]["flags"] = (1, 7)
        objects[0]["autostate"] = "Locked"
        rows = pc._changed_parts(base[0], objects[0])
        self.assertEqual([r for r in rows if "state" in r[1]], [("-", "auto state (none)"), ("+", "auto state Locked")])
        self.assertIn(("+", "property quest DoorQuest  (flags (1, 7))"), rows)

    def test_json(self):
        code, out, _ = run(pc.main, "summary", self.NEW, "--against", self.OLD, "--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["exit_code"], doc["counts"], doc["only_in_original"]), (1, 1, {"changed": 1, "only-traces": 1, "new": 1}, []))
        door = doc["scripts"][0]
        self.assertEqual((door["status"], door["only_traces"]), ("changed", 1))
        self.assertEqual(door["parts"][:2], [{"change": "removed", "line": "state Locked"},
                                             {"change": "added", "line": "property globalvariable KeepOpen"}])
        timer = next(f for f in door["functions"] if f["name"] == "OnTimer")
        self.assertEqual((timer["change"], timer["old_heading"]), ("changed", "event OnTimer(Int aiTimerID)"))
        self.assertEqual(timer["calls"][0], {"change": "removed", "script": "quest", "function": "SetStage",
                                             "text": "DoorQuest.SetStage(100)", "count": 1})
        out = run(pc.main, "summary", self.OLD, "--against", self.NEW, "--json")[1]
        self.assertEqual(json.loads(out)["only_in_original"], ["SfPexToolsTest/Window.pex"])

    def test_unreadable_and_duplicate_scripts_exit_2_and_the_rest_is_still_compared(self):
        old = os.path.join(self.tmp, "old")
        shutil.copytree(self.OLD, old)
        self.write(os.path.join("old", "SfPexToolsTest", "PexDoorBase.pex"), read(self.door(self.OLD))[:700])
        code, out, _ = run(pc.main, "summary", self.NEW, "--against", old)
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("3 scripts: 1 changed, 1 new, 1 unreadable\n"), out)
        self.assertIn("UNREADABLE: SfPexToolsTest/PexDoorBase.pex  (", out)
        shutil.copytree(self.OLD, os.path.join(old, "Scripts"))
        code, out, _ = run(pc.main, "summary", self.NEW, "--against", old)
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("3 scripts: 1 new, 2 duplicate\n"), out)

    def test_an_instruction_that_does_nothing(self):
        fn = {"params": [], "locals": [("::temp0", "Int")],
              "code": [("iadd", [("ident", "::temp0"), ("int", 1), ("int", 2)]), ("nop", []), ("return", [("ident", "::temp0")])]}
        self.assertEqual(pc._settled(fn), fn["code"])

    def test_bad_arguments(self):
        code, _, err = run(pc.main, "summary", self.NEW, "--against", self.OLD, "--calls", "refs")
        self.assertEqual((code, err), (2, "error: --calls and --against can't be used together\n"))
        code, _, err = run(pc.main, "summary", self.NEW, "--against", self.tmp)
        self.assertEqual(code, 2)
        self.assertIn("no .pex files", err)


class Ba2Extract(Temp):
    def test_list_fixture(self):
        code, out, _ = run(bx.main, "list", os.path.join(FIX, "a1.ba2"))
        self.assertEqual(code, 0)
        self.assertIn("scripts/sfpextoolstest/alpha.pex", out.lower())
        code, out, _ = run(bx.main, "list", os.path.join(FIX, "a1.ba2"), "BETA")
        self.assertNotIn("alpha", out.lower())

    def test_extract_matches_the_packed_scripts_and_refuses_overwrite(self):
        out_dir = os.path.join(self.tmp, "out")
        code, out, _ = run(bx.main, "extract", os.path.join(FIX, "a1.ba2"), out_dir)
        self.assertEqual(code, 0, out)
        self.assertIn("2 file(s) extracted", out)
        found = {}
        for root, _, names in os.walk(out_dir):
            for n in names:
                found[n.lower()] = read(os.path.join(root, n))
        self.assertEqual(found["alpha.pex"], read(fixture_pex("a1", "Alpha")))
        self.assertEqual(found["beta.pex"], read(fixture_pex("a1", "Beta")))
        code, out, _ = run(bx.main, "extract", os.path.join(FIX, "a1.ba2"), out_dir)
        self.assertIn("use --force", out)
        self.assertIn("0 file(s) extracted, 2 skipped", out)
        code, out, _ = run(bx.main, "extract", os.path.join(FIX, "a1.ba2"), out_dir, "--force")
        self.assertIn("2 file(s) extracted", out)

    def test_diff(self):
        a1, b = os.path.join(FIX, "a1.ba2"), os.path.join(FIX, "b.ba2")
        self.assertEqual(run(bx.main, "diff", a1, a1)[0], 0)
        code, out, _ = run(bx.main, "diff", a1, b)
        self.assertEqual(code, 1)
        self.assertIn("changed: 2", out)

    def test_written_kinds_read_back(self):
        files = [("Scripts/a.pex", b"A" * 300), ("Scripts/sub/b.txt", b"hello " * 50)]
        kinds = [(1, "zlib"), (2, "zlib"), (2, "stored"), (8, "zlib")] + ([(3, "lz4")] if HAVE_LZ4 else [])
        for version, method in kinds:
            with self.subTest(version=version, method=method):
                path = self.write(f"k{version}{method}.ba2", writer.gnrl(files, version=version, method=method))
                with bx.Archive(path) as a:
                    self.assertEqual([a.read(e) for e in a.entries], [f[1] for f in files])

    def test_lz4_without_package_names_the_fix(self):
        path = self.write("l.ba2", writer.gnrl([("x.txt", b"x")], version=3, method="stored"))
        with open(path, "r+b") as f:  # say LZ4 and mark the entry packed, so the reader needs lz4
            f.seek(32); f.write((3).to_bytes(4, "little"))
        if HAVE_LZ4:
            self.skipTest("lz4 is installed")
        with bx.Archive(path) as a:
            a.entries[0]["chunks"] = [(a.entries[0]["chunks"][0][0], 1, 1)]
            with self.assertRaisesRegex(bx.BA2Error, "lz4==4.4.5"):
                a.read(a.entries[0])

    def test_texture_gets_dds_header(self):
        path = self.write("t.ba2", writer.dx10("Textures/test.dds", 4, 4, 71, [b"\x11" * 8]))
        out_dir = os.path.join(self.tmp, "tex")
        code, out, _ = run(bx.main, "extract", path, out_dir)
        self.assertEqual(code, 0, out)
        data = read(os.path.join(out_dir, "Textures", "test.dds"))
        self.assertEqual(len(data), 148 + 8)
        self.assertEqual(data[:4], b"DDS ")
        self.assertEqual(data[84:88], b"DX10")

    def test_dds_pitch_follows_the_format_bits(self):
        """An uncompressed texture's DDS pitch is its row size from the format's bits per pixel, not always w*4.
        (v0.1.0 wrote w*4 for every format, so an 8-bit or 64-bit texture got a wrong pitch.)"""
        for fmt, bits in ((61, 8), (49, 16), (11, 64), (28, 32)):
            path = self.write("p%d.ba2" % fmt, writer.dx10("Textures/p.dds", 8, 2, fmt, [b"\x00" * 64]))
            out_dir = os.path.join(self.tmp, "pitch%d" % fmt)
            code, out, _ = run(bx.main, "extract", path, out_dir)
            self.assertEqual(code, 0, out)
            data = read(os.path.join(out_dir, "Textures", "p.dds"))
            self.assertEqual(struct.unpack_from("<I", data, 20)[0], 8 * bits // 8, "format %d" % fmt)

    def test_unsafe_names_are_skipped(self):
        bad = ["../evil.txt", "a/../../evil2.txt", "C:/evil3.txt", "sub/con.txt", "x.txt:stream", "trail. "]
        files = [(n, b"bad") for n in bad] + [("ok/good.txt", b"good")]
        path = self.write("bad.ba2", writer.gnrl(files))
        out_dir = os.path.join(self.tmp, "x", "out")
        code, out, _ = run(bx.main, "extract", path, out_dir)
        self.assertEqual(code, 0)
        self.assertIn("1 file(s) extracted, 6 skipped", out)
        written = [os.path.relpath(os.path.join(r, n), self.tmp) for r, _, ns in os.walk(self.tmp) for n in ns]
        self.assertEqual(sorted(w.replace("\\", "/") for w in written if not w.endswith(".ba2")),
                         ["x/out/ok/good.txt"])

    def test_device_names_are_refused_in_every_spelling(self):
        base = os.path.realpath(os.path.join(self.tmp, "out"))  # as cmd_extract passes it (Windows temp dirs are short paths)
        for bad in ("nul .txt", "CONIN$", "conout$.txt", "a/COM\u00b9", "lpt\u00b2.log", "x/Com9 .dat"):
            with self.subTest(name=bad):
                self.assertIsNone(bx.safe_target(base, bad))
        self.assertIsNotNone(bx.safe_target(base, "a/console.txt"))

    def test_control_characters_in_names_are_shown_escaped(self):
        path = self.write("esc.ba2", writer.gnrl([("evil\x1b[31mred.txt", b"x")]))
        code, out, _ = run(bx.main, "list", path)
        self.assertEqual(code, 0)
        self.assertNotIn("\x1b", out)
        self.assertIn("evil\\x1b[31mred.txt", out)

    def test_names_differing_only_in_invalid_utf8_bytes_are_two_names(self):
        data = writer.gnrl([("a/qq1.txt", b"one"), ("a/qq2.txt", b"two")])
        data = data.replace(b"qq1", b"\xff\xfe\xfd").replace(b"qq2", b"\xfe\xff\xfd")
        path = self.write("odd.ba2", data)
        code, out, _ = run(bx.main, "list", path)
        self.assertEqual(code, 0, out)
        self.assertNotIn("stored more than once", out)
        self.assertEqual(len([l for l in out.splitlines() if l.strip()]), 2)

    def test_output_folder_at_a_filesystem_root(self):
        root = os.path.realpath(os.path.abspath(os.sep))
        self.assertEqual(bx.safe_target(root, "a/b.txt"), os.path.join(root, "a", "b.txt"))
        self.assertIsNone(bx.safe_target(root, "/"))  # nothing left once empty parts go: never the root itself
        self.assertIsNone(bx.safe_target(root, "../b.txt"))
        self.assertIsNone(bx.safe_target(root, "a/../../b.txt"))

    def test_link_inside_the_output_folder_pointing_outside_is_refused(self):
        base = os.path.realpath(os.path.join(self.tmp, "out"))
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(base)
        os.makedirs(outside)
        link = os.path.join(base, "link")
        try:
            os.symlink(outside, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            try:  # Windows without the symlink right: a directory junction needs none
                import _winapi
                _winapi.CreateJunction(outside, link)
            except (ImportError, AttributeError, OSError):
                self.skipTest("this account can't make symbolic links or junctions")
        self.assertIsNone(bx.safe_target(base, "link/evil.txt"))
        self.assertIsNotNone(bx.safe_target(base, "real/ok.txt"))

    def test_extract_skips_names_stored_twice(self):
        path = self.write("twice.ba2", writer.gnrl([("A.txt", b"1"), ("a.txt", b"2"), ("b.txt", b"3")]))
        code, out, _ = run(bx.main, "extract", path, os.path.join(self.tmp, "o"))
        self.assertEqual(code, 0)
        self.assertIn("1 file(s) extracted, 2 skipped", out)
        code, out, _ = run(bx.main, "list", path)
        self.assertEqual(out.count("(name stored more than once)"), 2)

    def test_diff_finds_damage_when_sizes_match(self):
        good = self.write("g.ba2", writer.gnrl([("x.txt", b"same-size text!!")]))
        data = bytearray(writer.gnrl([("x.txt", b"much longer text")]))
        start = 24 + 8 + 36  # header (version 2) + one record: the packed data starts here
        data[start:start + 4] = b"\xff\xff\xff\xff"
        bad = self.write("d.ba2", bytes(data))
        code, _, err = run(bx.main, "diff", good, bad)
        self.assertEqual(code, 2)
        self.assertIn("won't unpack", err)

    def test_names_the_console_cannot_show(self):
        out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="\n")
        bx.say("scripts/名前.pex", file=out)
        out.flush()
        self.assertEqual(out.buffer.getvalue(), b"scripts/\\u540d\\u524d.pex\n")

    def test_diff_refuses_names_differing_only_in_case(self):
        path = self.write("case.ba2", writer.gnrl([("A.txt", b"1"), ("a.txt", b"2")]))
        code, _, err = run(bx.main, "diff", path, path)
        self.assertEqual(code, 2)
        self.assertIn("spelled differently", err)

    def test_diff_with_different_sizes(self):
        a = self.write("s1.ba2", writer.gnrl([("x.txt", b"short")]))
        b = self.write("s2.ba2", writer.gnrl([("x.txt", b"much longer text")]))
        code, out, _ = run(bx.main, "diff", a, b)
        self.assertEqual(code, 1)
        self.assertIn("x.txt  (5 -> 16 bytes, stated sizes)", out)

    def test_extract_force_replaces_a_hard_link_instead_of_writing_through_it(self):
        outside = self.write("outside.txt", b"keep me")
        out_dir = os.path.join(self.tmp, "o")
        os.makedirs(out_dir)
        try:
            os.link(outside, os.path.join(out_dir, "x.txt"))
        except (OSError, NotImplementedError):
            self.skipTest("this file system can't make hard links")
        path = self.write("h.ba2", writer.gnrl([("x.txt", b"from the archive")]))
        code, out, _ = run(bx.main, "extract", path, out_dir)
        self.assertIn("use --force", out)
        code, out, _ = run(bx.main, "extract", path, out_dir, "--force")
        self.assertEqual(code, 0, out)
        self.assertEqual(read(outside), b"keep me")
        self.assertEqual(read(os.path.join(out_dir, "x.txt")), b"from the archive")
        self.assertEqual([n for n in os.listdir(out_dir) if n.startswith(".ba2x-")], [])

    def test_name_key(self):
        self.assertEqual(bx.name_key("./Textures//a.DDS"), bx.name_key("textures/A.dds"))
        self.assertNotEqual(bx.name_key("textures/straße.dds"), bx.name_key("textures/strasse.dds"))
        self.assertNotEqual(bx.disk_key("a/ı.txt"), bx.disk_key("a/i.txt"))  # dotless i stays itself
        self.assertNotEqual(bx.disk_key("textures/straße.dds"), bx.disk_key("textures/strasse.dds"))
        self.assertEqual(bx.disk_key("./Textures//a.DDS"), bx.disk_key("textures/A.dds"))
        self.assertEqual(pc._shown("./Scripts//MyMod/X.pex"), "MyMod/X.pex")
        self.assertEqual(pc._key("Scripts//MyMod/X.pex"), pc._key("mymod/x.PEX"))

    def test_names_differing_in_the_case_of_an_accented_letter_are_one_file_only_for_extract(self):
        self.assertEqual(bx.disk_key("a/É.txt"), bx.disk_key("a/é.txt"))
        self.assertNotEqual(bx.name_key("a/É.txt"), bx.name_key("a/é.txt"))  # the game folds only A-Z
        path = self.write("acc.ba2", writer.gnrl([("a/É.txt", b"UPPER"), ("a/é.txt", b"lower")]))
        out_dir = os.path.join(self.tmp, "o")
        code, out, _ = run(bx.main, "extract", path, out_dir)
        self.assertEqual(code, 0, out)
        self.assertIn("0 file(s) extracted, 2 skipped", out)
        self.assertEqual(os.listdir(out_dir) if os.path.isdir(out_dir) else [], [])
        code, out, _ = run(bx.main, "list", path)  # two files for the game: not marked
        self.assertEqual(code, 0, out)
        self.assertNotIn("stored more than once", out)
        code, out, err = run(bx.main, "diff", path, path)  # and diff compares them instead of stopping
        self.assertEqual(code, 0, out + err)

    def test_extract_skips_a_clash_between_file_and_folder(self):
        path = self.write("clash.ba2", writer.gnrl([("a", b"file"), ("a/b.txt", b"inside"), ("c.txt", b"ok")]))
        code, out, _ = run(bx.main, "extract", path, os.path.join(self.tmp, "o"))
        self.assertEqual(code, 0, out)
        self.assertIn("is in the way of its folder", out)
        self.assertIn("2 file(s) extracted, 1 skipped", out)

    def test_readme_does_not_promise_data_for_where(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            rows = [l for l in f if l.startswith("| `--data")]
        self.assertEqual(len(rows), 1)
        self.assertNotIn("where", rows[0])

    def test_extract_exits_2_when_a_write_fails(self):
        path = self.write("w.ba2", writer.gnrl([("a.txt", b"one"), ("b.txt", b"two")]))
        out_dir = os.path.join(self.tmp, "o")
        real = bx._write_exclusive

        def refuse(target, data):
            if target.endswith("a.txt"):
                raise PermissionError(13, "Access is denied")
            return real(target, data)

        bx._write_exclusive = refuse
        try:
            code, out, _ = run(bx.main, "extract", path, out_dir)
        finally:
            bx._write_exclusive = real
        self.assertEqual(code, 2)
        self.assertIn("can't write it here", out)
        self.assertIn("1 file(s) extracted, 1 couldn't be written", out)
        self.assertTrue(os.path.isfile(os.path.join(out_dir, "b.txt")))

    def test_a_damaged_entry_is_skipped_and_the_rest_extracted(self):
        good = writer.gnrl([("ok.txt", b"fine"), ("deep/new/x.txt", b"much longer text")])
        data = bytearray(good)
        start = 24 + 8 + 2 * 36 + len(__import__("zlib").compress(b"fine"))  # second entry's packed data
        data[start:start + 4] = b"\xff\xff\xff\xff"
        path = self.write("dmg.ba2", bytes(data))
        out_dir = os.path.join(self.tmp, "o")
        code, out, _ = run(bx.main, "extract", path, out_dir)
        self.assertEqual(code, 2)
        self.assertIn("skipped (can't unpack it", out)
        self.assertIn("1 file(s) extracted, 1 couldn't be unpacked", out)
        self.assertTrue(os.path.isfile(os.path.join(out_dir, "ok.txt")))
        self.assertFalse(os.path.exists(os.path.join(out_dir, "deep")))  # no empty folders left

    def _lz4_archive(self, files):
        data = bytearray(writer.gnrl(files, version=3))
        data[32:36] = (3).to_bytes(4, "little")  # say LZ4: the reader must ask for the lz4 package
        return self.write("needlz4.ba2", bytes(data))

    def _without_lz4(self, fn):
        saved = {k: sys.modules.get(k) for k in ("lz4", "lz4.block")}
        sys.modules["lz4"] = sys.modules["lz4.block"] = None  # import fails as if not installed
        try:
            return fn()
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v

    def test_missing_lz4_stops_extract_once_before_writing(self):
        path = self._lz4_archive([("a.txt", b"x" * 50), ("b.txt", b"y" * 50)])
        out_dir = os.path.join(self.tmp, "o")
        code, out, err = self._without_lz4(lambda: run(bx.main, "extract", path, out_dir))
        self.assertEqual(code, 2)
        self.assertEqual(err.count("lz4==4.4.5"), 1)
        self.assertNotIn("skipped", out)
        self.assertFalse(os.path.exists(out_dir))  # nothing written
        code, out, _ = self._without_lz4(lambda: run(bx.main, "list", path))  # listing needs no unpacking
        self.assertEqual(code, 0)
        self.assertIn("a.txt", out)

    def test_uncompressed_entries_need_no_lz4(self):
        data = bytearray(writer.gnrl([("readme.txt", b"plain"), ("x.txt", b"other")], version=3, method="stored"))
        data[32:36] = (3).to_bytes(4, "little")  # an LZ4 archive whose entries happen to be stored
        path = self.write("stored3.ba2", bytes(data))
        out_dir = os.path.join(self.tmp, "o")
        code, out, err = self._without_lz4(lambda: run(bx.main, "extract", path, out_dir, "readme"))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(read(os.path.join(out_dir, "readme.txt")), b"plain")

    def test_diff_without_lz4_when_nothing_needs_unpacking(self):
        a = self._lz4_archive([("x.txt", b"short")])
        a = self.write("a3.ba2", read(a))
        b = self._lz4_archive([("x.txt", b"a longer text")])
        code, out, err = self._without_lz4(lambda: run(bx.main, "diff", a, b))
        self.assertEqual(code, 1, out + err)  # sizes differ: decided without unpacking, so lz4 isn't needed
        self.assertIn("stated sizes", out)

    def test_newline_in_a_damaged_entry_name_stays_on_one_line(self):
        data = bytearray(writer.gnrl([("a\nextracted fake.txt (1 bytes)", b"much longer text")], version=2))
        start = 24 + 8 + 36  # version 2 header + one record: the packed data starts here
        data[start:start + 4] = b"\xff\xff\xff\xff"
        path = self.write("nl.ba2", bytes(data))
        code, out, _ = run(bx.main, "extract", path, os.path.join(self.tmp, "o"))
        self.assertEqual(code, 2)
        self.assertIn("skipped (can't unpack it): ", out)
        self.assertIn("a\\x0aextracted fake.txt", out)
        self.assertFalse(any(line.startswith("extracted fake") for line in out.splitlines()))

    def test_newline_in_any_printed_name_stays_on_one_line(self):
        name = "a\nFORGED LINE"
        path = self.write("nl2.ba2", writer.gnrl([(name, b"fine")]))
        for args in (("list", path), ("diff", path, self.write("e.ba2", writer.gnrl([("other", b"x")])))):
            with self.subTest(args[0]):
                _, out, _ = run(bx.main, *args)
                self.assertIn("a\\x0aFORGED LINE", out)
                self.assertNotIn("\nFORGED LINE", out)

    def test_compare_without_lz4_when_no_script_is_read(self):
        files = [("Scripts/Other/Gamma.pex", read(fixture_pex("a1", "Alpha")))]
        path = self._lz4_archive(files)
        code, out, err = self._without_lz4(lambda: run(pc.main, "compare", path, os.path.join(PEX, "a1")))
        self.assertEqual(code, 1, out + err)  # nothing in common: only-in lines, nothing unpacked
        self.assertIn("ONLY IN first: Other/Gamma.pex", out)

    def test_extract_without_lz4_when_everything_is_already_there(self):
        path = self._lz4_archive([("a.txt", b"x" * 50)])
        out_dir = os.path.join(self.tmp, "o")
        os.makedirs(out_dir)
        self.write(os.path.join("o", "a.txt"), b"old")
        code, out, err = self._without_lz4(lambda: run(bx.main, "extract", path, out_dir))
        self.assertEqual(code, 0, out + err)
        self.assertIn("already there", out)

    def test_missing_lz4_stops_compare_once(self):
        files = [(f"Scripts/SfPexToolsTest/{s}.pex", read(fixture_pex("a1", s))) for s in ("Alpha", "Beta")]
        path = self._lz4_archive(files)
        code, out, err = self._without_lz4(
            lambda: run(pc.main, "compare", path, os.path.join(PEX, "a1"), "--json"))
        self.assertEqual(code, 2)
        self.assertEqual(err.count("lz4==4.4.5"), 1)
        self.assertEqual(out, "")

    def test_dot_parts_are_the_same_name_for_every_command(self):
        path = self.write("dot.ba2", writer.gnrl([("Scripts/./Foo.pex", read(fixture_pex("a1", "Alpha")))]))
        out_dir = os.path.join(self.tmp, "o")
        code, out, _ = run(bx.main, "extract", path, out_dir)
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.isfile(os.path.join(out_dir, "Scripts", "Foo.pex")))
        for rel in ("scripts//Foo.pex", "SCRIPTS\\Foo.pex", "./Scripts/Foo.pex", "Foo.pex"):
            self.assertEqual(pc._key(rel), "FOO.PEX")
            self.assertEqual(pc._shown(rel).lower(), "foo.pex")

    def test_a_failed_write_leaves_no_partial_file(self):
        target = os.path.join(self.tmp, "half.bin")
        with self.assertRaises(TypeError):
            bx._write_exclusive(target, "not bytes")  # write() fails after the file was created
        self.assertFalse(os.path.lexists(target))

    def test_a_failure_when_the_file_closes_leaves_no_partial_file(self):
        """A full disk usually shows up when the buffer is flushed at close, not in write()."""
        import builtins
        target = os.path.join(self.tmp, "full.bin")
        real_open = builtins.open

        class FullDisk(io.BytesIO):
            def close(self):
                super().close()
                raise OSError(28, "No space left on device")

        def fake_open(path, mode="r", *a, **k):
            if path == target:
                real_open(path, mode).close()  # the file is created, as a real open would
                return FullDisk()
            return real_open(path, mode, *a, **k)

        bx.open = fake_open  # module-level name lookup finds this before the builtin
        try:
            with self.assertRaises(OSError):
                bx._write_exclusive(target, b"data")
        finally:
            del bx.open
        self.assertFalse(os.path.lexists(target))

    def test_shown_name_keeps_a_lone_scripts(self):
        self.assertEqual(pc._shown("Scripts"), "Scripts")

    @unittest.skipUnless(os.name == "posix", "file permissions are POSIX only")
    def test_force_keeps_normal_permissions(self):
        path = self.write("p.ba2", writer.gnrl([("x.txt", b"data")]))
        out_dir = os.path.join(self.tmp, "o")
        run(bx.main, "extract", path, out_dir)
        run(bx.main, "extract", path, out_dir, "--force")
        mask = os.umask(0); os.umask(mask)
        self.assertEqual(os.stat(os.path.join(out_dir, "x.txt")).st_mode & 0o777, 0o666 & ~mask)

    def test_names_spelled_differently_count_as_duplicates(self):
        path = self.write("sp.ba2", writer.gnrl([("Textures/a.dds", b"1"), ("textures//A.dds", b"2"),
                                                  ("/other.txt", b"3")]))
        code, out, _ = run(bx.main, "extract", path, os.path.join(self.tmp, "o"))
        self.assertIn("1 file(s) extracted, 2 skipped", out)
        self.assertEqual(run(bx.main, "diff", path, path)[0], 2)

    def test_nul_byte_in_a_name_is_skipped_not_a_crash(self):
        path = self.write("nul.ba2", writer.gnrl([("a\x00b.txt", b"x"), ("ok.txt", b"y")]))
        code, out, _ = run(bx.main, "extract", path, os.path.join(self.tmp, "o"))
        self.assertEqual(code, 0, out)
        self.assertIn("1 file(s) extracted, 1 skipped", out)

    def test_stated_size_zero_cannot_unpack_without_limit(self):
        path = self.write("zero.ba2", writer.gnrl([("a.txt", b"z" * 100000)], size_override={0: 0}))
        code, out, _ = run(bx.main, "extract", path, os.path.join(self.tmp, "o"))
        self.assertEqual(code, 2)
        self.assertIn("more than its stated 0 bytes", out)

    def test_damaged_archives(self):
        good = writer.gnrl([("a.txt", b"a" * 1000)])
        cases = {
            "cut.ba2": good[:30],
            "magic.ba2": b"NOPE" + good[4:],
            "count.ba2": good[:12] + (10 ** 8).to_bytes(4, "little") + good[16:],
            "past_end.ba2": good[:-40],
        }
        for name, data in cases.items():
            with self.subTest(name):
                code, _, err = run(bx.main, "list", self.write(name, data))
                self.assertEqual(code, 2)
                self.assertIn("error:", err)

    def test_stated_size_smaller_than_content_is_refused(self):
        path = self.write("bomb.ba2", writer.gnrl([("a.txt", b"z" * 100000)], size_override={0: 10}))
        code, out, _ = run(bx.main, "extract", path, os.path.join(self.tmp, "o"))
        self.assertEqual(code, 2)
        self.assertIn("more than its stated", out)

    def test_max_size(self):
        path = self.write("big.ba2", writer.gnrl([("a.txt", b"\0" * (2 * 1024 * 1024))]))
        code, out, _ = run(bx.main, "extract", path, os.path.join(self.tmp, "o"), "--max-size", "1")
        self.assertEqual(code, 2)
        self.assertIn("--max-size", out)
        code, out, _ = run(bx.main, "extract", path, os.path.join(self.tmp, "o"), "--max-size", "3")
        self.assertEqual(code, 0, out)

    def test_bare_name_with_data(self):
        data = os.path.join(self.tmp, "Data")
        os.makedirs(data)
        shutil.copy(os.path.join(FIX, "a1.ba2"), os.path.join(data, "My Mod - Main.ba2"))
        code, out, _ = run(bx.main, "list", "My Mod - Main.ba2", "--data", data)
        self.assertEqual(code, 0)
        self.assertIn("alpha.pex", out.lower())
        code, _, err = run(bx.main, "list", "Missing.ba2", "--data", data)
        self.assertEqual(code, 2)
        self.assertIn("--data", err)

    def test_where_runs(self):
        code, out, _ = run(bx.main, "where")
        self.assertEqual(code, 0)
        self.assertTrue(out.strip())

    def test_log_file(self):
        logf = os.path.join(self.tmp, "b.log")
        run(bx.main, "list", os.path.join(FIX, "a1.ba2"), "--log", logf)
        with open(logf, encoding="utf-8") as f:
            self.assertIn("type GNRL, 2 files", f.read())

    def test_bad_arguments(self):
        self.assertEqual(run(bx.main)[0], 2)
        self.assertEqual(run(bx.main, "extract", "x.ba2")[0], 2)
        self.assertEqual(run(bx.main, "--version")[0], 0)


class ModelReader(Temp):
    """model_render.py on made-up models (tests/nif_writer.py)."""

    def read(self, blocks, meshes=None, strings=(), **header):
        meshes = {"GEOMETRIES/MADE/UP.MESH": nw.mesh()} if meshes is None else meshes
        return mr.read_model(nw.nif(blocks, strings, **header), "made.nif",
                             lambda key: (meshes[key], key) if key in meshes else None)

    def refused(self, text, *args, **kw):
        with self.assertRaises(mr.ModelError) as caught:
            self.read(*args, **kw)
        self.assertIn(text, str(caught.exception))
        self.assertIn(".", str(caught.exception))   # names a file
        self.assertNotIn("\n", str(caught.exception))

    def assertPoints(self, got, want):
        for a, b in zip(got, want):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, places=5)
        self.assertEqual(len(got), len(want))

    def test_transforms_stack_from_the_root(self):
        quarter = (0, -1, 0, 1, 0, 0, 0, 0, 1)   # X goes to Y, Y goes to -X
        parts = self.read([nw.node([1], at=(10, 0, 0), rot=quarter, scale=2.0),
                           nw.geometry(at=(1, 0, 0), shader=2, skin=0), nw.shader(0)],
                          strings=["mats\\made.mat"])
        # child origin: (10,0,0) + 2 * quarter(1,0,0) = (10,2,0)
        self.assertPoints(parts[0].vertices, [(10, 2, 0), (10, 4, 0), (8, 2, 0)])
        self.assertEqual(parts[0].triangles, [(0, 1, 2)])
        self.assertEqual(parts[0].material, "mats\\made.mat")
        self.assertTrue(parts[0].skinned)

    def test_rotations_multiply_parent_first(self):
        quarter_z = (0, -1, 0, 1, 0, 0, 0, 0, 1)
        quarter_x = (1, 0, 0, 0, 0, -1, 0, 1, 0)   # Y goes to Z
        parts = self.read([nw.node([1], rot=quarter_z), nw.geometry(rot=quarter_x)])
        # (0,1,0) -> quarter_x -> (0,0,1) -> quarter_z -> (0,0,1); (1,0,0) -> (1,0,0) -> (0,1,0)
        self.assertPoints(parts[0].vertices, [(0, 0, 0), (0, 1, 0), (0, 0, 1)])

    def test_hidden_objects_and_their_children_are_skipped(self):
        parts = self.read([nw.node([1, 2, 4]), nw.geometry(), nw.node([3], flags=1),
                           nw.geometry(), nw.geometry(flags=1)])
        self.assertEqual(len(parts), 1)

    def test_editor_markers_are_skipped(self):
        parts = self.read([nw.node([1, 2, 3]), nw.geometry(), nw.geometry(name=0), nw.node([4], name=1),
                           nw.geometry()], strings=["EditorMarker:9", "VisibilityEditorMarker"])
        self.assertEqual(len(parts), 1)

    def test_switch_node_draws_only_the_active_child(self):
        parts = self.read([nw.switch([1, 2], 1), nw.geometry(at=(1, 0, 0)), nw.geometry(at=(5, 0, 0))])
        self.assertEqual([p.vertices[0][0] for p in parts], [5.0])

    def test_mesh_path_with_folder_and_extension_already(self):
        parts = self.read([nw.node([1]), nw.geometry(path="Geometries\\Made\\Up.MESH")])
        self.assertEqual(len(parts), 1)

    def test_mesh_scale(self):
        parts = self.read([nw.node([1]), nw.geometry()], {"GEOMETRIES/MADE/UP.MESH": nw.mesh(scale=3.0)})
        self.assertPoints(parts[0].vertices, [(0, 0, 0), (3, 0, 0), (0, 3, 0)])

    def test_a_mesh_inside_the_nif(self):
        parts = self.read([nw.node([1], at=(10, 0, 0)), nw.geometry(inside=nw.mesh(scale=2.0), shader=2, skin=0),
                           nw.shader(0)], {}, strings=["mats\\made.mat"])        # no .mesh file anywhere
        self.assertPoints(parts[0].vertices, [(10, 0, 0), (12, 0, 0), (10, 2, 0)])
        self.assertEqual(parts[0][1:], ([(0, 1, 2)], "mats\\made.mat", True))

    def test_one_mesh_inside_the_nif_and_one_outside(self):
        for order in ((nw.geometry(inside=nw.mesh(scale=2.0)), nw.geometry()),
                      (nw.geometry(), nw.geometry(inside=nw.mesh(scale=2.0)))):
            parts = self.read([nw.node([1, 2]), *order])
            self.assertEqual({p.vertices[1][0] for p in parts}, {1.0, 2.0})

    def test_a_damaged_mesh_inside_the_nif(self):
        whole = nw.mesh()
        after = nw.geometry(inside=nw.mesh([(1, 1, 1)] * 500))      # bytes that a read past the block would take
        for bad in (whole[:20], whole[:40],                         # cut off in the indices and in the positions
                    struct.pack("<II", 2, 300_000) + whole[8:],     # more indices than the block holds
                    struct.pack("<II3HfII", 2, 3, 0, 1, 2, 1.0, 0, 60_000) + whole[26:],
                    struct.pack("<II3HfII", 2, 3, 0, 1, 2, 1.0, 0, 70_000) + whole[26:]):
            self.refused("made.nif: damaged (", [nw.node([1, 2]), nw.geometry(inside=bad), after])
        self.refused("made.nif: .mesh version 3", [nw.node([1]), nw.geometry(inside=nw.mesh(version=3))])

    def test_deep_tree(self):
        blocks = [nw.node([i + 1]) for i in range(3000)] + [nw.geometry()]
        self.assertEqual(len(self.read(blocks)), 1)

    def test_a_block_listed_twice_is_drawn_once(self):
        self.assertEqual(len(self.read([nw.node([1, 2, 2]), nw.geometry(), nw.geometry()])), 2)
        self.refused("no visible geometry", [nw.node([0])])   # a loop ends

    def test_refusals(self):
        one = [nw.node([1]), nw.geometry()]
        self.refused("not a Starfield model", one, bs=130)
        self.refused("not a Starfield model", one, version=0x14000005)
        self.refused("no visible geometry", [nw.node([1]), nw.geometry(flags=1)])
        self.refused("references to other models", [nw.node([1]), nw.node(kind="BSWeakReferenceNode")])
        self.refused("geometries/made/up.mesh was not found", one, {})
        self.refused("version 3", one, {"GEOMETRIES/MADE/UP.MESH": nw.mesh(version=3)})
        with self.assertRaises(mr.ModelError) as caught:
            mr.read_model(b"not a model\n", "made.nif", None)
        self.assertIn("not a NIF", str(caught.exception))

    def test_limits(self):
        one = [nw.node([1]), nw.geometry()]
        inside = nw.geometry(inside=nw.mesh())
        for name, value, text in (("MAX_TRIANGLES", 1, "too many"), ("MAX_VERTICES", 5, "too many"),
                                  ("MAX_FILE", 100, "too large")):
            for two in ((nw.geometry(), nw.geometry()), (inside, inside), (inside, nw.geometry())):
                with self.subTest(limit=name), mock.patch.object(mr, name, value):
                    self.refused(text, [nw.node([1, 2]), *two])
        self.assertEqual(len(self.read(one)), 1)

    def test_damaged_files(self):
        key = "GEOMETRIES/MADE/UP.MESH"
        one = [nw.node([1]), nw.geometry()]
        huge_count = struct.pack("<II", 2, 300_000)   # far more indices than the file holds
        no_vertices = struct.pack("<IIfII", 2, 0, 1.0, 0, 0xFFFF)
        for bad in (nw.mesh()[:20], huge_count, no_vertices, nw.mesh(indices=(0, 1, 3)),
                    nw.mesh(indices=(0, 1)), nw.mesh(scale=float("nan"))):
            self.refused("damaged", one, {key: bad})
        for blocks in ([nw.node([7]), nw.geometry()], [nw.node([1]), nw.geometry(at=(float("inf"), 0, 0))],
                       [("NiNode", b"\0" * 10)]):
            self.refused("damaged", blocks)
        whole = nw.nif(one)
        for bad in (whole[:-1], whole + b"\0", whole[:60], whole[:len(whole) // 2]):
            with self.assertRaises(mr.ModelError) as caught:
                mr.read_model(bad, "made.nif", None)
            self.assertIn("damaged", str(caught.exception))

    def test_every_cut_of_a_model_is_refused_cleanly(self):
        for part in (nw.geometry(shader=2), nw.geometry(shader=2, inside=nw.mesh())):
            whole = nw.nif([nw.node([1]), part, nw.shader(0)], ["m"])
            for n in range(len(whole)):
                with self.assertRaises(mr.ModelError):
                    mr.read_model(whole[:n], "made.nif", None)

    def test_glass_is_told_by_the_file_name(self):
        for name in ("Glass\\Clear01", "glass\\PlasticCheapTransparent01", "hourglass\\HourGlass_Glass",
                     "glass/GlassGreen", "a\\Label_Decal"):
            self.assertTrue(mr._left_out(f"mats\\{name}.mat"), name)
        for name in ("glass\\Diamond01", "scienceglass\\CellSample", "hourglass\\HourGlass_Case",
                     "glass\\GlassOpaque01", "PlasticFiberGlass01", "glass/Liquid01"):
            self.assertFalse(mr._left_out(f"mats\\{name}.mat"), name)

    def test_an_object_or_set_named_glass_is_not_glass(self):
        for name in ("lab\\ScienceGlassPlastic01", "lab\\ScienceGlassLiquid02", "desk\\MagnifyingGlassDesktop01",
                     "a\\Magnifying_Glass_Handle", "a\\EyeGlasses_Frame", "a\\SunGlasses_Frame", "a\\SpyGlass_Brass"):
            self.assertFalse(mr._left_out(f"mats\\{name}.mat"), name)
        for name in ("lab\\ScienceGlass_GlassClean01", "desk\\MagnifyingGlass_LensGlass", "a\\SunGlasses_Glass",
                     "lab\\ScienceGlassDecal01"):
            self.assertTrue(mr._left_out(f"mats\\{name}.mat"), name)

    def test_command_without_the_packages_says_what_to_install(self):
        nif = self.write("meshes/thing.nif", nw.nif([nw.node([1]), nw.geometry()]))
        out_png = os.path.join(self.tmp, "p.png")
        with mock.patch.dict(sys.modules, {"numpy": None}):
            code, out, err = run(mr.main, nif, out_png, "--data", self.tmp)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("python -m pip install numpy==2.4.6 pillow==13.0.0", err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertFalse(os.path.exists(out_png))

    def test_the_install_line_says_when_user_packages_are_hidden(self):
        nif = self.write("meshes/thing.nif", nw.nif([nw.node([1]), nw.geometry()]))
        flags = {name: getattr(sys.flags, name) for name in dir(sys.flags) if not name.startswith("_")}
        for hidden in (1, 0):                                   # python -I sets no_user_site
            with mock.patch.dict(sys.modules, {"numpy": None}), \
                    mock.patch.object(sys, "flags", types.SimpleNamespace(**{**flags, "no_user_site": hidden})):
                code, _, err = run(mr.main, nif, os.path.join(self.tmp, "p.png"), "--data", self.tmp)
            self.assertEqual(code, 2, err)
            self.assertEqual("run without -I" in err, bool(hidden), err)
            self.assertEqual(len(err.strip().splitlines()), 1, err)

    def test_isolated_mode_finds_its_sibling(self):
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "model_render.py"), "--version"],
                           capture_output=True, text=True, cwd=tempfile.gettempdir())
        self.assertEqual(r.returncode, 0, r.stderr)


@unittest.skipUnless(HAVE_DRAWING, "numpy and Pillow are not installed")
class ModelPictures(Temp):
    """model_render.py's pictures of made-up models. Every run names --data or a fake game folder."""

    UPRIGHT = [(0, 0, 0), (32767, 0, 0), (0, 0, 32767)]      # in the XZ plane: right angle at the origin

    def model(self, blocks=None, strings=(), meshes=(("made\\up", None),)):
        for name, data in meshes:
            self.write("geometries/" + name.replace("\\", "/") + ".mesh", data or nw.mesh(self.UPRIGHT))
        return self.write("meshes/made/thing.nif", nw.nif(blocks or [nw.node([1]), nw.geometry()], strings))

    def draw(self, model, *args, name="p.png", data=None):
        out_png = os.path.join(self.tmp, name)
        code, out, err = run(mr.main, model, out_png, "--data", data or self.tmp, *args)
        self.assertEqual(code, 0, err)
        with Image.open(out_png) as picture:
            return picture.convert("RGB"), out

    def refused(self, text, *args):
        code, out, err = run(mr.main, *args)
        self.assertEqual((code, out), (2, ""), err)
        self.assertIn(text, err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)

    def drawn(self, picture):
        """The fraction of the picture that isn't the background, and the box around it."""
        bg = picture.getpixel((0, 0))
        hits = [(x, y) for y in range(picture.height) for x in range(picture.width)
                if picture.getpixel((x, y)) != bg]
        if not hits:
            return 0, None
        xs, ys = zip(*hits)
        return len(hits) / (picture.width * picture.height), (min(xs), min(ys), max(xs), max(ys))

    @unittest.skipUnless(os.name == "nt", "Windows only: its DLL search includes the working folder")
    def test_no_dll_is_loaded_from_the_working_folder(self):
        import _ctypes
        shutil.copy(_ctypes.__file__, os.path.join(self.tmp, "planted.dll"))    # any real DLL will do
        code = """if True:
            import ctypes, importlib.util, sys
            spec = importlib.util.spec_from_file_location("model_render", sys.argv[1])
            mr = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mr)
            kernel32 = ctypes.WinDLL("kernel32")
            kernel32.LoadLibraryW.restype = ctypes.c_void_p
            kernel32.FreeLibrary.argtypes = [ctypes.c_void_p]
            before = kernel32.LoadLibraryW("planted.dll")       # how Pillow asks for fribidi
            kernel32.FreeLibrary(before)
            mr._imaging()
            print(bool(before), bool(kernel32.LoadLibraryW("planted.dll")))"""
        r = subprocess.run([sys.executable, "-I", "-c", code, os.path.join(ROOT, "model_render.py")],
                           capture_output=True, text=True, cwd=self.tmp)
        self.assertEqual(r.stdout.strip(), "True False", r.stderr)

    def test_front_view_shape_size_and_background(self):
        picture, out = self.draw(self.model(), "--view", "front", "--size", "100", "--background", "#102030")
        self.assertEqual(picture.size, (100, 100))
        self.assertEqual(picture.getpixel((0, 0)), (16, 32, 48))
        share, box = self.drawn(picture)
        self.assertAlmostEqual(share, 0.37, delta=0.04)           # half of the 86% square
        for got, want in zip(box, (7, 7, 92, 92)):
            self.assertAlmostEqual(got, want, delta=2)
        # Seen from the +Y side, the model's +X is on the left: the right angle is at the lower right.
        self.assertNotEqual(picture.getpixel((85, 85)), (16, 32, 48))
        self.assertEqual(picture.getpixel((15, 15)), (16, 32, 48))
        self.assertIn("1 part(s), 1 triangles, size 1.00 x 0.00 x 1.00 m", out)
        self.assertIn("view front", out)

    def test_a_mesh_inside_the_nif_makes_the_same_picture(self):
        outside, _ = self.draw(self.model(), "--size", "100", name="outside.png")
        nif = self.write("alone/thing.nif", nw.nif([nw.node([1]), nw.geometry(inside=nw.mesh(self.UPRIGHT))]))
        inside, out = self.draw(nif, "--size", "100", name="inside.png", data=os.path.dirname(nif))
        self.assertIn("1 part(s), 1 triangles, size 1.00 x 0.00 x 1.00 m", out)
        self.assertEqual(inside.tobytes(), outside.tobytes())

    def test_size_ignores_a_vertex_no_triangle_uses(self):
        stray = nw.mesh([(0, -32767, 0)] + self.UPRIGHT, (1, 2, 3))
        _, out = self.draw(self.model(meshes=[("made\\up", stray)]), "--size", "64")
        self.assertIn("size 1.00 x 0.00 x 1.00 m", out)

    def test_views(self):
        nif = self.model()
        for view in ("side", "top"):                              # an upright plane is edge-on from these
            picture, _ = self.draw(nif, "--view", view, "--size", "64", name=view + ".png")
            self.assertEqual(self.drawn(picture)[0], 0, view)
        picture, _ = self.draw(nif, "--size", "64")
        self.assertGreater(self.drawn(picture)[0], 0.2)
        sheet, _ = self.draw(nif, "--view", "all", "--size", "256", name="all.png")
        self.assertEqual(sheet.size, (256, 256))
        self.assertNotEqual(sheet.getpixel((236, 110)), sheet.getpixel((0, 255)))   # the front view, top right

    def test_the_nearer_part_hides_the_farther_one(self):
        # From the front (+Y) a flat part at y = 1 is in front of a tilted one at y = -1.
        tilted = [(0, 0, 0), (32767, 32767, 0), (0, 0, 32767)]
        meshes = (("made\\up", None), ("made\\tilted", nw.mesh(tilted)))
        near, far = nw.geometry(at=(0, 1, 0)), nw.geometry(path="made\\tilted", at=(0, -1, 0))
        alone, _ = self.draw(self.model([nw.node([1]), near], meshes=meshes), "--view", "front", name="a.png")
        for n, order in enumerate(((near, far), (far, near))):
            both, _ = self.draw(self.model([nw.node([1, 2]), *order], meshes=meshes), "--view", "front",
                                name=f"b{n}.png")
            self.assertEqual(both.getpixel((700, 700)), alone.getpixel((700, 700)))

    def test_decals_and_glass_are_left_out_and_counted(self):
        blocks = [nw.node([1, 2, 3]), nw.geometry(), nw.geometry(shader=4), nw.geometry(shader=5),
                  nw.shader(0), nw.shader(1)]
        strings = ["mats\\a_Decal.mat", "mats\\Glass01.mat"]
        _, out = self.draw(self.model(blocks, strings))
        self.assertIn("note: 2 decal or glass part(s) left out", out)
        self.assertIn("1 part(s), 1 triangles", out)
        only = self.model([nw.node([1]), nw.geometry(shader=2), nw.shader(0)], strings)
        self.refused("decals or glass", only, os.path.join(self.tmp, "n.png"), "--data", self.tmp)

    def test_opaque_glass_and_fiberglass_are_drawn(self):
        blocks = [nw.node([1, 2, 3]), nw.geometry(shader=4), nw.geometry(shader=5), nw.geometry(shader=6),
                  nw.shader(0), nw.shader(1), nw.shader(2)]
        strings = ["mats\\glass\\GlassCleanOpaqueDark01.mat", "mats\\PlasticFiberGlass01.mat",
                   "mats\\glass\\Clear01.mat"]
        _, out = self.draw(self.model(blocks, strings))
        self.assertIn("note: 1 decal or glass part(s) left out", out)
        self.assertIn("2 part(s), 2 triangles", out)

    def test_skinned_note(self):
        _, out = self.draw(self.model([nw.node([1]), nw.geometry(skin=0)]))
        self.assertIn("without a skeleton", out)

    def test_archives_loose_files_and_the_order_of_places(self):
        nif = nw.nif([nw.node([1]), nw.geometry()])
        small, tall = nw.mesh(self.UPRIGHT), nw.mesh(self.UPRIGHT, scale=2.0)
        first = self.write("one/a.ba2", writer.gnrl([("Meshes\\Made\\Thing.nif", nif),
                                                     ("Geometries\\Made\\Up.mesh", small)]))
        second = self.write("two/b.ba2", writer.gnrl([("geometries/made/up.mesh", tall)]))
        one, two = os.path.dirname(first), os.path.dirname(second)
        for name in ("meshes\\made\\thing.nif", "made/thing.nif"):   # with or without meshes
            _, out = self.draw(name, "--force", data=one)
            self.assertIn("size 1.00 x 0.00 x 1.00 m", out)
        for a, b, want in ((first, second, "1.00"), (second, first, "2.00"), (one, two, "1.00")):
            _, out = self.draw("made/thing.nif", "--force", "--data", b, data=a)
            self.assertIn(f"size {want} x", out, (a, b))
        self.write("two/Geometries/Made/Up.MESH", nw.mesh(self.UPRIGHT, scale=3.0))
        _, out = self.draw("made/thing.nif", "--force", "--data", two, data=one)
        self.assertIn("size 3.00 x", out)                           # loose beats an earlier archive
        self.write("one/z.ba2", writer.gnrl([("meshes/made/thing.nif", b"not a model\n")]))
        self.refused("z.ba2", "made/thing.nif", os.path.join(self.tmp, "z.png"), "--data", one)   # sorts last

    def test_the_games_own_archives_come_after_all_others(self):
        nif = nw.nif([nw.node([1]), nw.geometry()])
        meshes = lambda scale: ("geometries/made/up.mesh", nw.mesh(self.UPRIGHT, scale=scale))
        self.write("data/Starfield - Meshes01.ba2", writer.gnrl([("meshes/made/thing.nif", nif), meshes(1.0)]))
        self.write("data/Starfield - MeshesPatch.ba2", writer.gnrl([meshes(2.0)]))
        folder = os.path.join(self.tmp, "data")
        _, out = self.draw("made/thing.nif", data=folder)
        self.assertIn("size 2.00 x", out)                     # between the game's own, the name that sorts last
        self.write("data/AMod - Main.ba2", writer.gnrl([meshes(3.0)]))
        _, out = self.draw("made/thing.nif", "--force", data=folder)
        self.assertIn("size 3.00 x", out)                     # a mod's archive, though its name sorts first

    def test_a_damaged_archive_in_a_folder_says_how_to_get_past_it(self):
        nif = self.write("meshes/thing.nif", nw.nif([nw.node([1]), nw.geometry()]))
        out_png = os.path.join(self.tmp, "p.png")
        for n, name in enumerate(("Some - Main.ba2", "Starfield - Meshes01.ba2", "ShatteredSpace - Main01.ba2")):
            bad = self.write(f"data{n}/{name}", b"")
            self.refused(name, nif, out_png, "--data", os.path.dirname(bad))
            self.refused("(damaged or not a whole BA2). If it belongs to the game or an official add-on, verify the game "
                         "files in Steam or the Xbox app. If it is a mod's, move it out of the folder. Then run again.",
                         nif, out_png, "--data", os.path.dirname(bad))

    def test_an_archive_of_an_unknown_version_or_type_asks_for_a_newer_tool(self):
        nif = self.write("meshes/thing.nif", nw.nif([nw.node([1]), nw.geometry()]))
        out_png = os.path.join(self.tmp, "p.png")
        newer = ("Look for a newer version of sf-pex-tools at https://github.com/taosecurity/sf-pex-tools/releases. "
                 "If there is none, the file may be damaged.")
        old = (" If it belongs to the game or an official add-on, verify the game files in Steam or the Xbox app. "
               "If it is a mod's, move it out of the folder. Then run again.")
        whole = writer.gnrl([("a.txt", b"a")])
        for n, (data, what) in enumerate(((writer.gnrl([("a.txt", b"a")], version=9), "BA2 version 9 is not supported"),
                                          (whole.replace(b"GNRL", b"ABCD"), "archive type 'ABCD' is not supported"))):
            with self.subTest(what=what):
                bad = os.path.normpath(self.write(f"data{n}/Starfield - Meshes01.ba2", data))
                for given, end in ((os.path.dirname(bad), newer + old), (bad, newer[:newer.index(" If there")])):
                    code, out, err = run(mr.main, nif, out_png, "--data", given)
                    self.assertEqual((code, out), (2, ""), err)
                    self.assertIn(f"{bad}: {what}", err)
                    self.assertTrue(err.rstrip().endswith(end), err)

    def test_an_odd_size_sheet_is_the_size_asked(self):
        sheet, out = self.draw(self.model(), "--view", "all", "--size", "255")
        self.assertEqual(sheet.size, (255, 255))
        self.assertIn("255 x 255", out)

    def test_a_pillow_too_old_for_the_sheet_says_what_to_install(self):
        nif = self.model()
        with mock.patch("PIL.ImageFont.load_default", side_effect=TypeError("size")):
            self.refused("python -m pip install pillow==13.0.0", nif, os.path.join(self.tmp, "p.png"), "--data",
                         self.tmp, "--view", "all")

    def test_a_folder_as_the_picture_is_not_a_job_for_force(self):
        nif = self.model()
        folder = os.path.join(self.tmp, "out.png")
        os.mkdir(folder)
        for extra in ([], ["--force"]):
            code, _, err = run(mr.main, nif, folder, "--data", self.tmp, *extra)
            self.assertEqual(code, 2, err)
            self.assertIn("that is a folder", err)
            self.assertNotIn("--force", err)

    def test_the_game_folder_is_searched_without_data(self):
        nif = self.write("work/meshes/thing.nif", nw.nif([nw.node([1]), nw.geometry()]))
        self.write("game/geometries/made/up.mesh", nw.mesh())
        game = os.path.join(self.tmp, "game")
        with mock.patch.object(mr.ba2_extract, "find_data_folders", return_value=[game]):
            code, _, err = run(mr.main, nif, os.path.join(self.tmp, "p.png"))
        self.assertEqual(code, 0, err)

    def test_the_picture_is_not_replaced_without_force(self):
        nif = self.model()
        out_png = self.write("p.png", b"mine")
        self.refused("--force", nif, out_png, "--data", self.tmp)
        self.assertEqual(read(out_png), b"mine")
        self.draw(nif, "--force")
        self.assertTrue(read(out_png).startswith(b"\x89PNG"))

    def test_bad_requests(self):
        nif = self.model()
        out_png = os.path.join(self.tmp, "p.png")
        ask = [nif, out_png, "--data", self.tmp]
        before = read(nif)
        self.refused(".png", nif, os.path.join(self.tmp, "p.jpg"), "--data", self.tmp)
        self.refused(".png", nif, nif, "--data", self.tmp, "--force")
        self.refused("64 to 4096", *ask, "--size", "63")
        self.refused("64 to 4096", *ask, "--size", "4097")
        self.refused('not a color. Give a name such as white, or "#rrggbb" in quotes.', *ask, "--background", "nothing")
        self.refused("not a color", *ask, "--background", "rgb(300,0,0)")
        self.refused("not a folder or a .ba2", nif, out_png, "--data", nif)
        self.refused("by its path", nif, out_png, "--data", "Some Game - Meshes.ba2")
        self.refused("Make the folder first", nif, os.path.join(self.tmp, "none", "p.png"), "--data", self.tmp)
        self.refused("not a BA2", "gone.nif", out_png, "--data", self.write("broken/bad.ba2", b"x" * 40))
        self.refused("meshes/no/such.nif", "no/such.nif", out_png, "--data", self.tmp)
        self.refused("--log", *ask, "--log", nif)
        self.assertEqual(read(nif), before)
        self.assertFalse(os.path.exists(out_png))

    def test_log(self):
        log_file = os.path.join(self.tmp, "run.log")
        self.draw(self.model(), "--log", log_file)
        text = read(log_file).decode("utf-8")
        self.assertIn("geometries/made/up.mesh: ", text)
        self.assertIn("material (none)", text)


class NewerVersion(Temp):
    """A file of a format newer than the tool gets one sentence about a newer version; an older one doesn't."""

    SENTENCE = "Look for a newer version of sf-pex-tools at https://github.com/taosecurity/sf-pex-tools/releases."

    def assertSays(self, message):
        self.assertEqual(message.count(self.SENTENCE), 1, message)
        self.assertNotIn("..", message)

    def pex_message(self, header):
        data = header + read(fixture_pex("summary", "PexDoor"))[len(header):]
        with self.assertRaises(pc.PexError) as caught:
            pc.read_pex_bytes(data, "made.pex")
        return str(caught.exception)

    def test_a_newer_archive_version_or_type(self):
        whole = writer.gnrl([("a.txt", b"a")])
        for name, data in (("v.ba2", writer.gnrl([("a.txt", b"a")], version=9)),
                           ("t.ba2", whole.replace(b"GNRL", b"ABCD"))):
            path = self.write(name, data)
            for main, args in ((bx.main, ("list", path)), (pc.main, ("compare", path, path))):
                with self.subTest(name=name, tool=main.__module__):
                    code, _, err = run(main, *args)
                    self.assertEqual(code, 2, err)
                    self.assertSays(err)

    def test_a_newer_script_version(self):
        for major, minor in ((3, 13), (4, 0)):
            with self.subTest(version=(major, minor)):
                self.assertSays(self.pex_message(struct.pack("<IBB", 0xFA57C0DE, major, minor)))

    def test_an_older_or_foreign_script_is_not_called_newer(self):
        for header in (struct.pack("<IBB", 0xFA57C0DE, 3, 2), struct.pack("<IBB", 0xFA57C0DE, 2, 99),
                       struct.pack("<I", 0xDEC057FA), b"abcd"):   # the second is a Skyrim script
            with self.subTest(header=header):
                self.assertNotIn("newer version", self.pex_message(header))

    def test_a_newer_mesh_version(self):
        with self.assertRaises(mr.ModelError) as caught:
            mr.parse_mesh(nw.mesh(version=3), "made.mesh")
        self.assertSays(str(caught.exception))

    def nif_message(self, **header):
        with self.assertRaises(mr.ModelError) as caught:
            mr.read_model(nw.nif([nw.node([1]), nw.geometry()], **header), "made.nif", None)
        return str(caught.exception)

    def test_a_newer_model_version(self):
        self.assertSays(self.nif_message(version=0x14020008))

    def test_an_older_model_is_not_called_newer(self):
        for header in ({"version": 0x14000005}, {"bs": 130}):     # another game's model
            with self.subTest(header=header):
                self.assertNotIn("newer version", self.nif_message(**header))


class Release(unittest.TestCase):
    def test_the_build_refuses_a_script_with_another_version(self):
        br = load("build_release", os.path.join(ROOT, "build_release.py"))
        for other in ("ba2_extract.py", "model_render.py"):
            with mock.patch.object(br, "script_version", lambda name: "9" if name == other else "1"), \
                    mock.patch.object(sys, "argv", ["build_release.py", "--allow-dirty"]), \
                    self.assertRaises(SystemExit) as caught:
                br.main()
            self.assertIn(other, str(caught.exception.code))

    def test_the_bundled_model_is_what_its_writer_makes(self):
        maker = load("make_model", os.path.join(ROOT, "tests", "fixtures", "make_model.py"))
        for name, data in maker.files().items():
            self.assertEqual(read(os.path.join(ROOT, "tests", "fixtures", "model", *name.split("/"))), data, name)


class CommandLine(unittest.TestCase):
    def test_isolated_mode_finds_its_sibling(self):
        """python -I leaves the script's folder off sys.path; pex_compare must still load ba2_extract."""
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "pex_compare.py"), "compare",
                            os.path.join(FIX, "a1.ba2"), os.path.join(PEX, "a2")],
                           capture_output=True, text=True, cwd=tempfile.gettempdir())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def closed_early(self, tool, *args, both=False):
        """(exit code, stderr) of a tool whose output nobody reads any more, as after `| head -5`, or with `both` after
        `2>&1 | head -5`."""
        p = subprocess.Popen([sys.executable, "-I", os.path.join(ROOT, tool), *args], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT if both else subprocess.PIPE)
        p.stdout.close()
        if both:
            return p.wait(), ""
        err = p.stderr.read().decode()
        p.stderr.close()
        return p.wait(), err

    def test_a_pipe_that_closes_early_ends_quietly(self):
        with tempfile.TemporaryDirectory(prefix="sfpextest-") as tmp:
            for i in range(40):  # more output than is kept back until the end
                shutil.copytree(os.path.join(PEX, "summary"), os.path.join(tmp, str(i)))
            big = os.path.join(tmp, "big.ba2")
            with open(big, "wb") as f:
                f.write(writer.gnrl([(f"made/{'x' * 90}{i}.txt", b"x") for i in range(300)]))
            for args in (["pex_compare.py", "summary", tmp], ["pex_compare.py", "summary", tmp, "--json"],
                         ["pex_compare.py", "summary", tmp, "--calls", "refs", "--json"],
                         ["pex_compare.py", "compare", tmp, PEX], ["pex_compare.py", "compare", tmp, PEX, "--json"],
                         ["pex_compare.py", "summary", tmp, "--against", os.path.join(PEX, "a1"), "--json"],
                         ["pex_compare.py", "dump", fixture_pex("a1", "Alpha")], ["pex_compare.py", "--help"],
                         ["ba2_extract.py", "list", big], ["ba2_extract.py", "list", os.path.join(FIX, "a1.ba2")],
                         ["model_render.py", "--help"]):
                self.assertEqual(self.closed_early(*args), (2, ""), args)

    def test_a_closed_pipe_that_also_has_the_messages_gives_the_same_exit_code(self):
        with tempfile.TemporaryDirectory(prefix="sfpextest-") as tmp:
            big = os.path.join(tmp, "big.ba2")
            with open(big, "wb") as f:
                f.write(writer.gnrl([(f"made/{'x' * 90}{i}.txt", b"x") for i in range(300)]))
            for args in (["ba2_extract.py", "extract", big, os.path.join(tmp, "out")],
                         ["ba2_extract.py", "list", big, "--verbose"],
                         ["pex_compare.py", "summary", PEX, "--verbose"], ["pex_compare.py", "summary", tmp],
                         ["pex_compare.py", "no-such-command"], ["model_render.py", tmp, tmp, "--verbose"]):
                self.assertEqual(self.closed_early(*args, both=True)[0], 2, args)

    def test_output_that_cant_be_written_at_the_end_is_an_error(self):
        class FullDisk(io.StringIO):
            def flush(self):
                raise OSError(28, "No space left on device")

            def fileno(self):
                return spare.fileno()

        err = io.StringIO()
        with tempfile.TemporaryFile() as spare, mock.patch.object(sys, "stdout", FullDisk()), \
                contextlib.redirect_stderr(err):
            self.assertEqual(bx.run(lambda: 0), 2)
        self.assertEqual(err.getvalue(), "error: [Errno 28] No space left on device\n")

    def test_extract_says_so_when_a_closed_pipe_stops_it(self):
        with tempfile.TemporaryDirectory(prefix="sfpextest-") as tmp:
            big = os.path.join(tmp, "big.ba2")
            with open(big, "wb") as f:
                f.write(writer.gnrl([(f"made/{'x' * 90}{i}.txt", b"x") for i in range(300)]))
            code, err = self.closed_early("ba2_extract.py", "extract", big, os.path.join(tmp, "out"))
            self.assertEqual(code, 2)
            self.assertIn("some files may be missing", err)
            self.assertLess(len(os.listdir(os.path.join(tmp, "out", "made"))), 300)


if __name__ == "__main__":
    unittest.main()

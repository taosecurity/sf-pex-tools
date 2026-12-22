# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Compare compiled Papyrus scripts (.pex) by meaning, not by bytes, and summarize what they do.

Two builds of the same Starfield script never match byte for byte: the compiler stores every name in a
string table in a different order each time, and Starfield's PapyrusAssembler.exe also shuffles user flags,
variables, properties, functions and locals on every run. This tool reads each .pex, replaces every
string-table number with the text it stands for, puts the sections whose order means nothing in a fixed
order, and writes a plain listing. Two scripts are equivalent when their listings match.

  python -I pex_compare.py dump    <file.pex>                  print the listing
  python -I pex_compare.py compare <A> <B>                     compare two scripts, or every script in two places
  python -I pex_compare.py summary <A>                         what a script, or every script in one place, does
  python -I pex_compare.py summary <A> --against <original>    what it changed from the original

<A> and <B> are two .pex files, or two collections of scripts in any mix: a folder (searched below it) or a
.ba2 archive (read in memory, nothing is extracted). Scripts are matched by their path under "Scripts/".

`summary` lists each script's parent, properties with their defaults or read-only values, variables,
events and functions, and the functions each one calls with a count, after a total for all the scripts. --calls <names> shows only the calls to
those functions instead, each with what it is called on and its arguments (as code rebuilt from the compiled
script, so it can differ from the source); --calls refs stands for the game functions that move, disable or
delete references. A call is named after the type of what it is made on, unless one of the scripts read shows which
parent has the function, so --calls <Type.Function> also says which other types that function was called on.

summary <A> --against <original> shows only what <A> changed from the original scripts of the same name (such as the
game's, in "Starfield - Misc.ba2"): the properties, variables, struct members, guards and functions added (+),
removed (-) or changed, and the calls each function gained or lost, with their arguments. Added, removed or changed
Debug.Trace calls don't count as a change, nor do the instructions that build their text inside the call. A text
built up in a variable of its own does count, and so does a function called inside a trace line, because it runs.
Most differences that come only from compiling with or without the compiler's optimizer don't count either (the
README lists the few that do). Not compared: documentation text, property groups, line numbers, and upper or lower
case, also in text (the compiler changes it by itself). Scripts only in the original are counted, not listed (--json
names them). Scripts are matched by the name inside them, not by their path. If <original> is one .pex file, <A> must
be one too, and the two are always compared.

Options (after the command): --ignore-debug (compare, dump: leave out line-number debug info, which changes when
only comments or blank lines move), --json (compare, summary: machine-readable result), --verbose (log to
stderr), --log <file> (log to a file).

Fallout 4 (PEX 3.9) and Starfield (PEX 3.12) scripts. Skyrim's big-endian PEX is not supported.
Never compared: the compile time, the source file's modification time, the string-table order, and where
and by whom it was built (the source file's folder, the user name and the machine name; `dump` shows them on
a "# not compared" line). Instruction order inside a function is always compared as written.
Two files that match one script name (Scripts/X.pex and X.pex, or names differing only in case) are
reported as DUPLICATE and not compared; the other scripts still are. So are two files that hold the same script,
in summary --against. There a script in which two properties, variables, struct members or functions have the same
name is UNREADABLE too.
Exit codes: 0 all equivalent (dump, summary: everything was read; summary --against: nothing changed, or only
Debug.Trace calls), 1 differences found (summary --against: a changed or new script), 2 a file could not be read,
a DUPLICATE name (summary --against: also one that is only in the original), or bad arguments. Also 2: the output
was closed before all of it was printed, as `| head -5` does.
It only reads files; it never writes them.
"""
import argparse
import collections
import difflib
import importlib.util
import json
import math
import os
import re
import struct
import sys


def _load_ba2():
    """ba2_extract.py from this script's folder (python -I leaves that folder off the import path)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ba2_extract.py")
    spec = importlib.util.spec_from_file_location("ba2_extract", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ba2_extract = _load_ba2()
say = ba2_extract.say
write_out = ba2_extract.write_out
log = ba2_extract.log  # one log for both tools, so archive details reach it too

VERSION = "0.5.0"
IDENT = "ident:"


# opcode: (name, fixed argument count, variadic). Variadic ops are followed by an int count and that many args.
OPCODES = {
    0x00: ("nop", 0, False), 0x01: ("iadd", 3, False), 0x02: ("fadd", 3, False), 0x03: ("isub", 3, False),
    0x04: ("fsub", 3, False), 0x05: ("imul", 3, False), 0x06: ("fmul", 3, False), 0x07: ("idiv", 3, False),
    0x08: ("fdiv", 3, False), 0x09: ("imod", 3, False), 0x0A: ("not", 2, False), 0x0B: ("ineg", 2, False),
    0x0C: ("fneg", 2, False), 0x0D: ("assign", 2, False), 0x0E: ("cast", 2, False), 0x0F: ("cmp_eq", 3, False),
    0x10: ("cmp_lt", 3, False), 0x11: ("cmp_le", 3, False), 0x12: ("cmp_gt", 3, False), 0x13: ("cmp_ge", 3, False),
    0x14: ("jmp", 1, False), 0x15: ("jmpt", 2, False), 0x16: ("jmpf", 2, False), 0x17: ("callmethod", 3, True),
    0x18: ("callparent", 2, True), 0x19: ("callstatic", 3, True), 0x1A: ("return", 1, False),
    0x1B: ("strcat", 3, False), 0x1C: ("propget", 3, False), 0x1D: ("propset", 3, False),
    0x1E: ("array_create", 2, False), 0x1F: ("array_length", 2, False), 0x20: ("array_getelement", 3, False),
    0x21: ("array_setelement", 3, False), 0x22: ("array_findelement", 4, False),
    0x23: ("array_rfindelement", 4, False), 0x24: ("is", 3, False), 0x25: ("struct_create", 1, False),
    0x26: ("struct_get", 3, False), 0x27: ("struct_set", 3, False), 0x28: ("array_findstruct", 5, False),
    0x29: ("array_rfindstruct", 5, False), 0x2A: ("array_add", 3, False), 0x2B: ("array_insert", 3, False),
    0x2C: ("array_removelast", 1, False), 0x2D: ("array_remove", 3, False), 0x2E: ("array_clear", 1, False),
    # Starfield (PEX 3.12) additions
    0x2F: ("array_getallmatchingstructs", 6, False), 0x30: ("lock_guards", 0, True),
    0x31: ("unlock_guards", 0, True), 0x32: ("try_lock_guards", 1, True),
}


class PexError(Exception):
    pass


class Reader:
    def __init__(self, data, name):
        self.b, self.p, self.name = data, 0, name
        self.strings = []
        self.temps = 0

    def need(self, n):
        if self.p + n > len(self.b):
            raise PexError(f"{self.name}: the file ends early at byte {self.p} (wanted {n} more; damaged or cut off)")

    def u8(self):
        self.need(1); v = self.b[self.p]; self.p += 1; return v

    def u16(self):
        self.need(2); v = struct.unpack_from("<H", self.b, self.p)[0]; self.p += 2; return v

    def u32(self):
        self.need(4); v = struct.unpack_from("<I", self.b, self.p)[0]; self.p += 4; return v

    def s32(self):
        self.need(4); v = struct.unpack_from("<i", self.b, self.p)[0]; self.p += 4; return v

    def u64(self):
        self.need(8); v = struct.unpack_from("<Q", self.b, self.p)[0]; self.p += 8; return v

    def f32(self):
        self.need(4); v = struct.unpack_from("<f", self.b, self.p)[0]; self.p += 4; return v

    def wstr(self):
        n = self.u16(); self.need(n)
        s = self.b[self.p:self.p + n].decode("utf-8", "surrogateescape"); self.p += n; return s

    def sref(self):
        i = self.u16()
        if i >= len(self.strings):
            raise PexError(f"{self.name}: string number {i} is past the end of the string table at byte {self.p - 2}")
        return self.strings[i]

    def typed(self):
        """One value as (kind, value): kind is "None", "ident", "str", "int", "float" or "bool"."""
        t = self.u8()
        if t == 0:
            return "None", None
        if t == 1:
            return "ident", self.sref()
        if t == 2:
            return "str", self.sref()
        if t == 3:
            return "int", self.s32()
        if t == 4:
            return "float", self.f32()
        if t == 5:
            return "bool", bool(self.u8())
        if t == 8:  # the type in `x is Form[]`; a type that isn't an array (`x is Form`) is stored as 1
            return "ident", self.sref()
        raise PexError(f"{self.name}: unknown value type {t} at byte {self.p - 1}")


def _is_temporary(name):
    """Whether the compiler made this variable up (::temp12). ::tempRef_var is an Auto property called tempRef."""
    return name.startswith("::temp") and name[6:].isdigit()


def _listed(typed):
    """A typed value as the listing shows it."""
    kind, v = typed
    if kind == "None":
        return "None"
    return f"{kind}:" + (v if kind == "ident" else repr(v))


def read_function(r, indent):
    """One function as (listing lines, the same function as a dict for `summary`). Temporary variables (::tempN) are renamed ::t1, ::t2 ... in the order the
    code first uses them, because the compiler numbers them per script in a build-dependent order."""
    returns, doc, userflags, flags = r.sref(), r.sref(), r.u32(), r.u8()
    head = f"{indent}returns {returns}  doc {doc!r}  userflags {userflags:#x}  flags {flags:#x}"
    param_list = [(r.sref(), r.sref()) for _ in range(r.u16())]
    params = [f"{indent}param {n} : {ty}" for n, ty in param_list]
    local_list = [(r.sref(), r.sref()) for _ in range(r.u16())]
    code = []
    for _ in range(r.u16()):
        op = r.u8()
        if op not in OPCODES:
            raise PexError(f"{r.name}: unknown opcode {op:#x} at byte {r.p - 1}")
        name, fixed, variadic = OPCODES[op]
        args = [r.typed() for _ in range(fixed)]
        if variadic:
            kind, n = count = r.typed()
            if kind != "int":
                raise PexError(f"{r.name}: variadic count is {_listed(count)} at byte {r.p}")
            if n < 0:
                raise PexError(f"{r.name}: variadic count {n} is negative at byte {r.p} (damaged)")
            args += [r.typed() for _ in range(n)]
        code.append((name, args))
    fn = {"returns": returns, "params": param_list, "locals": local_list, "native": bool(flags & 2),
          "global": bool(flags & 1), "code": code}
    code = [(name, [_listed(a) for a in args]) for name, args in code]
    rename = {}
    for _, args in code:
        for a in args:
            if a.startswith(IDENT) and _is_temporary(a[len(IDENT):]):
                temp = a[len(IDENT):]
                if temp not in rename:
                    rename[temp] = f"::t{len(rename) + 1}"
    for lname, _ in sorted(local_list, key=lambda x: (x[1], x[0])):  # temps the code never uses
        if _is_temporary(lname) and lname not in rename:
            rename[lname] = f"::t{len(rename) + 1}"
    r.temps += len(rename)
    lines = [head] + params
    lines += sorted(f"{indent}local {rename.get(n, n)} : {ty}" for n, ty in local_list)
    for i, (name, args) in enumerate(code):
        args = [IDENT + rename.get(a[len(IDENT):], a[len(IDENT):]) if a.startswith(IDENT) else a for a in args]
        lines.append(f"{indent}{i:4d} {name} " + ", ".join(args))
    return lines, fn


def _kind(name, fn):
    """"event" or "function". The compiler doesn't mark events, so this goes by the name: On..., returning nothing,
    or a handler for another script's event (::remote_...)."""
    if name.startswith("::remote_"):
        return "event"
    return "event" if name[:2].lower() == "on" and fn["returns"].lower() == "none" else "function"


def read_pex_bytes(data, name, objects=None):
    """(listing lines, debug lines, header info not compared) for one script's bytes.
    A list given as `objects` gets each script object as a dict, for `summary`.
    On PexError, e.partial holds what was read."""
    out = []
    try:
        return _read_into(data, name, out, [] if objects is None else objects)
    except PexError as e:
        e.partial = out
        raise


def _read_into(data, name, out, objects):
    """Fills `out` with the listing. Sections whose order has no meaning (user flags, variables, properties,
    functions, locals, debug entries, struct members) are sorted, because the compiler writes them in a
    build-dependent order."""
    r = Reader(data, name)
    magic = r.u32()
    if magic == 0xDEC057FA:
        raise PexError(f"{name}: a Skyrim (big-endian) script, which isn't supported (Fallout 4 and Starfield only)")
    if magic != 0xFA57C0DE:
        raise PexError(f"{name}: not a compiled Papyrus script (it doesn't start with the PEX signature)")
    major, minor, game = r.u8(), r.u8(), r.u16()
    if (major, minor) not in ((3, 9), (3, 12)):
        raise PexError(f"{name}: PEX version {major}.{minor} isn't supported (3.9 Fallout 4, 3.12 Starfield)")
    starfield = (major, minor) >= (3, 12)
    r.u64()  # compile time: never compared
    out.append(f"pex {major}.{minor} game {game}")
    # Where and by whom it was built isn't part of the code: only the source file's name is compared.
    source, user, machine = r.wstr(), r.wstr(), r.wstr()
    out.append(f"source {source.replace(chr(92), '/').rsplit('/', 1)[-1]}")
    info = [f"# not compared: source path {source!r}, user {user!r}, machine {machine!r}"]
    r.strings = [r.wstr() for _ in range(r.u16())]

    debug = []
    if r.u8():
        r.u64()  # source modification time: never compared
        for _ in range(r.u16()):
            obj, state, fn, ftype = r.sref(), r.sref(), r.sref(), r.u8()
            lines = [r.u16() for _ in range(r.u16())]
            debug.append(f"debug function {obj}.{state}.{fn} type {ftype} lines {lines}")
        for _ in range(r.u16()):
            obj, grp, doc, flags = r.sref(), r.sref(), r.sref(), r.u32()
            names = sorted(r.sref() for _ in range(r.u16()))
            debug.append(f"debug propertygroup {obj}.{grp!r} doc {doc!r} flags {flags:#x} {names}")
        for _ in range(r.u16()):
            obj, order = r.sref(), r.sref()
            names = [r.sref() for _ in range(r.u16())]  # declared (source) member order: kept as written
            debug.append(f"debug structorder {obj}.{order} {names}")
    debug.sort()

    out += sorted(f"userflag {r.sref()} = bit {r.u8()}" for _ in range(r.u16()))

    n_objects = n_functions = 0
    for _ in range(r.u16()):
        n_objects += 1
        oname = r.sref()
        size = r.u32()
        start = r.p
        parent = r.sref()
        obj = {"name": oname, "extends": parent, "properties": [], "variables": [], "functions": []}
        objects.append(obj)
        out.append(f"object {oname} extends {parent!r}")
        odoc, oconst, oflags, autostate = r.sref(), r.u8(), r.u32(), r.sref()
        out.append(f"  doc {odoc!r}  const {oconst}  userflags {oflags:#x}  autostate {autostate!r}")
        obj.update({"flags": (oconst, oflags), "autostate": autostate, "members": [], "guards": [], "states": []})
        structs = []
        for _ in range(r.u16()):
            sname = r.sref()
            block = [f"  struct {sname}"]
            for _ in range(r.u16()):
                mname, mtype, mflags = r.sref(), r.sref(), r.u32()
                mval, mconst, mdoc = r.typed(), r.u8(), r.sref()
                block.append(f"    member {mname} : {mtype}  flags {mflags:#x} = {_listed(mval)}  const {mconst}  "
                             f"doc {mdoc!r}")
                obj["members"].append({"name": f"{sname}.{mname}", "type": mtype, "value": mval, "const": bool(mconst),
                                       "flags": mflags})
            # Struct members are used by name, and their table order changes between builds of the same
            # source; the declared order is compared through the "debug structorder" line instead.
            structs.append(block[:1] + sorted(block[1:]))
        variables = []
        for _ in range(r.u16()):
            vname, vtype, vflags = r.sref(), r.sref(), r.u32()
            vval, vconst = r.typed(), r.u8()
            variables.append(f"  variable {vname} : {vtype}  flags {vflags:#x} = {_listed(vval)}  const {vconst}")
            obj["variables"].append({"name": vname, "type": vtype, "value": vval, "const": bool(vconst),
                                     "flags": vflags})
        if starfield:
            obj["guards"] = [r.sref() for _ in range(r.u16())]
        guards = [f"  guard {g}" for g in obj["guards"]]
        properties = []
        for _ in range(r.u16()):
            pname, ptype, pdoc, pflags, pfl = r.sref(), r.sref(), r.sref(), r.u32(), r.u8()
            block = [f"  property {pname} : {ptype}  doc {pdoc!r}  userflags {pflags:#x}  flags {pfl:#x}"]
            autovar = None
            if pfl & 4:
                autovar = r.sref()
                block.append(f"    autovar {autovar}")
            else:
                for bit, kind in ((1, "get"), (2, "set")):
                    if pfl & bit:
                        lines, fn = read_function(r, "      ")
                        block += [f"    {kind}"] + lines
                        obj["functions"].append(fn | {"name": pname, "state": "", "kind": kind})
                        n_functions += 1
            obj["properties"].append({"name": pname, "type": ptype, "autovar": autovar, "flags": (pflags, pfl)})
            properties.append(block)
        states = []
        for _ in range(r.u16()):
            state = r.sref()
            obj["states"].append(state)
            block = [f"  state {state!r}"]
            funcs = []
            for _ in range(r.u16()):
                fname = r.sref()
                lines, fn = read_function(r, "      ")
                funcs.append([f"    function {fname}"] + lines)
                obj["functions"].append(fn | {"name": fname, "state": state, "kind": _kind(fname, fn)})
                n_functions += 1
            for f in sorted(funcs):
                block += f
            states.append(block)
        for block in sorted(structs):
            out += block
        out += sorted(variables) + sorted(guards)
        for block in sorted(properties) + sorted(states):
            out += block
        if r.p - start != size - 4 and r.p - start != size:
            raise PexError(f"{name}: object {oname} read {r.p - start} bytes but its size field says {size}")
    if r.p != len(data):
        raise PexError(f"{name}: {len(data) - r.p} unread bytes at the end (a format this tool doesn't understand)")
    log(f"read {name}: pex {major}.{minor} game {game}, {len(r.strings)} strings, {n_objects} object(s), "
        f"{n_functions} function(s), {len(debug)} debug entries, {r.temps} temporary variable(s) renamed")
    return out, debug, info


def listing(data, name, ignore_debug, with_info=False):
    out, debug, info = read_pex_bytes(data, name)
    return (info if with_info else []) + out + ([] if ignore_debug else debug)


# ---------------------------------------------------------------- where the scripts come from
def _script_parts(rel):
    """A script's path as parts (ba2_extract.name_parts), without a leading 'Scripts' or 'Data/Scripts' folder."""
    parts = ba2_extract.name_parts(rel)
    if len(parts) > 2 and [ba2_extract.name_key(p) for p in parts[:2]] == ["DATA", "SCRIPTS"]:
        parts = parts[1:]
    if len(parts) > 1 and ba2_extract.name_key(parts[0]) == "SCRIPTS":
        parts = parts[1:]
    return parts


def _key(rel):
    """Match key: the script's parts with A-Z case ignored (ba2_extract.name_key)."""
    return ba2_extract.name_key("/".join(_script_parts(rel)))


def _shown(rel):
    """The same parts as the key, in their original spelling."""
    return "/".join(_script_parts(rel))


class Source:
    """A .pex file, a folder of them, or a .ba2 archive. scripts: key -> (label, loader returning bytes)."""

    def __init__(self, path):
        self.path, self.archive, self.single = path, None, False
        self.scripts = {}
        self.duplicates = {}  # key -> labels of every file matching that script name
        self.entry = {}  # archive only: key -> archive entry, for the up-front lz4 check
        if os.path.isfile(path) and path.lower().endswith(".ba2"):
            self.archive = ba2_extract.Archive(path)
            try:
                for e in self.archive.entries:
                    if e["name"].lower().endswith(".pex"):
                        self._add(_key(e["name"]), f"{path}:{e['name']}", lambda e=e: self.archive.read(e),
                                  _shown(e["name"]))
                        self.entry.setdefault(_key(e["name"]), e)
            except BaseException:
                self.archive.close()
                raise
            log(f"{path}: archive with {len(self.scripts)} script(s) out of {len(self.archive.entries)} files")
        elif os.path.isfile(path):
            self.single = True
            self._add(_key(os.path.basename(path)), path, lambda: _read_file(path), os.path.basename(path))
        elif os.path.isdir(path):
            for root, dirs, names in os.walk(path):
                dirs.sort()
                for n in sorted(names):
                    if n.lower().endswith(".pex"):
                        full = os.path.join(root, n)
                        rel = os.path.relpath(full, path)
                        self._add(_key(rel), full, lambda full=full: _read_file(full), _shown(rel))
            log(f"{path}: folder with {len(self.scripts)} script(s)")
        else:
            raise OSError(f"{path}: no such file or folder")

    def _add(self, key, label, loader, shown):
        """Two scripts that match the same name (Scripts/X.pex and X.pex, or names differing only in case)
        would hide one another, so that name is reported as a duplicate instead of compared."""
        if key in self.scripts:
            self.duplicates.setdefault(key, [self.scripts[key][0]]).append(label)
            return
        self.scripts[key] = (label, loader, shown)

    def close(self):
        if self.archive:
            self.archive.close()


def _read_file(path):
    with open(path, "rb") as f:
        return f.read()


def _json_text(v):
    """Bytes that aren't valid UTF-8 are kept as lone surrogates (surrogateescape), and JSON readers outside Python
    refuse those, so the JSON shows each such byte as the text \\xNN (any other lone surrogate as \\uNNNN)."""
    if isinstance(v, dict):
        return {_json_text(k): _json_text(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_json_text(x) for x in v]
    if isinstance(v, str):
        return "".join(c if not "\ud800" <= c <= "\udfff"
                       else f"\\x{ord(c) - 0xDC00:02x}" if "\udc80" <= c <= "\udcff" else f"\\u{ord(c):04x}"
                       for c in v)
    return v


def compare(a_path, b_path, ignore_debug, as_json):
    a = Source(a_path)
    try:
        b = Source(b_path)
    except BaseException:
        a.close()
        raise
    try:
        if a.single != b.single:
            raise ValueError("compare one file with one file, or a folder or .ba2 with a folder or .ba2 "
                             "(to check one script from an archive, extract it first with ba2_extract.py)")
        if a.single:
            fa, fb = {"script": list(a.scripts.values())[0]}, {"script": list(b.scripts.values())[0]}
        else:
            fa, fb = a.scripts, b.scripts
        if not fa and not fb:
            raise ValueError(f"no .pex files found in {a_path} or {b_path}")
        # A missing lz4 stops the run before anything is compared, but only if a script that will really be
        # read (on both sides, not a DUPLICATE) needs it.
        to_read = [k for k in set(fa) & set(fb) if k not in a.duplicates and k not in b.duplicates]
        for src in (a, b):
            if src.archive:
                src.archive.check_can_unpack([src.entry[k] for k in to_read if k in src.entry])
        results, status = [], 0
        for key in sorted(set(fa) | set(fb)):
            shown = (fa.get(key) or fb.get(key))[2]
            dups = a.duplicates.get(key, []) + b.duplicates.get(key, [])
            if dups:
                results.append({"script": shown, "status": "duplicate",
                                "error": "more than one file matches this name: " + ", ".join(dups)})
                log(f"duplicate {shown}: {dups}")
                status = 2
                continue
            if key not in fa or key not in fb:
                results.append({"script": shown, "status": "only-in-second" if key not in fa else "only-in-first"})
                status = max(status, 1)
                continue
            try:
                la = listing(fa[key][1](), fa[key][0], ignore_debug)
                lb = listing(fb[key][1](), fb[key][0], ignore_debug)
            except (PexError, ba2_extract.EntryError, OSError) as e:  # this one script is damaged or unreadable
                results.append({"script": shown, "status": "unreadable", "error": str(e)})
                log(f"unreadable {shown}: {e!r}")
                status = 2
                continue
            if la == lb:
                results.append({"script": shown, "status": "same"})
            else:
                status = max(status, 1)
                diff = list(difflib.unified_diff(la, lb, "first", "second", lineterm="", n=2))
                results.append({"script": shown, "status": "different", "diff": diff})
            log(f"compared {shown}: {results[-1]['status']}")
    finally:
        a.close()
        b.close()
    if as_json:
        counts = {}
        for r in results:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        write_out(json.dumps(_json_text({"tool": "sf-pex-tools pex_compare", "version": VERSION, "first": a_path,
                                         "second": b_path, "ignore_debug": ignore_debug, "exit_code": status,
                                         "counts": counts, "scripts": results}), indent=2), sys.stdout)
    else:
        labels = {"same": "same", "different": "DIFFERENT", "only-in-first": "ONLY IN first",
                  "only-in-second": "ONLY IN second", "unreadable": "UNREADABLE", "duplicate": "DUPLICATE"}
        for r in results:
            say(f"{labels[r['status']]}: {r['script']}" + (f"  ({r['error']})" if "error" in r else ""))
            for line in r.get("diff", []):
                say("   " + line)
    return status


# ---------------------------------------------------------------- what a script does
# Functions of the game's own scripts that move, disable or delete references (`summary --calls refs`).
REF_CALLS = (
    "Delete", "DeleteWhenAble", "Disable", "DisableAll", "DisableLinkChain", "DisableNoWait", "DisableWithGravJump",
    "DisableWithGravJumpNoWait", "DisableWithTakeOffOrLanding", "DisableWithTakeOffOrLandingNoWait", "InstantDock",
    "InstantUndock", "MoveAllTo", "MoveAllToPackageLocation", "MoveNear", "MoveTo", "MoveToFurniture",
    "MoveToIfUnloaded", "MoveToMyEditorLocation", "MoveToNearestNavmeshLocation", "MoveToNode",
    "MoveToPackageLocation", "MoveToWhenUnloaded", "SetAngle", "SetPosition", "SnapIntoInteraction",
    "SplineTranslateTo", "SplineTranslateToRef", "SplineTranslateToRefNode", "TranslateTo", "TranslateToRef",
    "TryToDelete", "TryToDisable", "TryToDisableNoWait", "TryToInstantDock", "TryToMoveNear", "TryToMoveTo",
)
OPERATORS = {"iadd": "+", "fadd": "+", "strcat": "+", "isub": "-", "fsub": "-", "imul": "*", "fmul": "*", "idiv": "/",
             "fdiv": "/", "imod": "%", "cmp_eq": "==", "cmp_lt": "<", "cmp_le": "<=", "cmp_gt": ">", "cmp_ge": ">="}
# Where the other instructions name the variable they set (the operators and the rest set their first argument).
RESULT_AT = {"callmethod": 2, "callstatic": 2, "callparent": 1, "propget": 2, "array_findelement": 1,
             "array_rfindelement": 1, "array_findstruct": 1, "array_rfindstruct": 1, "array_getallmatchingstructs": 1}
SETS_NOTHING = {"nop", "jmp", "jmpt", "jmpf", "return", "propset", "array_setelement", "struct_set", "array_add",
                "array_insert", "array_removelast", "array_remove", "array_clear", "lock_guards", "unlock_guards"}
MAX_TEXT = 500  # longest piece of rebuilt code shown


def _repeated(name):
    """The source's name of a local variable that a function declares again in another block, or None. The compiler
    calls the second `Int i` ::mangled_i_3, and counts these through the whole script."""
    m = re.fullmatch(r"::mangled_(.+)_\d+", name)
    return m and m[1]


def _plain(name):
    """A variable's name as the source has it: an Auto property X is stored in the variable ::X_var."""
    return _repeated(name) or (name[2:-4] if name.startswith("::") and name.endswith("_var") else name)


def _number(v):
    """A stored 32-bit float as the shortest number that is stored the same way (0.1, not 0.10000000149011612)."""
    if math.isfinite(v):
        for digits in range(6, 10):
            short = float(f"{v:.{digits}g}")
            try:
                if struct.pack("<f", short) == struct.pack("<f", v):
                    return short
            except OverflowError:  # rounded up past the largest 32-bit float
                pass
    return v


def _literal(typed):
    """A value as Papyrus source writes it."""
    kind, v = typed
    if kind == "str":
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return _plain(v) if kind == "ident" else str(_number(v) if kind == "float" else v)


def _json_value(typed):
    kind, v = typed
    if kind == "float":
        return _number(v) if math.isfinite(v) else str(v)
    return v


def _clip(text):
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 3] + "..."


def _calls(obj, fn, with_text, inherited=()):
    """Every call in one function: {"script", "function"} and, if asked, {"text"}, the call rebuilt as code.
    "script" is the declared type of what the call is made on, or the parent script for a Parent. call, or "?" for a
    parent script's property that isn't among the `inherited` variables."""
    types = {v["name"].lower(): v["type"] for v in [*inherited, *obj["variables"]]}
    types.update((n.lower(), ty) for n, ty in fn["params"] + fn["locals"])
    types["self"] = obj["name"]
    texts = {}  # temporary variable -> (code that set it, whether it needs brackets inside other code)
    waiting = {}  # (instruction number, temporary) -> (left side, "&&" or "||") of a condition that ends there

    def code(typed, inside=False):
        if _temporary(typed):
            text, compound = texts.get(typed[1], (f"<{types.get(typed[1].lower(), '?')}>", False))
            return f"({text})" if inside and compound else text
        return _literal(typed)

    calls = []
    for i, (op, args) in enumerate(fn["code"]):
        call = None
        if op == "callmethod":
            on = args[1][1] if args[1][0] == "ident" else ""
            call = {"script": types.get(on.lower(), "?"), "function": args[0][1]}
        elif op == "callparent":
            call = {"script": obj["extends"], "function": args[0][1]}
        elif op == "callstatic":
            call = {"script": args[0][1], "function": args[1][1]}
        if call:
            call = {k: str(v) for k, v in call.items()}
            calls.append(call)
        if not with_text:
            continue
        compound = False
        if call:
            on = (call["script"] if op == "callstatic" else "Parent" if op == "callparent" else code(args[1], True))
            given = args[RESULT_AT[op] + 1:]
            text = f"{on}.{call['function']}(" + ", ".join(code(a) for a in given) + ")"
            if op == "callmethod" and on.lower() == "self":
                text = text[len(on) + 1:]
            text = call["text"] = _clip(text)
        elif op in OPERATORS:
            text, compound = f"{code(args[1], True)} {OPERATORS[op]} {code(args[2], True)}", True
        elif op in ("assign", "cast"):
            text = code(args[1])
            compound = args[1][0] == "ident" and texts.get(args[1][1], ("", False))[1]
        elif op in ("not", "ineg", "fneg"):
            text = ("!" if op == "not" else "-") + code(args[1], True)
        elif op == "propget":
            text = code(args[0]) if args[1] == ("ident", "self") else f"{code(args[1], True)}.{code(args[0])}"
        elif op == "struct_get":
            text = f"{code(args[1], True)}.{code(args[2])}"
        elif op == "array_getelement":
            text = f"{code(args[1], True)}[{code(args[2])}]"
        elif op == "array_length":
            text = f"{code(args[1], True)}.Length"
        else:
            text = None  # shown as its type
        if op in ("jmpf", "jmpt") and args[0][0] == "ident" and args[1][0] == "int":
            # `a && b` compiles to: t = a; if t is false skip to the end; t = b.
            waiting[(i + args[1][1], args[0][1])] = (code(args[0], True), "&&" if op == "jmpf" else "||")
        if op in SETS_NOTHING:
            continue
        kind, name = args[RESULT_AT.get(op, 0)]
        if not _temporary((kind, name)):
            continue
        if text is None:
            texts.pop(name, None)
            continue
        if (i + 1, name) in waiting:
            left, word = waiting[(i + 1, name)]
            text, compound = f"{left} {word} " + (f"({text})" if compound else text), True
        texts[name] = (_clip(text), compound)
    return calls


def _heading(fn):
    """A function's first line, much as the source has it."""
    name, params = fn["name"], ", ".join(f"{ty} {n}" for n, ty in fn["params"])
    if fn["kind"] in ("get", "set"):
        return f"property {fn['kind']} {name}"
    if name.startswith("::remote_"):  # ::remote_Actor_OnDying(Actor akSender, ...) handles Actor.OnDying
        name = name[len("::remote_"):]
        sender = fn["params"][0][1] if fn["params"] else ""
        if sender and name.lower().startswith(sender.lower() + "_"):
            name = f"{name[:len(sender)]}.{name[len(sender) + 1:]}"
    returns = "" if fn["returns"].lower() == "none" else fn["returns"] + " "
    return (f"{fn['kind']} {returns}{name}({params})" + ("  global" if fn["global"] else "")
            + ("  native" if fn["native"] else "")
            + (f"  (state {fn['state']})" if fn["state"] else ""))


def _doubled_name(obj):
    """Two things of one kind in one place that have the same name, such as "functions called Note", or None. The
    compiler never makes them, and `summary --against` looks things up by name, so one would hide the other."""
    used = {p["autovar"] for p in obj["properties"]}  # a property X and a variable X are two things
    for word, names in (("properties", [(p["name"], p["name"]) for p in obj["properties"]]),
                        ("variables", [(v["name"] if v["name"] in used else _plain(v["name"]), v["name"])
                                       for v in obj["variables"]]),
                        ("struct members", [(m["name"], m["name"]) for m in obj["members"]]),
                        ("functions", [(f"{f['state']}/{f['name']}", f["name"]) for f in obj["functions"]
                                       if f["kind"] not in ("get", "set")])):  # those two belong to a property
        seen = set()
        for key, name in names:
            if key.lower() in seen:
                return f"{word} called {name}"
            seen.add(key.lower())
    return None


def _read_scripts(path, by_name=False):
    """(every script in one place, in name order, by its match key; whether the place is one .pex file). Each script is
    {"script", "status": "read", "objects"} or, with "error", "unreadable" or "duplicate". With `by_name`, a script
    with a _doubled_name is unreadable too."""
    src = Source(path)
    try:
        if not src.scripts:
            raise ValueError(f"no .pex files found in {path}")
        if src.archive:
            src.archive.check_can_unpack([src.entry[k] for k in src.entry if k not in src.duplicates])
        found = {}
        for key in sorted(src.scripts):
            label, loader, shown = src.scripts[key]
            if key in src.duplicates:
                found[key] = {"script": shown, "status": "duplicate",
                              "error": "more than one file matches this name: " + ", ".join(src.duplicates[key])}
                continue
            objects = []
            try:
                read_pex_bytes(loader(), label, objects)
                doubled = by_name and next(filter(None, map(_doubled_name, objects)), None)
                if doubled:
                    raise PexError(f"{label}: it has two {doubled}, which the compiler never makes, so a change could be "
                                   "hidden; use compare, which compares every instruction")
                found[key] = {"script": shown, "status": "read", "objects": objects}
            except (PexError, ba2_extract.EntryError, OSError) as e:
                found[key] = {"script": shown, "status": "unreadable", "error": str(e)}
                log(f"unreadable {shown}: {e!r}")
        return found, src.single
    finally:
        src.close()


def _lineage(name, known):
    """(the scripts read here from `name` up through its parents, the name of the first one not read here)"""
    scripts, seen = [], set()
    while name.lower() in known and name.lower() not in seen:
        seen.add(name.lower())
        scripts.append(known[name.lower()])
        name = scripts[-1]["extends"]
    return scripts, name


def _add_calls(objects, with_text, others=()):
    """Gives every function its "calls". Papyrus ignores case and each script spells names its own way, so each name
    gets one spelling. A call to something its script inherits is listed under the script that has it, as far as the
    scripts read here show that; "own" means one of them has it. `others` are scripts to look things up in, for any
    script `objects` doesn't have."""
    known, functions = {}, collections.defaultdict(set)
    spellings = collections.defaultdict(collections.Counter)
    for n, o in enumerate([*objects, *others]):
        name = o["name"].lower()
        first = known.setdefault(name, o) is o
        if first or n < len(objects):  # `objects` can hold two versions of a script, such as the options of a download
            functions[name].update(f["name"].lower() for f in o["functions"])
        if first:
            spellings[name][o["name"]] += 1
    for o in objects:
        parents = _lineage(o["extends"], known)[0]
        inherited = [v for parent in reversed(parents) for v in parent["variables"]]
        for fn in o["functions"]:
            fn["calls"] = _calls(o, fn, with_text, inherited)
            for call in fn["calls"]:
                scripts, outside = _lineage(call["script"], known)
                has_it = [s["name"] for s in scripts if call["function"].lower() in functions[s["name"].lower()]]
                call["own"] = bool(has_it)
                # With every parent read and none having it (a script extender's function), the type it is called on.
                call["script"] = has_it[0] if has_it else outside or call["script"]
                for name in (call["script"], call["function"]):
                    spellings[name.lower()][name] += 1
    best = {k: max(c, key=lambda n: (n != n.lower(), c[n], n)) for k, c in spellings.items()}
    for o in objects:
        for fn in o["functions"]:
            for call in fn["calls"]:
                call["script"], call["function"] = best[call["script"].lower()], best[call["function"].lower()]


def _counted(calls):
    """The calls with a "count" each, in the order they first come."""
    counts = collections.Counter((c["script"], c["function"], c["own"]) for c in calls)
    return [{"script": s, "function": f, "count": n, "own": own} for (s, f, own), n in counts.items()]


def _n(count, word):
    return f"{count:,} {word}" + ("" if count == 1 else "s")


def summary(path, calls_wanted, as_json):
    wanted = None
    if calls_wanted is not None:
        wanted = {n.strip().lower() for n in calls_wanted.split(",") if n.strip()}
        if not wanted:
            raise ValueError("--calls needs at least one function name, such as --calls SetStage,Debug.Trace")
        if "refs" in wanted:
            wanted = wanted - {"refs"} | {n.lower() for n in REF_CALLS}
    found = list(_read_scripts(path)[0].values())
    status = 0 if all(s["status"] == "read" for s in found) else 2
    objects = [o for s in found for o in s.get("objects", [])]
    _add_calls(objects, wanted is not None)
    for o in objects:
        o["functions"].sort(key=lambda f: (f["kind"] != "event", f["state"].lower(), f["name"].lower(), f["kind"]))
    counts = collections.Counter(s["status"] for s in found)
    result = {"tool": "sf-pex-tools pex_compare", "version": VERSION, "path": path, "exit_code": status,
              "counts": dict(counts), "problems": [s for s in found if s["status"] != "read"]}
    first = _n(len(found), "script") + (": " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items())) if status else "")
    if wanted is not None:
        return _show_matches(found, wanted, result, first, as_json)

    total = collections.defaultdict(lambda: [0, set()])  # outside function -> calls, scripts that call it
    own_calls = 0
    for s in found:
        for call in (c for o in s.get("objects", []) for fn in o["functions"] for c in fn["calls"]):
            if call["own"]:
                own_calls += 1
            else:
                entry = total[(call["script"], call["function"])]
                entry[0] += 1
                entry[1].add(s["script"])
    outside = [{"script": s, "function": f, "count": n, "in_scripts": len(who)}
               for (s, f), (n, who) in sorted(total.items(), key=lambda x: (-x[1][0], x[0]))]
    if as_json:
        result["calls"] = outside
        result["scripts"] = [{"script": s["script"], "objects": [_json_object(o) for o in s["objects"]]}
                             for s in found if s["status"] == "read"]
        write_out(json.dumps(_json_text(result), indent=2), sys.stdout)
        return status
    kinds = collections.Counter(fn["kind"] for o in objects for fn in o["functions"])
    say(f"{first}, {_n(kinds['event'], 'event')}, {_n(kinds['function'], 'function')}, "
        f"{_n(own_calls, 'call')} to their own functions, {_n(sum(c['count'] for c in outside), 'call')} to others")
    if outside:
        say("calls to functions these scripts don't have"
            + (" (? is a property of a parent script that wasn't read)" if any(c["script"] == "?" for c in outside)
               else "") + ":")
    for c in outside:
        say(f"  {c['count']:6d}  {c['script']}.{c['function']}"
            + (f"  (in {_n(c['in_scripts'], 'script')})" if len(found) > 1 else ""))
    for s in found:
        say("")
        if s["status"] != "read":
            say(f"{s['status'].upper()}: {s['script']}  ({s['error']})")
        for o in s.get("objects", []):
            say(f"{s['script']}: {o['name']}" + (f" extends {o['extends']}" if o["extends"] else ""))
            for kind in ("properties", "variables"):
                for line in _fields(o, kind):
                    say("  " + line)
            for fn in o["functions"]:
                say("  " + _heading(fn))
                for c in _counted(fn["calls"]):
                    say(f"    {c['script']}.{c['function']}" + (f"  x{c['count']}" if c["count"] > 1 else ""))
    return status


def _read_only_value(obj, prop):
    """An AutoReadOnly property's value, as the variable of an Auto one would hold it, or None. The compiler keeps it in
    the property's own Get function, which only returns it (after turning 2 into a Float, for a Float)."""
    if prop["flags"][1] != 1:  # it can also be set, or has no Get
        return None
    get = next(f for f in obj["functions"] if (f["kind"], f["name"]) == ("get", prop["name"]))
    if not {op for op, _ in get["code"]} <= {"cast", "ineg", "fneg", "return"}:
        return None
    code = _settled(get)
    if len(code) != 1 or code[0][0] != "return" or code[0][1][0][0] in ("ident", "None"):
        return None
    return {"value": code[0][1][0], "const": False, "flags": 0}


def _with_defaults(obj):
    """(properties, variables): an Auto property's default is stored in its variable, which isn't listed again."""
    variables = {v["name"]: v for v in obj["variables"]}
    properties = [(p, variables.get(p["autovar"]) or _read_only_value(obj, p)) for p in obj["properties"]]
    used = {p["autovar"] for p in obj["properties"]}
    return (sorted(properties, key=lambda x: x[0]["name"].lower()),
            sorted((v for v in obj["variables"] if v["name"] not in used), key=lambda v: v["name"].lower()))


def _fields(obj, kind):
    properties, variables = _with_defaults(obj)
    if kind == "properties":
        rows = [("property", p["name"], p, v) for p, v in properties]
    else:
        rows = [("variable", _plain(v["name"]), v, v) for v in variables]
    for row in rows:
        yield _field_line(row)


def _field_line(row):
    word, name, x, v = row
    return (f"{word} {x['type']} {name}" + (f" = {_literal(v['value'])}" if v and v["value"][0] != "None" else "")
            + ("  const" if v and v["const"] else ""))


def _json_object(obj):
    properties, variables = _with_defaults(obj)
    return {"name": obj["name"], "extends": obj["extends"],
            "properties": [{"name": p["name"], "type": p["type"], "auto": p["autovar"] is not None,
                            "default": _json_value(v["value"]) if v else None, "const": bool(v and v["const"])}
                           for p, v in properties],
            "variables": [{"name": v["name"], "type": v["type"], "default": _json_value(v["value"]),
                           "const": v["const"]} for v in variables],
            "functions": [_json_function(fn) | {"calls": _counted(fn["calls"])} for fn in obj["functions"]]}


def _json_function(fn):
    return {"name": fn["name"], "kind": fn["kind"], "state": fn["state"], "returns": fn["returns"],
            "params": [{"name": n, "type": ty} for n, ty in fn["params"]], "native": fn["native"],
            "global": fn["global"]}


def _show_matches(found, wanted, result, first, as_json):
    """`summary --calls`: every call to the wanted functions, under the script and function that make it. A wanted
    Type.Function also names the calls to that function on other types, because those types may inherit it."""
    matches = []  # (script, function, its matching calls)
    names, others = {n.rpartition(".")[2] for n in wanted}, collections.Counter()
    for s in found:
        for fn in (fn for o in s.get("objects", []) for fn in o["functions"]):
            hits = [c for c in fn["calls"] if c["function"].lower() in wanted
                    or f"{c['script']}.{c['function']}".lower() in wanted]
            others.update((c["script"], c["function"]) for c in fn["calls"]
                          if c["function"].lower() in names and c not in hits)
            if hits:
                matches.append((s["script"], fn, hits))
    if as_json:
        result["matches"] = [{"in_script": script, "in_function": _json_function(fn),
                              "calls": [{k: c[k] for k in ("script", "function", "own", "text")} for c in hits]}
                             for script, fn, hits in matches]
        result["other_types"] = [{"script": s, "function": f, "count": n} for (s, f), n in sorted(others.items())]
        write_out(json.dumps(_json_text(result), indent=2), sys.stdout)
        return result["exit_code"]
    say(f"{first}, {_n(sum(len(hits) for _, _, hits in matches), 'matching call')} in "
        f"{_n(len(matches), 'function')} of {_n(len({script for script, _, _ in matches}), 'script')}")
    if others:
        say("not shown, because they are on other types: "
            + ", ".join(f"{s}.{f}" + (f" x{n}" if n > 1 else "") for (s, f), n in sorted(others.items())))
    for s in result["problems"]:
        say(f"{s['status'].upper()}: {s['script']}  ({s['error']})")
    last = None
    for script, fn, hits in matches:
        if script != last:
            say("")
            say(script)
            last = script
        say("  " + _heading(fn))
        for c in hits:
            say(f"    {c['text']}  [{c['script']}.{c['function']}]")
    return result["exit_code"]


# ---------------------------------------------------------------- what changed from another version
RUNS_CODE = {"callmethod", "callstatic", "callparent", "try_lock_guards"}  # kept even when only a trace used the result
TYPE_AT = {"callstatic": 0, "is": 2}  # which argument is a script or a type
CUSTOM_EVENT_CALLS = {"sendcustomevent", "registerforcustomevent", "unregisterforcustomevent"}
JUMPS = {"jmp": 0, "jmpt": 1, "jmpf": 1}  # which argument says how far


def _is_trace(op, args):
    return op == "callstatic" and [str(v).lower() for _, v in args[:2]] == ["debug", "trace"]


def _temporary(typed):
    return typed[0] == "ident" and _is_temporary(typed[1])


def _result_at(op):
    """Which argument names the variable an instruction sets, or None."""
    return None if op in SETS_NOTHING else RESULT_AT.get(op, 0)


def _constant(op, args, type_name):
    """The plain value that a conversion or a minus sign makes of a plain value, or None."""
    kind, v = args[1]
    if op == "cast" and type_name == "bool" and kind in ("None", "int"):
        return "bool", bool(v)
    if op == "cast" and kind == "None":
        return args[1]
    if op == "cast" and kind == "int" and type_name == "float":
        return "float", struct.unpack("<f", struct.pack("<f", v))[0]
    if (op, kind) in (("ineg", "int"), ("fneg", "float")):
        return kind, -v
    return None


def _settled(fn):
    """A function's instructions without what doesn't matter for comparing. Left out with its Debug.Trace calls is what
    nothing uses once they are gone: the instructions that only built their text in the compiler's temporary variables,
    and a test with nothing left to skip. A function called inside a trace line stays, because it runs, and so does what
    sets a named variable, even if only a trace line read it.
    The game's scripts were compiled with the compiler's optimizer and most mods' weren't, so its two most common
    savings are made here for every script: a result goes straight to its variable, not through a temporary one (_joined
    does that for a && b), and a plain value is converted beforehand (1.0, not 1 turned into a Float). The README's
    known limits name the savings that still show."""
    code = [(op, list(args)) for op, args in fn["code"]]
    types = {n: ty.lower() for n, ty in fn["locals"]}
    targets = {}  # number of a jump -> number of the instruction it goes to
    for i, (op, args) in enumerate(code):
        if op in JUMPS and args[JUMPS[op]][0] == "int":
            targets[i] = min(max(i + args[JUMPS[op]][1], 0), len(code))

    came_from = {}  # number of an instruction -> the first jump to it, or -1 if a later one goes back to it (a loop)
    for i, target in targets.items():
        came_from[target] = min(came_from.get(target, i), i if i < target else -1)
    values = {}  # temporary variable -> (its plain value, the number of the instruction that set it)
    for i, (op, args) in enumerate(code):
        if i in came_from:  # a jump to here skipped what was set after it
            values = {name: v for name, v in values.items() if v[1] < came_from[i]}
        at = _result_at(op)
        for n, a in enumerate(args):
            if n != at and _temporary(a):
                args[n] = values.get(a[1], (a,))[0]
        if at is not None and _temporary(args[at]):
            value = _constant(op, args, types.get(args[at][1])) if op in ("cast", "ineg", "fneg") else None
            values.pop(args[at][1], None)
            if value:
                values[args[at][1]] = (value, i)

    kept = [not _is_trace(op, args) for op, args in code]

    def places():
        """For each instruction, and the end: its number among those kept."""
        found = [0]
        for k in kept:
            found.append(found[-1] + k)
        return found

    before = None
    while before != sum(kept):
        before, place = sum(kept), places()
        used = set()  # temporaries that a later instruction reads
        for i in reversed(range(len(code))):  # what nothing uses
            if not kept[i]:
                continue
            op, args = code[i]
            at = _result_at(op)
            sets = args[at][1] if at is not None and _temporary(args[at]) else None
            if (i in targets and place[targets[i]] == place[i] + 1
                    or sets and sets not in used and op not in RUNS_CODE):
                kept[i] = False
                continue
            used.discard(sets)
            used.update(a[1] for n, a in enumerate(args) if n != at and _temporary(a))
        place = places()
        landings = {place[t] for i, t in targets.items() if kept[i]}
        used, following, used_after = set(), None, set()
        for i in reversed(range(len(code))):  # a result that only the next instruction copies to a variable
            if not kept[i]:
                continue
            op, args = code[i]
            at = _result_at(op)
            sets = args[at][1] if at is not None and _temporary(args[at]) else None
            if sets and following is not None and place[following] not in landings:
                copy, copied = code[following]
                if copy == "assign" and copied[1] == args[at] and sets not in used_after:
                    args[at], kept[following], used = copied[0], False, set(used_after)
                    sets = args[at][1] if _temporary(args[at]) else None
            following, used_after = i, set(used)
            used.discard(sets)
            used.update(a[1] for n, a in enumerate(args) if n != at and _temporary(a))

    for i, (op, args) in enumerate(code):
        if kept[i] and op == "assign" and _temporary(args[1]):
            kept[i] = not _joined(code, kept, places(), targets, i)

    place, settled = places(), []
    for i, (op, args) in enumerate(code):
        if i in targets:
            args[JUMPS[op]] = ("int", place[targets[i]] - place[i])
        if kept[i]:
            settled.append((op, args))
    return settled


def _joined(code, kept, place, targets, end):
    """x = a && b compiles to: t = a; if t is false skip to the end; t = b; and at the end x = t. This makes it set x all
    along, as the optimizer does, and returns whether it did (then the assignment at `end` isn't needed)."""
    into, temp = code[end][1]
    jumps = {i: place[t] for i, t in targets.items() if kept[i]}
    start = end
    while True:  # back to the first a, past every jump into what was found so far
        into_it = [i for i, t in jumps.items() if i < start and (place[start] < t < place[end] or t == place[end])]
        if not into_it:
            break
        first = min(into_it)
        if code[first][0] == "jmp" or code[first][1][0] != temp:
            return False
        start = next((i for i in reversed(range(first)) if kept[i] and _result_at(code[i][0]) is not None
                      and code[i][1][_result_at(code[i][0])] == temp), None)
        if start is None:
            return False
    region = [i for i in range(start, end) if kept[i]]
    if start == end or any(into in code[i][1] for i in region[1:]):  # x = x && b reads x first, which is fine
        return False
    for i in region:
        code[i][1][:] = [into if a == temp else a for a in code[i][1]]
    return True


def _comparable(fn):
    """A function's instructions as text that is the same for the same code. Each value kept in a temporary variable
    gets its own number, because the compiler reuses and renumbers those, and so does each repeated local variable
    (_repeated) and each temporary that nothing set (the compiler's -release and -final options take out the call that
    did); every variable is shown with its type.
    All in lower case: the compiler stores one spelling per script for names and text alike, so adding a function
    Knock turns the text "knock" into "Knock"."""
    types = {n.lower(): ty.lower() for n, ty in fn["params"] + fn["locals"]}
    numbers, repeated, lines = {}, {}, []

    def text(typed):
        if typed[0] != "ident":
            return _listed(typed).lower()
        name = typed[1].lower()
        if _repeated(name) or _temporary(typed) and name not in numbers:
            numbers[name] = repeated.setdefault(name, f"::r{len(repeated)}")
        return f"{numbers.get(name, name)}:{types.get(name, '')}"

    for op, args in fn["code"]:
        at = _result_at(op)
        sets = at is not None and _temporary(args[at])
        shown = [text(a) if n != at or not sets else "" for n, a in enumerate(args)]
        if sets:
            numbers[args[at][1].lower()] = f"::t{len(lines)}"
            shown[at] = text(args[at])
        lines.append(f"{op} " + ", ".join(shown))
    return lines


def _parts(obj):
    """Everything a script has besides code, as {what it is: (value to compare, line to show, flags)}."""
    parts = {("script",): (obj["extends"].lower(), f"extends {obj['extends']}", obj["flags"]),
             ("state",): (obj["autostate"].lower(), f"auto state {obj['autostate'] or '(none)'}", None)}
    properties, variables = _with_defaults(obj)
    rows = [("property", p["name"], p, v) for p, v in properties]
    rows += [("variable", _plain(v["name"]), v, v) for v in variables]
    rows += [("struct member", m["name"], m, m) for m in sorted(obj["members"], key=lambda m: m["name"].lower())]
    for (word, name, x, v), line in zip(rows, map(_field_line, rows)):
        same = (x["type"].lower(), _listed(v["value"]).lower() if v else None, v and v["const"])
        flags = x["flags"]
        if word == "property" and v:  # Conditional is stored on an Auto property's variable
            flags = (flags[0] | v["flags"], flags[1])
        parts[(word, name.lower())] = (same, line, flags)
    for g in sorted(obj["guards"], key=str.lower):
        parts[("guard", g.lower())] = (None, f"guard {g}", None)
    for state in sorted(filter(None, obj["states"]), key=str.lower):  # the one without a name is always there
        parts[("state", state.lower())] = (None, f"state {state}", None)
    return parts


def _changed_parts(old, new):
    """[("-" or "+", line)] for every property, variable and so on that isn't the same in both scripts"""
    a, b, rows = _parts(old), _parts(new), []
    for key in [*a, *(k for k in b if k not in a)]:
        x, y = a.get(key), b.get(key)
        if x and y and (x[0], x[2]) == (y[0], y[2]):
            continue
        note = x and y and x[2] != y[2]
        for sign, part in (("-", x), ("+", y)):
            if part:
                rows.append((sign, part[1] + (f"  (flags {part[2]})" if note else "")))
    return rows


def _changed_calls(old, new):
    """[("-" or "+", call, count)]: the calls, with their arguments, that only one of two functions makes, or makes
    more often."""
    sides = []
    for fn in (old, new):
        calls = {}  # (the call as text, the script that has the function), in lower case -> [the call, count]
        for c in fn["calls"] if fn else ():
            calls.setdefault((c["text"].lower(), c["script"].lower()), [c, 0])[1] += 1
        sides.append(calls)
    rows = []
    for sign, mine, other in (("-", *sides), ("+", *reversed(sides))):
        for key, (call, count) in mine.items():
            more = count - other.get(key, (None, 0))[1]
            if more > 0:
                rows.append((sign, call, more))
    return rows


def _changed_functions(old, new):
    """(the functions added, removed or changed, how many differ only in their Debug.Trace calls)"""
    def by_name(obj):
        return {(f["state"].lower(), f["name"].lower(), f["kind"] if f["kind"] in ("get", "set") else ""): f
                for f in obj["functions"]}

    def signature(fn):
        return (fn["returns"].lower(), [(n.lower(), ty.lower()) for n, ty in fn["params"]], fn["native"], fn["global"])

    a, b, rows, only_traces = by_name(old), by_name(new), [], 0
    for key in sorted(a.keys() | b.keys()):
        x, y = a.get(key), b.get(key)
        if x and y and signature(x) == signature(y) and _comparable(x) == _comparable(y):
            only_traces += x["traces"] != y["traces"]
            continue
        rows.append({"change": "changed" if x and y else "added" if y else "removed", "old": x, "new": y,
                     "calls": _changed_calls(x, y)})
    return rows, only_traces


def _rename(obj, name):
    """Gives a script another name, also where its code names the script's own type, so that two single files of
    different script names can be compared: the type itself, arrays of it, its structs (lamp#part), its handlers of
    its own events (::remote_Lamp_OnLit) and its custom events ("lamp_Lit")."""
    def renamed(text, before="", after=r"$|[\[#]"):
        return re.sub(f"^({before}){re.escape(obj['name'])}(?={after})", lambda m: m[1] + name, text, flags=re.I)

    for x in obj["properties"] + obj["variables"] + obj["members"]:
        x["type"] = renamed(x["type"])
    for fn in obj["functions"]:
        fn["name"] = renamed(fn["name"], "::remote_", "_")
        fn["returns"] = renamed(fn["returns"])
        fn["params"], fn["locals"] = ([(n, renamed(ty)) for n, ty in fn[k]] for k in ("params", "locals"))
        for op, args in fn["code"]:
            custom = op == "callmethod" and str(args[0][1]).lower() in CUSTOM_EVENT_CALLS
            for n, (kind, v) in enumerate(args):
                if kind == "ident" and n == TYPE_AT.get(op):
                    args[n] = (kind, renamed(v))
                elif kind == "str" and custom:
                    args[n] = (kind, renamed(v, after="_"))
    obj["name"] = name


def _by_script_name(found):
    """The scripts of one place, keyed by the name each has inside, so any folder of them can be given. One that
    couldn't be read keeps its path as the key, unless another file holds the script of that name."""
    inside = {key: _key(s["objects"][0]["name"].replace(":", "/") + ".pex")
              for key, s in found.items() if s["status"] == "read" and s["objects"]}
    held, named = set(inside.values()), {}
    for key, s in found.items():
        if s["status"] == "unreadable" and key in held:
            key = id(s)  # matches nothing else
        named.setdefault(inside.get(key, key), []).append(s)
    return {key: same[0] if len(same) == 1 else
            {"script": same[0]["script"], "status": "duplicate",
             "error": "more than one file holds this script: " + ", ".join(s["script"] for s in same)}
            for key, same in named.items()}


def summary_against(path, original, as_json):
    """`summary --against`: what the scripts in `path` changed from the ones of the same name in `original`."""
    (new, new_single), (old, old_single) = _read_scripts(path, True), _read_scripts(original, True)
    old_name = None  # of a single script that is compared with one of another name
    if new_single and old_single:
        old = dict(zip(new, old.values()))
        x, y = ([o for s in side.values() for o in s.get("objects", [])] for side in (old, new))
        if (len(x), len(y)) == (1, 1) and x[0]["name"].lower() != y[0]["name"].lower():
            old_name = x[0]["name"]
            _rename(x[0], y[0]["name"])
    elif old_single:
        raise ValueError(f"{original} is one script, so give one script to compare with it, not {path}")
    else:
        new, old = _by_script_name(new), _by_script_name(old)
    everything = [[o for s in side.values() for o in s.get("objects", [])] for side in (new, old)]
    for side, others in ((new, everything[0] + everything[1]), (old, everything[1] + everything[0])):
        objects = [o for k in side if k in new and k in old for o in side[k].get("objects", [])]
        for o, fn in ((o, fn) for o in objects for fn in o["functions"]):
            fn["traces"] = [c["text"].lower() for c in _calls(o, fn, True)
                            if (c["script"].lower(), c["function"].lower()) == ("debug", "trace")]
            fn["code"] = _settled(fn)
        _add_calls(objects, True, others)
    results = []
    for key, s in new.items():
        was = old.get(key)
        r = {"script": s["script"], "status": "new"}
        results.append(r)
        bad = next((x for x in (s, was) if x and x["status"] != "read"), None)
        if bad:
            r.update({"status": bad["status"], "error": bad["error"]})
        elif was and (len(s["objects"]), len(was["objects"])) != (1, 1):
            r.update({"status": "unreadable", "error": "a file that doesn't hold exactly one script can't be compared"})
        elif was:
            r["parts"] = _changed_parts(was["objects"][0], s["objects"][0])
            if old_name is not None:
                r["parts"][:0] = [("-", f"script {old_name}"), ("+", f"script {s['objects'][0]['name']}")]
            r["functions"], r["only_traces"] = _changed_functions(was["objects"][0], s["objects"][0])
            r["status"] = "changed" if r["parts"] or r["functions"] else "only-traces" if r["only_traces"] else "same"
        log(f"compared {s['script']}: {r['status']}")
    only_old = [old[k] for k in old if k not in new]
    # One that wasn't read may be the original of a script that looks new, so it is named too, and so is a duplicate.
    results += [s for s in only_old if s["status"] != "read"]
    only_old = [s["script"] for s in only_old if s["status"] == "read"]
    counts = collections.Counter(r["status"] for r in results)
    status = 2 if counts["unreadable"] + counts["duplicate"] else 1 if counts["changed"] + counts["new"] else 0
    if as_json:
        for r in results:
            if "parts" in r:
                r["parts"] = [{"change": "added" if sign == "+" else "removed", "line": line} for sign, line in r["parts"]]
                r["functions"] = [
                    _json_function(f["new"] or f["old"])
                    | {"change": f["change"], "heading": _heading(f["new"] or f["old"]),
                       "old_heading": _heading(f["old"]) if f["old"] else None,
                       "calls": [{"change": "added" if sign == "+" else "removed", "script": c["script"],
                                  "function": c["function"], "text": c["text"], "count": n}
                                 for sign, c, n in f["calls"]]} for f in r["functions"]]
        write_out(json.dumps(_json_text({"tool": "sf-pex-tools pex_compare", "version": VERSION, "path": path,
                                         "against": original, "exit_code": status, "counts": dict(counts),
                                         "only_in_original": only_old, "scripts": results}), indent=2), sys.stdout)
        return status
    words = {"changed": "changed", "new": "new", "only-traces": "changed only in Debug.Trace calls", "same": "the same",
             "unreadable": "unreadable", "duplicate": "duplicate"}
    say(f"{_n(len(results), 'script')}: " + ", ".join(f"{counts[k]:,} {w}" for k, w in words.items() if counts[k])
        + (f" ({_n(len(only_old), 'script')} only in the original)" if only_old else ""))
    for r in results:
        if r["status"] == "same":
            continue
        say("")
        say(f"{words[r['status']].upper() if r['status'] != 'only-traces' else 'ONLY TRACES'}: {r['script']}"
            + (f"  ({r['error']})" if "error" in r else ""))
        for sign, line in r.get("parts", []):
            say(f"  {sign} {line}")
        for f in r.get("functions", []):
            heading = _heading(f["new"] or f["old"])
            say(f"  {f['change']} {heading}")
            if f["change"] == "changed" and _heading(f["old"]).lower() != heading.lower():
                say(f"    was {_heading(f['old'])}")
            for sign, c, n in f["calls"]:
                say(f"    {sign} {c['text']}  [{c['script']}.{c['function']}]" + (f"  x{n}" if n > 1 else ""))
            if f["change"] == "changed" and not f["calls"] and _comparable(f["old"]) != _comparable(f["new"]):
                cut = any(c["text"].endswith("...") for c in f["new"]["calls"])  # by _clip; a whole call ends with ")"
                say("    the same calls" + (f" in their first {MAX_TEXT - 3} characters" if cut else "")
                    + ": a value, a condition or the order changed")
        if r.get("only_traces"):
            say(f"  {_n(r['only_traces'], 'function')} changed only in Debug.Trace calls")
    return status


_Parser = ba2_extract._Parser


def main(argv=None):
    debug = argparse.ArgumentParser(add_help=False)
    debug.add_argument("--ignore-debug", action="store_true",
                       help="leave out line-number debug info (it changes when only comments or blank lines move)")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--verbose", action="store_true", help="log what was read and decided to stderr")
    common.add_argument("--log", metavar="FILE", help="append the same log to FILE")
    p = _Parser(prog="pex_compare.py", description="Compare compiled Papyrus scripts by meaning, not by bytes, "
                "and summarize what they do. Options go after the command name.",
                epilog="Exit codes: 0 all equivalent (dump, summary: everything was read; "
                       "summary --against: nothing but Debug.Trace calls changed), 1 differences found "
                       "(summary --against: a changed or new script), 2 unreadable file, DUPLICATE name, bad arguments "
                       "or output closed early.")
    p.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    sub = p.add_subparsers(dest="cmd", metavar="command", parser_class=_Parser)
    s = sub.add_parser("dump", parents=[debug, common], help="print one script's listing")
    s.add_argument("file")
    s = sub.add_parser("compare", parents=[debug, common], help="compare two scripts, folders or .ba2 archives")
    s.add_argument("a"); s.add_argument("b")
    s.add_argument("--json", action="store_true", help="print the result as JSON")
    s = sub.add_parser("summary", parents=[common],
                       help="list what a script, or every script in a folder or .ba2 archive, does")
    s.add_argument("path")
    s.add_argument("--calls", metavar="NAMES",
                   help="show only the calls to these functions, with what each is called on and its arguments "
                        "(names separated by commas, such as SetStage,Debug.Trace; a function's name alone finds it on "
                        "every type; refs stands for: "
                        + ", ".join(REF_CALLS) + ")")
    s.add_argument("--against", metavar="ORIGINAL",
                   help="show only what changed from the scripts of the same name in ORIGINAL (a script, a folder or a "
                        ".ba2 archive), leaving out Debug.Trace calls")
    s.add_argument("--json", action="store_true", help="print the result as JSON")
    args = p.parse_args(argv)
    if not args.cmd:
        p.print_help()
        return 2
    try:
        ba2_extract.open_log(args)
        log(f"pex_compare {VERSION}: {args.cmd}")
        if args.cmd == "dump":
            try:
                for line in listing(_read_file(args.file), args.file, args.ignore_debug, with_info=True):
                    say(line)
                return 0
            except PexError as e:
                for line in getattr(e, "partial", [])[-40:]:
                    say(line)
                say(f"UNREADABLE: {e}")
                log(f"failed: {e!r}")
                return 2
        if args.cmd == "summary":
            if args.against is not None:
                if args.calls is not None:
                    raise ValueError("--calls and --against can't be used together")
                return summary_against(args.path, args.against, args.json)
            return summary(args.path, args.calls, args.json)
        return compare(args.a, args.b, args.ignore_debug, args.json)
    except (OSError, ValueError, ba2_extract.BA2Error) as e:
        say(f"error: {e}", file=sys.stderr)
        log(f"failed: {e!r}")
        return 2
    finally:
        ba2_extract.close_log()


if __name__ == "__main__":
    sys.exit(ba2_extract.run(main))

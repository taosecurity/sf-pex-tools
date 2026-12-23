# Changelog

## 0.5.2 (not yet released)

### What's new

A fix release: `summary --against` now compares calls whole, however long they are. A `Debug.Trace` text that changed only after a call's first 497 characters showed as "the same".

### Example

Two made-up builds of one script, in which a `Debug.Trace` text of 600 characters differs only in its last one. 0.5.1 said `1 script: 1 the same`:

    > python pex_compare.py summary new.pex --against old.pex
    1 script: 1 changed only in Debug.Trace calls

    ONLY TRACES: new.pex
      1 function changed only in Debug.Trace calls

### Fixed

- `summary --against` compared only the first 497 characters of a longer call (0.3.0 to 0.5.1). A change after that in a `Debug.Trace` text showed as "the same"; it now shows as changed only in `Debug.Trace` calls, and the exit code is still 0. In any other call the script already showed as changed, but not what had changed; now the old and the new call are shown whole, on the screen and in the JSON. No "changed" result was wrong. If a trace text mattered to you, compare again.
- In the `--against` JSON, `text` now holds the whole call, and `calls_cut` is always false. No key was renamed or removed. `summary --calls` still shows the first 497 characters of a call longer than 500, then `...`.
- For a file of a format newer than the tool, the message now says to look for a newer version of sf-pex-tools: a BA2 version or type that `ba2_extract.py` or `pex_compare.py` doesn't read, or a `.pex` newer than 3.12 (0.1.0 to 0.5.1), and a `.mesh` or `.nif` version newer than `model_render.py` reads (0.4.0 to 0.5.1). A file of an older format doesn't get the sentence.

### Also

`summary --against` refuses a hand-made script whose code would build texts without end: exit code 2, with a message that names the script and the function and points to `compare`.

## 0.5.1 (2026-12-22)

### What's new

Three fixes: an archive newer than the tool is no longer only blamed on your files, a script that reads the `--against` JSON can tell when long calls were compared only in part, and a script in a namespace called `Scripts` is no longer mistaken for a second copy of another.

### Example

A made-up archive that says it is BA2 version 9, named with `--data`:

    > python model_render.py meshes\made\table.nif table.png --data "other\MadeUp - Main.ba2"
    error: other\MadeUp - Main.ba2: BA2 version 9 is not supported (1, 2, 3, 7 and 8 are). Look for a newer version of sf-pex-tools at https://github.com/taosecurity/sf-pex-tools/releases.

### Fixed

- `model_render.py`, for an archive whose BA2 version or type it doesn't read, now says to look for a newer version of sf-pex-tools (0.4.0 and 0.5.0 didn't). For an archive found in a folder, the advice about damaged files follows.
- `summary --against --json` didn't say that calls were compared only in their first 497 characters (0.3.0 to 0.5.0). Each entry in `functions` now has `calls_cut`, true or false. No other key changed.
- `summary --against` called `Foo` and `Scripts:Foo` a `DUPLICATE` (0.3.0 to 0.5.0). Their files must still differ by path once a leading `Scripts/` or `Data/Scripts/` is left out.

### Also

The README and AGENTS.md now list what a `.pex` doesn't store, such as a parameter's default value.

## 0.5.0 (2026-12-22)

### What's new

`summary --against` misses less, `summary` shows the value of a read-only property, and `model_render.py` draws a model that keeps its geometry inside the `.nif`.

### Example

The bundled made-up script with read-only properties (part of the output):

    > python pex_compare.py summary tests/fixtures/pex/read-only
    1 script, 0 events, 0 functions, 0 calls to their own functions, 0 calls to others

    SfPexToolsTest/Sign.pex: SfPexToolsTest:Sign extends ScriptObject
      property String Blank = ""
      property Int Height = 5  const
      property Int Hooks
      property Int Lines = -3
      property Bool Lit = True
    ...

### Added

- `model_render.py` draws a model that keeps its geometry inside the `.nif`, with the same size limits. 0.4.0 refuses such a model.

### Fixed

- `summary` showed no value for an AutoReadOnly property (0.3.0 and 0.4.0). It now does, also in `--json` and in `--against`.
- `summary --against`, each in 0.3.0 and 0.4.0:
  - Two single files that differed only in the script's name counted as the same.
  - An original held by two files that matched none of your scripts was only counted. It is now listed as `DUPLICATE`, with exit code 2.
  - A damaged script could show as a `DUPLICATE` of another file instead of `UNREADABLE`.
  - A script in which two properties, variables, struct members or functions have the same name could count as the same although it had changed. The compiler makes no such script. It is now refused as `UNREADABLE`.
  - A heading that differed only in upper or lower case got a `was` line.
  - "The same calls" was said of long calls when only their shown part was the same.
- `summary --calls refs` missed `InstantDock`, `InstantUndock`, `SnapIntoInteraction` and `TryToInstantDock` (0.3.0 and 0.4.0).
- A pipe that closed early, as `| head -5` does, could end a run with `error: [Errno 22] Invalid argument` or a Python `Exception ignored` message (0.1.0 to 0.4.0). The run now ends without a message, except `extract` when it had to stop. The exit code is 2, so a script that checks the exit code of a tool in a pipe sees 2.
- A damaged archive of the game's own made `model_render.py` advise moving it (0.4.0). The message now says to verify the game files if the archive belongs to the game or an official add-on, and to move it if it is a mod's.

### Also

Since 0.4.0, `model_render.py` doesn't let Windows load a `fribidi.dll` from the working folder. The 0.4.0 entry left this out. No released version had the problem.

## 0.4.0 (2026-12-22)

### What's new

A third script, `model_render.py`, draws a picture of a Starfield model: the shape of a `.nif` and its `.mesh` files as a shaded PNG, from loose files or `.ba2` archives.

### Example

The bundled made-up table, three-quarter view and then all four views in one sheet:

    > python model_render.py tests/fixtures/model/meshes/made/table.nif table.png
    note: 1 decal or glass part(s) left out
    wrote table.png (1024 x 1024, view three-quarter): 6 part(s), 72 triangles, size 1.20 x 0.70 x 0.86 m

    > python model_render.py tests/fixtures/model/meshes/made/table.nif sheet.png --view all --size 640
    note: 1 decal or glass part(s) left out
    wrote sheet.png (640 x 640, view all): 6 part(s), 72 triangles, size 1.20 x 0.70 x 0.86 m

### Changes

- `model_render.py <model> <picture.png>` takes a `.nif` file, or a stored name that it looks up in loose files and `.ba2` archives (`--data`, or the game's Data folder).
- `--view` picks three-quarter, front, side, top or all four; `--size` and `--background` set the picture.
- It is a shape picture in one gray, without textures. Decals, see-through glass, hidden objects and editor markers are not drawn. A model that keeps its geometry inside the `.nif` is refused.
- Drawing needs the optional packages `numpy==2.4.6` and `pillow==13.0.0`. The other two scripts still need nothing extra.
- `ba2_extract.py list` is faster on large archives: listing one of 320,000 files took about 5 seconds instead of 10.

## 0.3.0 (2026-12-22)

### What's new

`pex_compare.py` has a new command, `summary`: it lists what a mod's compiled scripts do, and with `--against` only what they changed from the game's version.

### Example

What a folder of scripts does (made-up scripts, part of the output):

    > python pex_compare.py summary tests/fixtures/pex/summary
    2 scripts, 4 events, 3 functions, 3 calls to their own functions, 12 calls to others
    calls to functions these scripts don't have:
           2  quest.SetStage  (in 1 script)
    ...
    SfPexToolsTest/PexDoor.pex: SfPexToolsTest:PexDoor extends SfPexToolsTest:PexDoorBase
      property quest DoorQuest
      variable Int[] Codes
    ...
      event OnTimer(Int aiTimerID)
        ObjectReference.SetOpen
        quest.SetStage  x2
    ...

What a changed copy changed from the original (part of the output):

    > python pex_compare.py summary tests/fixtures/pex/summary-changed --against tests/fixtures/pex/summary
    3 scripts: 1 changed, 1 new, 1 changed only in Debug.Trace calls

    CHANGED: SfPexToolsTest/PexDoor.pex
      - state Locked
      + property globalvariable KeepOpen
    ...
      changed event OnTimer(Int aiTimerID)
        - DoorQuest.SetStage(100)  [quest.SetStage]
        + KeepOpen.GetValue()  [globalvariable.GetValue]
        + DoorQuest.SetStage(200)  [quest.SetStage]
    ...

### Changes

- `summary` takes a `.pex` file, a folder or a `.ba2` archive and lists each script's parent, properties with their defaults, variables, events and functions, and what each one calls, after a total.
- `--calls NAMES` shows only the calls to those functions, with what each is called on and its arguments. A name such as `ObjectReference.MoveTo` also names the other types that function was called on. `--calls refs` shows the calls that move, disable or delete references.
- `--against ORIGINAL` shows only real changes, per function, and leaves out added, removed or changed `Debug.Trace` calls. Scripts are matched by the name inside them. It exits with code 0 when nothing but those changed, 1 for a changed or new script and 2 when a script can't be read or a name is a duplicate. The [README](README.md) lists its known limits.
- `--json` works with all of these.
- Fixed: a script that tests which type an array has (`akThings is Form[]`) was reported as `UNREADABLE` (`unknown value type 8`). Now `dump`, `compare` and `summary` read it.
- Fixed: `compare` could call two scripts the same when one uses a different Auto property whose name starts with `temp` (`tempRef` instead of `tempLast`), and `dump` didn't show such a property's name in the code.
- `compare` also matches the scripts of a folder that holds them in `Data\Scripts`.

## 0.2.0 (2026-12-17)

### What's new

This release fixes six problems found when the 0.1.0 tools were checked against awkward archives and file names, and it raises the Python minimum to 3.11.

### Example

`extract` now exits with code 2 when a file can't be written (made-up names):

    > python ba2_extract.py extract sample.ba2 out
    skipped (can't write it here: Permission denied): 'scripts/alpha.pex'
    11 file(s) extracted, 1 couldn't be written

    > echo %ERRORLEVEL%
    2

### Fixes

- `extract` exits with code 2 when any file or folder could not be written. Before, it exited 0 and the failure was easy to miss. Files skipped because they were already there still do not count as failures.
- A name or text in an archive that contains bytes that are not valid UTF-8 is now kept as it is, so two names that differ only in those bytes stay different names. Before, both turned into the same replacement characters and one could hide the other. `compare --json` shows each such byte as the text `\xNN`, so any JSON reader accepts the output.
- `extract` now treats names that differ only in the case of a letter outside A to Z, such as an accented capital and its small form, as one file, the way Windows does. It skips both instead of letting the second overwrite the first. `list`, `diff` and `pex_compare.py` still ignore only the case of A to Z, as the game does.
- More Windows device names are refused as file names: `CONIN$`, `CONOUT$`, `COM` and `LPT` with a superscript digit, and a device name with a space before the dot (`nul .txt`).
- The `where` command's README entry no longer lists `--data`, which `where` accepts but ignores. Its help text says so.
- A texture that is not 32 bits per pixel (for example an 8-bit, 16-bit or 64-bit format) gets the right row size (pitch) in the `.dds` header that `extract` writes. Before, it was always the width times 4.

### Changes

- The tools now need Python 3.11 or newer (0.1.0 accepted 3.9). The tests run on 3.11 and 3.13.
- Exit code 2 from `extract` now also means a failed write (see Fixes).

## 0.1.0 (2026-11-18)

### What's new

This is the first public release. sf-pex-tools tells Starfield (and Fallout 4) mod authors whether a rebuild of their mod changed its scripts, and lets them look inside `.ba2` archives. `pex_compare.py` compares compiled Papyrus scripts by meaning, so two builds of the same source count as the same even though their bytes differ. `ba2_extract.py` lists, extracts and compares the files inside `.ba2` archives. Both are based on two scripts that had been used privately since 2026-11-02 to check rebuilt mods.

### Example

The release zip holds two builds of the same made-up scripts (`a1`, `a2`) and a third (`b`) with one changed number:

    > python pex_compare.py compare tests/fixtures/pex/a1 tests/fixtures/pex/a2
    same: SfPexToolsTest/Alpha.pex
    same: SfPexToolsTest/Beta.pex

    > python pex_compare.py compare tests/fixtures/a1.ba2 tests/fixtures/b.ba2 --ignore-debug
    DIFFERENT: sfpextoolstest/alpha.pex
       --- first
       +++ second
       @@ -65,5 +65,5 @@
              returns sfpextoolstest:alpha#mission[]  doc ''  userflags 0x0  flags 0x0
              local ::t1 : sfpextoolstest:alpha#mission[]
       -         0 array_getallmatchingstructs ident:Missions, ident:::t1, str:'Reward', int:100, int:0, int:-1
       +         0 array_getallmatchingstructs ident:Missions, ident:::t1, str:'Reward', int:250, int:0, int:-1
                 1 return ident:::t1
            function Score
    same: sfpextoolstest/beta.pex

### pex_compare.py

- `dump` and `compare` compare Fallout 4 (PEX 3.9) and Starfield (PEX 3.12) scripts by meaning. The string-table order, compile times, the order of sections whose order means nothing, and the numbering of temporary variables are ignored.
- Temporaries are renamed in the order the code first uses them. Struct members are sorted, and their declared order is still compared through the debug information.
- Where and by whom a script was built (source folder, user, machine) isn't compared; `dump` shows it on a `# not compared` line.
- Two files on one side that match the same script name are reported as `DUPLICATE` (exit 2) instead of one hiding the other.
- `compare` reads scripts straight from `.ba2` archives and from folders, in any mix. `--json` prints a machine-readable result.

### ba2_extract.py

- `list`, `extract`, `diff` and `where` work on general and texture archives (versions 1, 2, 3, 7 and 8; zlib or LZ4). An archive can be given by bare name and is looked up in `--data` or in the Steam and Game Pass Data folders.
- `diff` lists a file whose stated size changed as changed without unpacking it (marked `stated sizes`). Names an archive stores twice (ignoring case) are marked by `list`, skipped by `extract` and stop `diff`.

### Safety and troubleshooting

- The tools read archives from strangers with care. They check sizes and offsets, stop unpacking at the stated size, apply a `--max-size` limit, and skip unsafe stored names (including paths through a link that points out of the output folder).
- `extract` doesn't overwrite files without `--force`, which swaps in a new file, so it never writes through a hard link. Control characters in names are shown as `\xNN`.
- `--verbose` and `--log <file>` write a troubleshooting log.

### Download

Download `sf-pex-tools-0.1.0.zip` and its `.sha256` file below, unzip it anywhere and follow the Install steps in the README. It needs Python 3.9 or newer and nothing else; LZ4 archives also need `python -m pip install lz4==4.4.5`.

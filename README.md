# sf-pex-tools

sf-pex-tools tells Starfield (and Fallout 4) mod authors whether a rebuild of their mod changed its scripts, what
a mod's scripts do and what they changed from the game's, lets them look inside `.ba2` archives, and draws a
picture of a model. It has three small command-line tools:

- **pex_compare.py** tells you whether two compiled Papyrus scripts (`.pex`) do the same thing, even when
  their bytes differ. Use it to check that a rebuild of your mod changed only what you meant to change. It also
  summarizes what scripts do, and what they changed from the originals.
- **ba2_extract.py** lists, extracts and compares the files inside `.ba2` archives. You can take out one
  file instead of unpacking a whole archive, and see what changed between two versions of a mod.
- **model_render.py** draws the shape of a Starfield model as a PNG, so you can see what a `.nif` is without
  opening the Creation Kit or a 3D program.

Download the latest zip from [Releases](https://github.com/taosecurity/sf-pex-tools/releases), unzip it, open a
Command Prompt in the folder (see [Install](#install)) and try it on the bundled test scripts:

```
python pex_compare.py compare tests/fixtures/pex/a1 tests/fixtures/pex/a2
```

For AI assistants: step-by-step instructions are in [AGENTS.md](AGENTS.md).

## Example

The release zip holds two builds of the same made-up scripts (`a1` and `a2`) and a third build (`b`) with one
changed number in Alpha and one added comment in Beta. This is a real run on them:

```
> python pex_compare.py compare tests/fixtures/pex/a1 tests/fixtures/pex/a2
same: SfPexToolsTest/Alpha.pex
same: SfPexToolsTest/Beta.pex
```

The bytes of `a1` and `a2` differ, but `pex_compare` reports them as the same, because the code is the same. Now
compare `a1` with `b`:

```
> python pex_compare.py compare tests/fixtures/pex/a1 tests/fixtures/pex/b
DIFFERENT: SfPexToolsTest/Alpha.pex
   --- first
   +++ second
   @@ -65,5 +65,5 @@
          returns sfpextoolstest:alpha#mission[]  doc ''  userflags 0x0  flags 0x0
          local ::t1 : sfpextoolstest:alpha#mission[]
   -         0 array_getallmatchingstructs ident:Missions, ident:::t1, str:'Reward', int:100, int:0, int:-1
   +         0 array_getallmatchingstructs ident:Missions, ident:::t1, str:'Reward', int:250, int:0, int:-1
             1 return ident:::t1
        function Score
DIFFERENT: SfPexToolsTest/Beta.pex
   --- first
   +++ second
   @@ -72,9 +72,9 @@
             0 strcat ident:::t1, str:'[SfPexToolsTest] full, ignored ', ident:asName
             1 callstatic ident:debug, ident:Trace, ident:::nonevar, ident:::t1, int:0
   -debug function SfPexToolsTest:Beta..Describe type 0 lines [36, 36, 36, 36, 36, 36, 36, 36]
   +debug function SfPexToolsTest:Beta..Describe type 0 lines [38, 38, 38, 38, 38, 38, 38, 38]
...
```

Alpha's diff shows the number `100` becoming `250`. Beta differs only in its line-number debug information,
because the added comment moved the lines down. Add `--ignore-debug`, and Beta shows as `same` while Alpha stays
`DIFFERENT` (exit code 1).

What the tools promise:

- They need Python 3.11 or newer and nothing else, with two exceptions: LZ4-compressed archives need the `lz4`
  package, and drawing a model needs `numpy` and `Pillow` (see [Install](#install)).
- They work on Windows and Linux.
- They only read your files. `extract` writes into the folder you name, `model_render.py` writes the picture you
  name, and `--log` adds to the file you name. Nothing else is written.

This tool was built with [Claude Code](https://claude.com/claude-code).

## Install

1. Install Python 3.11 or newer from [python.org](https://www.python.org/downloads/). On the first screen of the
   installer, tick **Add python.exe to PATH**. To check that it worked, open a new Command Prompt and type
   `python --version`. It should print a version number.
2. Download `sf-pex-tools-0.5.2.zip` from the [releases page](https://github.com/taosecurity/sf-pex-tools/releases).
   If you want to check the download, run `certutil -hashfile sf-pex-tools-0.5.2.zip SHA256` (on Linux,
   `sha256sum -c sf-pex-tools-0.5.2.zip.sha256`) and compare the result with the `.sha256` file next to it.
3. Unzip it anywhere. Keep the three scripts in the same folder, because `pex_compare.py` and `model_render.py`
   use `ba2_extract.py` to read archives.
4. Open the unzipped folder in File Explorer, click the address bar at the top, type `cmd` and press Enter. A
   Command Prompt window opens in that folder, ready for the commands in this README.
5. Run `python pex_compare.py --version`. It should print `pex_compare.py 0.5.2`.
6. Only if you'll read LZ4-compressed archives (the game's texture archives use LZ4; archives made by the
   Creation Kit's Archive2 for scripts use zlib): `python -m pip install lz4==4.4.5`. The tools tell you
   when an archive needs it.
7. Only if you'll draw models with `model_render.py`: `python -m pip install numpy==2.4.6 pillow==13.0.0`.

To check the install fully, run the tests: `python -I tests/test_sf_pex_tools.py`. They end with `OK`.

## Words used here

- **Papyrus:** Starfield's scripting language. Scripts are written as `.psc` source files and compiled into `.pex`
  files that the game runs.
- **Compiler:** the program that turns a `.psc` file into a `.pex` file. It comes with the Creation Kit.
- **BA2:** Bethesda's archive format. Mods pack their scripts, models and textures into `.ba2` files.
- **Creation Kit (CK):** Bethesda's official editor for making Starfield mods. Its Archive2 tool packs `.ba2`
  files.
- **Plugin:** a mod's data file (`.esm`, `.esp` or `.esl`). A plugin's archives are named after it, such as
  `MyMod - Main.ba2`.

## Why a byte comparison doesn't work

Build the same `.psc` twice with the Creation Kit's compiler and you get two different `.pex` files. The compiler
keeps every name in a string table and refers to names by their position in it. Starfield's
`PapyrusAssembler.exe` also writes the string table, the variables, properties, functions and locals in a different
order on every run, and the compile time is stored in the file. A byte-for-byte check or a checksum always says
"changed".

`pex_compare.py` reads both scripts, swaps every table number for the name it stands for, puts the sections whose
order means nothing in a fixed order, renames the compiler's temporary variables by first use, and compares what's
left. The order of instructions inside a function is always compared as written.

## Common tasks

### Did my rebuild change anything?

Compare the archive you tested with the new one:

```
python pex_compare.py compare "old\MyMod - Main.ba2" "new\MyMod - Main.ba2"
```

With the bundled test archives, and `--ignore-debug` to leave out line-number changes:

```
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
```

Either side can be a `.ba2`, a folder (it searches every folder below it) or, for one script, a `.pex` file.
Scripts are matched by their path below `Scripts/` or `Data/Scripts/`, so a `.ba2` can be compared with your
`Data\Scripts` folder, a mod's folder or your build's output folder.

If two files on one side match the same name (say `Scripts\MyMod\X.pex` and a loose `MyMod\X.pex`, or names that
differ only in case), that name is reported as `DUPLICATE` and not compared, and the run ends with exit code 2. The
other scripts are still compared.

Where and by whom a script was built isn't compared: the folder of its source file, and the user and machine names
the compiler can store (Starfield's compiler writes `<SUPPRESSED>`). `dump` shows them on a `# not compared` line.

### What does a mod's script do?

`summary` reads compiled scripts, so you don't need the source. It takes a `.ba2`, a folder or one `.pex` file and
prints a total, then each script's parent, properties with their defaults or read-only values, variables, events
and functions, with the functions each one calls:

```
> python pex_compare.py summary tests/fixtures/pex/summary
2 scripts, 4 events, 3 functions, 3 calls to their own functions, 12 calls to others
calls to functions these scripts don't have:
       2  quest.SetStage  (in 1 script)
       1  ObjectReference.Delete  (in 1 script)
...
SfPexToolsTest/PexDoor.pex: SfPexToolsTest:PexDoor extends SfPexToolsTest:PexDoorBase
  property quest DoorQuest
  variable Int[] Codes
  event Actor.OnLocationChange(actor akSender, location akOldLoc, location akNewLoc)
    ObjectReference.MoveTo
    SfPexToolsTest:PexDoorBase.Note
...
  event OnTimer(Int aiTimerID)
    ObjectReference.SetOpen
    quest.SetStage  x2
...
```

`--calls NAMES` shows only the calls to those functions, each with what it is called on and its arguments. Give
names separated by commas, such as `--calls SetStage,Debug.ExecuteConsole`. `--calls refs` stands for the game
functions that move, disable or delete references (`summary --help` lists them):

```
> python pex_compare.py summary tests/fixtures/pex/summary --calls refs
2 scripts, 3 matching calls in 2 functions of 2 scripts

SfPexToolsTest/PexDoor.pex
  event Actor.OnLocationChange(actor akSender, location akOldLoc, location akNewLoc)
    Marker.MoveTo(akSender, 0.0, 0.0, 0.0, True, False)  [ObjectReference.MoveTo]

SfPexToolsTest/PexDoorBase.pex
  function CleanUp()
    Marker.DisableNoWait(False)  [ObjectReference.DisableNoWait]
    Marker.Delete()  [ObjectReference.Delete]
```

A name such as `ObjectReference.MoveTo` finds only the calls that `summary` lists under that type. A `.pex` file
doesn't say that an `Actor` is an `ObjectReference` too, so a `MoveTo` on an `Actor` can be listed as
`actor.MoveTo`. Give only the function's name to find it on every type. If a type you gave left some out, a line
at the top names them:

```
> python pex_compare.py summary tests/fixtures/pex/summary --calls Form.GetFormID
2 scripts, 0 matching calls in 0 functions of 0 scripts
not shown, because they are on other types: ObjectReference.GetFormID
```

How to read it:

- The calls are rebuilt from the compiled script, so they can differ from the source. Arguments the source left
  out show with their default values, and a value built up in a named variable shows as that variable's name.
  A value that has no short form, such as a new array, shows as its type: `<Var[]>`.
- A `.pex` file doesn't say which functions are the game's. So the total only splits the calls into those to
  functions the scripts you gave have themselves, and those to all other functions.
- `summary` looks up what a script inherits in the scripts you give it, so give it the whole archive or folder.
  A property that comes from a parent script it didn't read has the type `?`.
- A `.pex` file doesn't mark events either. `summary` calls a function an event if it handles another script's
  event, or if its name starts with `On` and it returns nothing.
- The compiler keeps one spelling per script for names and text alike, so a text such as `"locked"` can show as
  `"Locked"`.

### What did my mod change in the game's scripts?

`summary <mod> --against <original>` compares your scripts with the originals of the same name and shows only real
changes: the properties, variables, struct members, guards, states and functions added (`+`), removed (`-`) or
changed, and the calls each function gained or lost (for two single files, also the script's name).
`tests/fixtures/pex/summary-changed` is a changed copy of `tests/fixtures/pex/summary`, with one more script:

```
> python pex_compare.py summary tests/fixtures/pex/summary-changed --against tests/fixtures/pex/summary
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
```

For a mod that replaces game scripts, the originals are in `Starfield - Misc.ba2`. `summary` and `compare` need
the archive's path, not only its name:

```
python pex_compare.py summary "MyMod - Main.ba2" --against "C:\Program Files (x86)\Steam\steamapps\common\Starfield\Data\Starfield - Misc.ba2"
```

- Added, removed or changed `Debug.Trace` calls don't count, nor do the instructions that build their text inside
  the call.
- Most differences that come only from compiling with or without the compiler's optimizer don't count either.
  The known limits below name the common ones that still show.
- Not compared: documentation text, property groups, line numbers, and upper or lower case, also in text.
- Scripts that are only in the original are counted, not listed (`--json` names them). One that can't be read is
  listed as `UNREADABLE`, because it may be the original of a script that shows as new. One that two files hold is
  listed as `DUPLICATE`, even if it matches none of yours.
- Scripts are matched by the name inside them, so any folder that holds them works, and so does one `.pex` file
  against a folder or archive, whatever the file is called. If two files on one side hold the same script, such as
  the options of a download, it is a `DUPLICATE` and not compared. A damaged file is `UNREADABLE`, not a
  `DUPLICATE`.
- A namespace called `Scripts` is part of that name, so `Foo` and `Scripts:Foo` are two scripts. Their files are
  still told apart by path first, with a leading `Scripts/` or `Data/Scripts/` left out. A folder that holds
  `Foo.pex` and `Scripts\Foo.pex`, as the compiler's output folder can, is therefore a `DUPLICATE`; an archive or
  mod folder that keeps both below its own `Scripts` folder isn't.
- A script in which two properties, variables, struct members or functions have the same name isn't compared: it is
  `UNREADABLE`, because one could hide the other. The compiler makes no such script, and `summary` without
  `--against` still lists it.
- Two single files are always compared with each other. If the original is one `.pex` file, give one `.pex` file
  to compare with it.
- `--calls` can't be used together with `--against`.
- The exit code is 0 if nothing changed or only `Debug.Trace` calls did, 1 if a script changed or is new, and 2
  if a script couldn't be read or a name is a `DUPLICATE`.

Known limits of `--against`:

- A call to a script's own trace function counts as a call. Only `Debug.Trace` itself is left out.
- A function called inside a trace line shows as an added or removed call, because it runs. A property read inside
  a trace line, or whose value nothing uses, doesn't show, even if the property has its own `Get` function.
- What only a trace line needs still shows as a change when it is outside the call: a local variable or a parameter
  that is set for it (`String msg = "count " + i`, then `Debug.Trace(msg)`), or a loop around it.
- A function can show as changed only because one of the scripts was compiled with the optimizer, where the source
  has `x = !(a == b)` or `x = a && x`, or plain values that the optimizer works out beforehand: `2 + 3`,
  `"a" + 5`, `2.7 as Int`, or a number given where a text is expected (`SetName(7)` becomes `SetName("7")`).
- An `If` with nothing in it, or only `Debug.Trace` lines, is left out, so a change to its condition isn't shown.
- Renaming a local variable shows as a change.
- If two single files hold scripts of different names, whatever names the script's own type shows as changed too, such
  as a property of that type or a call to one of its own functions. The two lines show the two names.
- The game's scripts were compiled with `-release -final`. If you compile one of them again without these options,
  the debug calls that they leave out, such as `Debug.TraceStack`, show as added.
- The optimizer differences above are the common ones, not all of them.
- It is made for scripts that came from the compiler. Someone who edits a `.pex` file by hand can hide a change
  from it. To check a script you don't trust, use `compare`, which compares every instruction.
- A hand-made script whose code builds more than 20 million characters of text in one function ends the run with
  exit code 2 and a message that names both. Use `compare` for it.

### Show one script's listing

`dump` prints the text that gets compared:

```
> python pex_compare.py dump tests/fixtures/pex/a1/SfPexToolsTest/Alpha.pex
# not compared: source path 'Alpha.psc', user '<SUPPRESSED>', machine '<SUPPRESSED>'
pex 3.12 game 4
source Alpha.psc
...
object SfPexToolsTest:Alpha extends 'ScriptObject'
  doc ''  const 0  userflags 0x0  autostate ''
  struct Mission
    member Done : Bool  flags 0x0 = bool:False  const 0  doc ''
    member Name : String  flags 0x0 = str:'Survey'  const 0  doc ''
    member Reward : Int  flags 0x0 = int:100  const 0  doc ''
...
```

### List what's in an archive

Add some text after the archive to list only the paths that contain it (not case-sensitive):

```
> python ba2_extract.py list tests/fixtures/a1.ba2 .pex
      1776  scripts/sfpextoolstest/alpha.pex
      1195  scripts/sfpextoolstest/beta.pex
```

The first column is each file's size in bytes. For your own mod, run `python ba2_extract.py list "MyMod - Main.ba2"`.

### Take out one file or a few

```
> python ba2_extract.py extract tests/fixtures/a1.ba2 out alpha
extracted scripts/sfpextoolstest/alpha.pex (1776 bytes)
1 file(s) extracted
```

Files keep their stored paths below `out`. Files that are already there are skipped unless you add `--force`,
which replaces them. A hard link already in the folder is replaced, never written through, and a symbolic link
or junction that points out of the folder is skipped.

### What changed between two versions of an archive?

```
> python ba2_extract.py diff tests/fixtures/a1.ba2 tests/fixtures/b.ba2
new in B: 0
removed (only in A): 0
changed: 2
  scripts/sfpextoolstest/alpha.pex  (1776 -> 1776 bytes)
  scripts/sfpextoolstest/beta.pex  (1195 -> 1195 bytes)
same: 0
```

It lists files that are new, removed and changed, comparing their unpacked content. A file whose size (as the
archive states it) changed is listed as changed without being unpacked, which keeps big archives fast; those lines
say `stated sizes`. A rebuilt script always shows as changed, as both scripts do here, so use `pex_compare.py` on
the archives to see whether its code changed.

### Machine-readable results

`pex_compare.py compare ... --json` prints the result as JSON: each script's status and diff, the counts, and the
exit code. `summary` takes `--json` too, alone or with `--calls` or `--against`;
[AGENTS.md](AGENTS.md) lists what each one holds.

### See what a model looks like

`model_render.py` draws the shape of a `.nif` model, with its geometry in `.mesh` files or inside the `.nif`. The
zip holds a made-up model,
a table with a mug and a label:

```
> python model_render.py tests/fixtures/model/meshes/made/table.nif table.png
note: 1 decal or glass part(s) left out
wrote table.png (1024 x 1024, view three-quarter): 6 part(s), 72 triangles, size 1.20 x 0.70 x 0.86 m
```

`--view front`, `side` or `top` picks another view, and `--view all` puts the four in one sheet:

```
> python model_render.py tests/fixtures/model/meshes/made/table.nif sheet.png --view all --size 640
note: 1 decal or glass part(s) left out
wrote sheet.png (640 x 640, view all): 6 part(s), 72 triangles, size 1.20 x 0.70 x 0.86 m
```

![The made-up table in four views: three-quarter, front, side and top](docs/table-views.png)

For a model of the game or of a mod, give its stored name, and say where to look with `--data` (a folder or one
`.ba2` archive; repeat it to search several, the first given wins):

```
python model_render.py meshes\mymod\table.nif table.png --data "MyMod - Main.ba2"
```

- Without `--data`, the game's `Data` folder is searched. A mod's model can use the game's mesh files too, so
  give both: the mod's folder or archive first, then the game's `Data` folder.
- A `.nif` file on disk inside a `meshes` folder also finds the files in the folder above `meshes`.
- Loose files beat archives. Among the archives of one folder, the game's own `Starfield - ` archives come after
  all others, so a mod's or an update's copy of a file wins. Between two others, the name that sorts last wins: the
  game's load order isn't read.
- A search through all the archives in the game's `Data` folder took 8 to 20 seconds for one model on the author's
  PC, which has 286 of them, mods' archives among them.
- "front" is the side that faces +Y, the way actors face. Some furniture faces the other way.
- It is a shape picture, not a game screenshot: one gray, no textures. Decals and see-through glass are left out
  and counted, told by the material's name: a path with `decal`; or a file name with `glass`, or with `clear` or
  `transparent` in a glass folder, and no `opaque` in the path. Names that only happen to hold the word don't count:
  `fiberglass`, `hourglass`, `ScienceGlass` (lab glassware), magnifying glass, `eyeglass`, `sunglass`, `spyglass`.
  Hidden objects and editor markers are not drawn. Skinned parts (clothing, bodies) are drawn as stored, without a
  skeleton, so a head or a body can lie on its side, with its hair out of place.
- It reads Starfield models only.
- A mesh with millions of triangles that are each as big as the picture can take minutes to draw. Press Ctrl+C to
  stop. No real model seen looks like that.
- An existing picture is kept unless you add `--force`. `--size` (64 to 4096, default 1024) and `--background` (a
  color name or `"#rrggbb"`) change the picture. Keep the quotes: without them, PowerShell and Bash read `#` as
  the start of a comment.
- Pictures of the game's models show Bethesda's work, so check its rules before you share one.

## Where your files are

`ba2_extract.py` takes an archive as a full path, or as a bare file name, which is looked up in the game's `Data`
folder. `where` shows the Data folders it found:

```
> python ba2_extract.py where
C:\Program Files (x86)\Steam\steamapps\common\Starfield\Data
C:\XboxGames\Starfield\Content\Data
```

Then, for example, `python ba2_extract.py list "Starfield - Interface.ba2" .swf` lists the game's own interface
files. Without `--data`, the tools look in:

- **Steam:** `steamapps\common\Starfield\Data` in every Steam library (read from Steam's `libraryfolders.vdf`;
  the default is `C:\Program Files (x86)\Steam`). On Linux they look in `~/.steam/steam`,
  `~/.local/share/Steam` and the Flatpak Steam folder.
- **Game Pass / Xbox app:** `<drive>:\XboxGames\Starfield\Content\Data` on every drive.

Use `--data <folder>` to look somewhere else. Where mod managers keep a mod's own archives:

- **Mod Organizer 2:** each mod has its own folder, `<MO2 instance>\mods\<mod name>\`. The default instance is
  `%LOCALAPPDATA%\ModOrganizer\Starfield`; a portable install keeps `mods\` next to `ModOrganizer.exe`. The game's
  own archives stay in the game's Data folder.
- **Vortex:** the staging folder, by default `%APPDATA%\Vortex\starfield\mods\<mod name>\`, or the deployed copy
  in the game's Data folder.

For example, `python ba2_extract.py list "MyMod - Main.ba2" --data "%APPDATA%\Vortex\starfield\mods\MyMod-1.0"`.

The tools never write into any of these folders unless you name one as the `extract` output folder, or name a file
in one for `model_render.py`'s picture or for `--log`. Don't do that: write into a folder of your own, so that
nothing you take out or make ends up loaded by the game or your mod manager.

## Options

For `pex_compare.py` and `ba2_extract.py`, options go after the command name. `model_render.py` has no
commands.

| Option | Commands | What it does |
|---|---|---|
| `--ignore-debug` | `compare`, `dump` | Leave out line-number debug info, which changes when only comments or blank lines move |
| `--json` | `compare`, `summary` | Print the result as JSON |
| `--calls <names>` | `summary` | Show only the calls to these functions, with their arguments (`refs`: those that move, disable or delete references) |
| `--against <original>` | `summary` | Show only what changed from the original scripts |
| `--data <folder>` | `list`, `extract`, `diff`, `model_render.py` | Where to look up an archive given by bare name. `model_render.py`: a folder or `.ba2` archive to search for the model and its mesh files; can be repeated |
| `--view <view>` | `model_render.py` | `three-quarter` (default), `front`, `side`, `top` or `all` |
| `--size <pixels>` | `model_render.py` | Side of the square picture, 64 to 4096 (default 1024) |
| `--background <color>` | `model_render.py` | A color name or `"#rrggbb"`, in quotes (default `"#e8e8e8"`) |
| `--force` | `extract`, `model_render.py` | Replace files that are already there |
| `--max-size <MB>` | `extract`, `diff` | Largest single file to unpack (default 1024 MB) |
| `--verbose` | all | Write a troubleshooting log to stderr |
| `--log <file>` | all | Append the same log to a file |
| `--version` | (before the command) | Print the version |

## Exit codes

| Code | pex_compare.py | ba2_extract.py |
|---|---|---|
| 0 | every script is equivalent (`dump`, `summary`: everything was read; `summary --against`: nothing but `Debug.Trace` calls changed) | it worked (`diff`: the archives hold the same files) |
| 1 | at least one script differs, or is only on one side (`summary --against`: a script changed or is new) | `diff` found new, removed or changed files |
| 2 | a script or archive couldn't be read, a `DUPLICATE` name, or bad arguments | an archive couldn't be read (`extract`: some entries couldn't be unpacked or couldn't be written and were skipped, the rest were extracted; `diff`: also a name stored twice), or bad arguments |

`model_render.py` exits with 0 when it wrote the picture, and 2 for bad arguments, a missing package or a model
that can't be read.

All three scripts also exit with 2 when their output is closed before all of it was printed, as `| head -5` does.
They end without a message, except `extract` when it had to stop, because files may be missing (after `2>&1 | head -5`
that message is cut off too).

## Logging

When something goes wrong, run the same command again with `--verbose` (the log goes to the screen, on stderr) or
`--log sf-pex-tools.log` (the log is added to the end of that file). The log records what was read: each archive's
version, type, file count and compression, and each script's PEX version, string count, objects and functions. It
also records what was decided for each file, and the full error if a run stopped. For a model it records where
each mesh file was found and each part's material. Errors name the file and say what
to do. Attach the log when you report a problem.

## What it reads

- **Scripts:** Fallout 4 (PEX 3.9) and Starfield (PEX 3.12) compiled scripts, including Starfield's guards
  (`LockGuard`, `TryLockGuard`) and `GetAllMatchingStructs`. Skyrim scripts are stored big-endian and aren't supported.
- **Archives:** general (GNRL) and texture (DX10) BA2 archives, versions 1, 2 and 3 (Starfield uses 2 and 3) and
  Fallout 4's 7 and 8; zlib or LZ4. Textures come out as `.dds` files with a DX10 header rebuilt from the
  archive's record. BSA archives from older games aren't supported.

Archives and scripts from other people are read with care:

- Sizes and offsets are checked against the file, unpacking stops at the size the archive states, and a file over
  `--max-size` is refused.
- Stored names that would leave the output folder (`..`, drive letters, `:` streams, Windows device names, links
  inside the output folder that point elsewhere) are skipped, and control characters in names are shown as `\xNN`.
- The game looks names up without regard to the case of A to Z, so names an archive stores twice (ignoring that
  case, and empty or `.` parts such as `a//b` or `./a`) are marked by `list`, skipped by `extract` and stop `diff`.
  `extract` also skips names that Windows would write to one file, such as an accented capital and its small
  form, so one never overwrites the other.

## Limits

- It compares compiled code, not source. To read a script's source again, use a decompiler such as
  [Champollion](https://github.com/Orvid/Champollion).
- A `.pex` file doesn't store a parameter's default value, a custom event's name, or `Private`, `Protected`,
  `DebugOnly` or `BetaOnly` on a function, so `compare` says `same` for a script when only these changed in its
  source. A script that calls the function, even its own, can still show the change: a call that leaves the argument
  out stores the new default value, and the compiler leaves out calls to a `DebugOnly` function with `-release` and
  to a `BetaOnly` one with `-final`.
- `compare` takes one script and another script, or two collections of scripts. To compare a single script from
  an archive, extract it first. (`summary --against` can take one `.pex` against an archive.)
- It doesn't pack archives. Use the Creation Kit's Archive2, or [BSArch](https://github.com/sableeyed/BSArch).
- The game's own scripts and archives belong to Bethesda. Look inside them on your own PC, but don't share what
  you extract.
- It makes no network connections and uploads nothing ([PRIVACY.md](PRIVACY.md)).

## Tests

`python -I tests/test_sf_pex_tools.py -v` runs the tests. They use only test scripts written for this project
(`tests/fixtures/src`), compiled with the Creation Kit's compiler and packed with Archive2
(`tests/fixtures/make_fixtures.py`), made-up models (`tests/nif_writer.py`, `tests/fixtures/make_model.py`), plus
archives the tests build themselves. Nothing from the game is included.

## Found a mistake?

Open an issue: https://github.com/taosecurity/sf-pex-tools/issues. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Credits and license

sf-pex-tools was made by Richard Bejtlich. It uses Python's standard library, plus the optional
[lz4](https://pypi.org/project/lz4/) package for LZ4-compressed archives and, for drawing,
[numpy](https://numpy.org/) and [Pillow](https://pypi.org/project/pillow/), which you install yourself. The PEX,
BA2, NIF and mesh formats are Bethesda's and Gamebryo's; the tools ship no game files.

sf-pex-tools is released under the MIT license (see [LICENSE](LICENSE)).

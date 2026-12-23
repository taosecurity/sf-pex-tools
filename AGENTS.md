# AGENTS.md: sf-pex-tools for AI assistants

Plain steps for an AI assistant helping someone use sf-pex-tools. Every command here was run once on
sf-pex-tools 0.5.2 before release. The [README](README.md) has the full description.

## 1. What it is for

sf-pex-tools has three command-line scripts for Starfield and Fallout 4 mod authors:

- `pex_compare.py` compares compiled Papyrus scripts (`.pex`) by meaning. Two builds of the same source never
  match byte for byte (the compiler reorders its output on every run), so a checksum or byte compare is useless.
  It reads scripts from `.pex` files, folders or `.ba2` archives, and can summarize what they do and what they
  changed from the originals.
- `ba2_extract.py` lists, extracts and compares the files inside `.ba2` archives.
- `model_render.py` draws the shape of a Starfield model (a `.nif`, with its geometry in `.mesh` files or inside
  it) as a shaded PNG.

Use them to check whether a rebuilt mod's scripts changed, to see what a mod's scripts do, to pull one file out of an archive, or to see what
changed between two versions of a mod's archive, or to see the shape of a model. Don't use them to decompile scripts (use a decompiler such as
Champollion) or to pack archives (use the Creation Kit's Archive2).

## 2. Prerequisites

- Python 3.11 or newer (tested on 3.11 and 3.13). Standard library only, except as listed here.
- Optional: `lz4==4.4.5`, only for LZ4-compressed archives (the game's texture archives). The tools say when an
  archive needs it.
- Optional: `numpy==2.4.6` and `pillow==13.0.0`, only for `model_render.py`. Without them it stops with one line
  that says what to install, exit code 2.
- `python -I` doesn't see packages installed for the current user only (pip then says "Defaulting to user
  installation"). In that case run the command without `-I`.
- Windows or Linux.

## 3. Install

Download `sf-pex-tools-0.5.2.zip` from https://github.com/taosecurity/sf-pex-tools/releases and check it against
the `.sha256` file:

    certutil -hashfile sf-pex-tools-0.5.2.zip SHA256

On Linux: `sha256sum -c sf-pex-tools-0.5.2.zip.sha256`. Unpack it anywhere, and keep the three scripts in the
same folder. For LZ4 archives only:

    python -m pip install lz4==4.4.5

For drawing models only:

    python -m pip install numpy==2.4.6 pillow==13.0.0

## 4. Prove the install works

From the unpacked folder:

    python -I pex_compare.py compare tests/fixtures/pex/a1 tests/fixtures/pex/a2

It prints `same: SfPexToolsTest/Alpha.pex` and `same: SfPexToolsTest/Beta.pex` and exits with code 0. The full
test suite is `python -I tests/test_sf_pex_tools.py`. It ends with `OK`, with some tests skipped: one of the
two lz4 tests always skips (which one depends on whether lz4 is installed), the file-permission test skips
on Windows, and the picture tests skip without numpy and Pillow.

## 5. Common tasks

- Compare the scripts in two builds of a mod (archives, folders, or one of each):

      python -I pex_compare.py compare "old/MyMod - Main.ba2" "new/MyMod - Main.ba2"

- The same, ignoring line-number changes from moved comments or blank lines (with the bundled test archives,
  Beta becomes `same` and Alpha stays `DIFFERENT`; exit code 1):

      python -I pex_compare.py compare tests/fixtures/a1.ba2 tests/fixtures/b.ba2 --ignore-debug

- The same, as JSON for a script to read:

      python -I pex_compare.py compare tests/fixtures/a1.ba2 tests/fixtures/b.ba2 --json

  The JSON has `tool`, `version`, `first`, `second`, `ignore_debug`, `exit_code` (the same as the process
  exit code), `counts` (status to number), and `scripts`: a list of `{"script", "status"}` where status is
  `same`, `different` (with `diff`, a list of unified-diff lines), `only-in-first`, `only-in-second`,
  `unreadable` or `duplicate` (both with `error`).

- Show one script's listing (what gets compared):

      python -I pex_compare.py dump tests/fixtures/pex/a1/SfPexToolsTest/Alpha.pex

- Find out what a mod's scripts do (a `.ba2`, a folder or one `.pex`): each script's parent, properties with
  defaults or read-only values, variables, events and functions, and what each one calls, after a total:

      python -I pex_compare.py summary tests/fixtures/pex/summary

  Show only some calls, with what each is called on and its arguments (`refs` stands for the game functions that
  move, disable or delete references):

      python -I pex_compare.py summary tests/fixtures/pex/summary --calls refs
      python -I pex_compare.py summary tests/fixtures/pex/summary --calls SetStage,Debug.ExecuteConsole

  Prefer the function's name alone. `ObjectReference.MoveTo` misses calls listed under another type
  (`actor.MoveTo`), because a `.pex` doesn't say what the game's types inherit. A line starting `not shown, because
  they are on other types:` names what was left out.

- Show only what a mod's scripts changed from the originals of the same name, leaving out `Debug.Trace` calls
  (exit code 1 here):

      python -I pex_compare.py summary tests/fixtures/pex/summary-changed --against tests/fixtures/pex/summary

  For the game's own scripts, give the full path to `Starfield - Misc.ba2` after `--against`.
  Scripts are matched by the name inside them, so any folder that holds them works (one limit: `Foo.pex` beside
  `Scripts/Foo.pex` in one folder is a `duplicate`, even if the second is `Scripts:Foo` inside). If the original is one `.pex`,
  the first path must be one `.pex` too.

- Either `summary` as JSON:

      python -I pex_compare.py summary tests/fixtures/pex/summary --json
      python -I pex_compare.py summary tests/fixtures/pex/summary --calls refs --json
      python -I pex_compare.py summary tests/fixtures/pex/summary-changed --against tests/fixtures/pex/summary --json

  All have `tool`, `version`, `path`, `exit_code` and `counts`.
  - `summary`: `problems` (the scripts that couldn't be read or are duplicates, each with `script`, `status`,
    `error`), `calls` (calls to functions the scripts don't have: `script`, `function`, `count`, `in_scripts`) and
    `scripts`: `{"script", "objects"}`, each object with `name`, `extends`, `properties` (`name`, `type`, `auto`,
    `default`, `const`; for a read-only property `default` is its value and `auto` is false), `variables` (`name`,
    `type`, `default`, `const`) and `functions` (`name`, `kind`, `state`,
    `returns`, `params`, `native`, `global`, `calls` with `script`, `function`, `count`, `own`).
  - With `--calls`: `problems` and `matches`, each with `in_script`, `in_function` and `calls` (`script`,
    `function`, `own`, `text`; a `text` longer than 500 characters is cut to its first 497 and `...`, on the screen
    too), and `other_types` (calls to a function of that name on a type that wasn't asked for: `script`, `function`,
    `count`).
  - With `--against`: `against`, `only_in_original` (the originals that match none of the scripts; one that
    couldn't be read or that two files hold is in `scripts` instead, as `unreadable` or `duplicate`) and
    `scripts`: `{"script", "status"}` where status is
    `changed`, `new`, `only-traces`, `same`, `unreadable` or `duplicate` (the last two with `error`). A script
    that was compared also has `parts` (`change`, `line`), `functions` (the function's fields, then `change`,
    `heading`, `old_heading`, `calls_cut` and `calls` with `change`, `script`, `function`, `text`, `count`) and
    `only_traces` (how many functions differ only in trace calls). Calls are compared and given whole, however
    long; `calls_cut` is always false since 0.5.2 (in 0.5.1 it was true when a call was compared only in part). For
    two single files whose scripts have different names, the first two `parts` lines hold both names, and whatever
    names the script's own type shows as changed too.
  - A handler for another script's event has the name `::remote_<type>_<event>` in JSON.

  Reading the results: calls are rebuilt from the compiled script, so they can differ from the source. A value with no
  short form, such as a new array, shows as its type (`<Var[]>`). `own`
  means one of the scripts read has that function; a `.pex` doesn't say which functions are the game's. A `?`
  type is a property of a parent script that wasn't read, so give the whole archive or folder. Events are told
  by name (a remote event, or a name starting with `On` with nothing returned). Upper and lower case in a text
  can differ from the source.

  Known limits of `--against`: a script's own trace function counts as a call (only `Debug.Trace` is left out); a
  function called inside a trace line shows as an added or removed call, but a property read there, or whose
  value nothing uses, doesn't, even if it has its own `Get` function; a local variable or a parameter that is set
  only for a trace line (`String msg = "count " + i`, then `Debug.Trace(msg)`), or a loop around one, shows as a
  change; when only one side was optimized,
  `x = !(a == b)`, `x = a && x` and plain values worked out beforehand (`2 + 3`, `"a" + 5`, `2.7 as Int`,
  `SetName(7)` stored as `SetName("7")`) can show as changed; an `If` with nothing in it is left out, so a
  change to its condition isn't shown, and an `If` that holds only `Debug.Trace` lines counts as empty; renaming a
  local variable shows as a change; a game script compiled again without `-release -final` shows the debug calls
  that those options leave out (such as `Debug.TraceStack`) as added; the optimizer cases named here are the common
  ones, not all. A script in which two properties, variables, struct members or functions have the same
  name is `unreadable` (the compiler makes none).
  A `.pex` edited by hand can hide a change from `--against`: for a script the
  user doesn't trust, use `compare`. A hand-made script whose code builds more than 20 million characters of text in
  one function ends the whole run with exit code 2 and no results; the message names the script and the function.
  `--calls` and `--against` can't be used together.

- List an archive's files, optionally only paths that contain some text:

      python -I ba2_extract.py list tests/fixtures/a1.ba2 .pex

- Extract matching files into a folder (existing files are skipped unless `--force` is given):

      python -I ba2_extract.py extract tests/fixtures/a1.ba2 out alpha

- What changed between two archives:

      python -I ba2_extract.py diff tests/fixtures/a1.ba2 tests/fixtures/b.ba2

- Find the game's Data folders, and open a game archive by bare name:

      python -I ba2_extract.py where
      python -I ba2_extract.py list "Starfield - Interface.ba2" .swf

  `where` prints one Data folder per line, Steam libraries first, then Game Pass (`<drive>:\XboxGames\...`),
  or a line starting `No Starfield Data folder found` (exit code 0 either way). A bare name is read from the
  first of those folders that holds it; `--verbose` logs which one. If none holds it, the run stops with exit
  code 2 and an error naming the folders it looked in. Use `--data <folder>` to name the folder yourself,
  for example a Mod Organizer 2 mod folder (`<instance>/mods/<mod>/`) or the Vortex staging folder
  (`%APPDATA%/Vortex/starfield/mods/<mod>/`). A runnable example with the bundled test archive:

      python -I ba2_extract.py list a1.ba2 --data tests/fixtures

- Draw a picture of a model (needs numpy and Pillow). The bundled made-up table:

      python -I model_render.py tests/fixtures/model/meshes/made/table.nif table.png

  It prints `note: 1 decal or glass part(s) left out` and `wrote table.png (1024 x 1024, view three-quarter):
  6 part(s), 72 triangles, size 1.20 x 0.70 x 0.86 m`. All four views in one sheet:

      python -I model_render.py tests/fixtures/model/meshes/made/table.nif sheet.png --view all --size 640

  For a mod's or the game's model, give the stored name (`meshes/...`) and name each place to search with `--data`
  (a folder or a `.ba2`; the first given wins). Without `--data` the game's Data folder is searched. A mod's model
  can use the game's mesh files, so give the mod first and then the game's Data folder. An existing picture is
  refused without `--force`. It is a shape picture (one gray, no textures; decals, see-through glass, hidden
  and editor marker parts not drawn; skinned parts as stored, so a head or a body can lie on its side with its hair
  out of place), so don't judge colors or materials from it. Quote a `--background` value that starts with `#`
  (`"#202020"`), or the shell reads it as a comment. Ctrl+C ends a run that draws for too long. The `size` in the result
  line is the drawn parts' box in metres.

- Troubleshoot: add `--verbose` (log on stderr) or `--log sf-pex-tools.log` (append the log to a file) after the
  command name (`model_render.py` has none, so anywhere).

## 6. Inputs, outputs, exit codes, log

- **Input:** `.pex` files, `.nif` and `.mesh` files, folders (searched below them) and `.ba2` archives (read in
  memory).
  `ba2_extract.py` also takes an archive's bare name, which is looked up in `--data` or in the Steam and Game Pass
  Data folders. `pex_compare.py` and `model_render.py` need the archive's path.
- **Output:** stdout. `compare` prints one line per script (`same`, `DIFFERENT` with a diff, `ONLY IN first`,
  `ONLY IN second`, `UNREADABLE`, `DUPLICATE` when two files on one side match one name, or
  for `summary --against` hold the same script), or JSON with
  `--json`. `summary` prints a total and then each script, or JSON with `--json`. `extract` writes the files to the output folder you name and prints one line per file
  (`extracted ...` or `skipped (...)` with the reason: already there, unsafe name, name stored twice, a
  file/folder clash, or can't unpack it). Without `--force` it never replaces a file; with `--force` it swaps in a new file, so a
  hard link is replaced, never written through. `diff` prints counts and names of new, removed and changed
  files; a file whose stated size changed is listed with `stated sizes` and is not unpacked. Errors that stop
  the run go to stderr, starting `error:`, and name the file and the fix. A single damaged entry during
  `extract` is a `skipped (can't unpack it: ...)` line on stdout naming the entry, and the run goes on.
  `model_render.py` writes one PNG and prints `note:` lines and one `wrote ...` line.
- **Exit codes:** `pex_compare.py`: 0 all equivalent, 1 differences, 2 unreadable, a `DUPLICATE` name, or bad
  arguments. `summary`: 0 everything was read, 2 otherwise. `summary --against`: 0 nothing changed or only
  `Debug.Trace` calls, 1 a changed or new script, 2 unreadable or duplicate (scripts only in the original don't
  change it, unless one can't be read or two files hold it: it is listed as `unreadable` or `duplicate`). It also
  ends with 2, with only an `error:` line on stderr and nothing on stdout (also with `--json`), when the code of one
  function builds more than 20 million characters of text, which only a hand-made script does: use `compare` for it.
  `ba2_extract.py`: 0 OK (`diff`: identical), 1 `diff` found differences, 2 unreadable archive (`extract`:
  some entries were damaged, over `--max-size` or couldn't be written (`skipped (can't write it here ...)`)
  and were skipped, the rest were extracted; `diff`: also a
  name stored twice, or damage in a file whose size didn't change), or bad arguments. `model_render.py`: 0 the
  picture was written, 2 bad arguments, a missing package or a model that can't be read. A `diff` line with
  `stated sizes` doesn't prove the file unpacks; use `extract` or `pex_compare.py compare` to check that. All three
  scripts also exit with 2 when their output is closed before all of it was printed (`| head -5`), without a message
  (`extract` says so when it had to stop, unless `2>&1` sent its messages into the same pipe). Don't read that 2 as a
  damaged file.
- **Log:** only when asked: `--verbose` to stderr, or `--log FILE`, which adds to the end of FILE.

## 7. Limits

- It never changes the scripts, models or archives it reads, and never writes into the game folder unless that folder is
  given as the `extract` output folder or in the picture's or `--log` file's path. Don't do that.
- It makes no network connections and uploads nothing.
- Skyrim (big-endian) scripts and BSA archives aren't supported.
- A `.pex` doesn't store a parameter's default value, a custom event's name, or `Private`, `Protected`, `DebugOnly`
  or `BetaOnly` on a function: `compare` says `same` when only these changed in a script's source.
  Exceptions, for a script that calls the function, even its own: a call that leaves the argument out stores the
  default value, so the script is `DIFFERENT` once it is compiled with the new default; and the compiler leaves out
  calls to a `DebugOnly` function with `-release` and to a `BetaOnly` one with `-final`, so adding or removing that
  flag is `DIFFERENT` in a script compiled with that option.
- `compare` takes two files, or two collections (folders or archives). To compare one script from an archive,
  extract it first (`summary --against` can take one `.pex` against an archive).
- The game's own scripts and archives belong to Bethesda. Never put extracted game files in a repository, a
  release or a message.

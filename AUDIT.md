# sf-pex-tools: audits

Backfilled on 2026-12-04 from our review notes; each review ran on the date in its heading.

## Release review of 0.5.2 (2026-12-22)

- Two reviews of everything changed since the 0.5.1 tag, both on v0.5.1..77e28f3 and both clean in 1 round: `/code-review high`, set to show older problems and nits too, and `/security-review`. After them only documentation changed.
- Before the reviews, a bug hunt ran every documented command, and compared this version with the 0.5.1 release in 572 runs on the bundled files, which gave the same output apart from the version number, then in 469 runs on 40 other scripts, folders and archives. Six of those differed, all on purpose: long calls are now shown whole. Of the 31,410 functions in 121 archives of the game's Data folder, none builds more than 50,000 characters of text, so the limit of 20 million stops only a hand-made script. The hunt found no defect.
- Code review round 1 had 8 findings, none of them blocking. One is fixed: AGENTS.md didn't mention that limit. One didn't happen with the Creation Kit's compiler. We left the other six alone: two need a hand-made script (many functions that each stay just below the limit can still fill the memory, and one refused script ends the whole comparison), and four are about which unreadable archives and models get the advice to look for a newer version.
- Security review round 1 found nothing. It checked that the longer text now shown still goes through the same escaping, that a script refused at the limit can't pass as "the same", that nothing read from a file is run or used as a path, and that the CI job's rights are the same. A run on made-up scripts with terminal control characters after a call's first 497 characters printed no raw control character, on the screen or in the JSON.

## Release review of 0.5.1 (2026-12-22)

- Two reviews of everything changed since the 0.5.0 tag, both ending on v0.5.0..0c8043c: `/code-review high` in 3 rounds, set to show older problems and nits too, and `/security-review` in 1 round.
- Before the reviews, a bug hunt ran every documented command, and compared this version with the 0.5.0 release in 572 runs on the bundled files, then on the game's own scripts and the scripts of four mods. The only difference was the new `calls_cut` lines in the `--against` JSON. The Creation Kit's compiler confirmed the README's list of what a `.pex` doesn't store. The hunt found no blocking defect.
- Code review round 1 had 10 findings, 1 of them blocking, fixed in f6464c0: AGENTS.md said without exception that `compare` says `same` when only a parameter's default value changed. A script that calls its own function and leaves the argument out is `DIFFERENT`.
- Round 2 had 8 findings, 1 of them blocking, fixed in 43413e4: the README and AGENTS.md said the same about `DebugOnly` and `BetaOnly`. A script that calls such a function is `DIFFERENT` when it is compiled with `-release` (`DebugOnly`) or `-final` (`BetaOnly`). An old version number in the help text of `build_release.py` was fixed too, in 0c8043c.
- Round 3 was clean. Its 7 findings were all known from rounds 1 and 2, and none of them blocks.
- We left the findings that don't block alone. Most need a script in a namespace called `Scripts` in a folder without a `Scripts` folder of its own, or a call whose text is longer than 497 characters, which none of the 86,251 calls in the game's scripts is. The rest are about the wording of messages.
- Security review round 1 found nothing. It checked that the new error for an unsupported archive still stops the run and can't pass as one skipped file, that the name inside a script is only used to match scripts and never becomes a path, and that two files holding one script are still reported. A run on made-up files with path-like names and terminal control characters wrote no file it shouldn't, and printed no raw control character.

## Release review of 0.5.0 (2026-12-22)

- Two reviews of everything changed since the 0.4.0 tag, both ending on v0.4.0..8326858: `/code-review high` in 4 rounds, set to show older problems and nits too, and `/security-review` in 1 round.
- Before the reviews, a bug hunt ran every documented command, and compared this version with the 0.4.0 release in 572 runs on the bundled files. Three outputs differed, all on purpose: the exit code line in the help text, and the values of read-only properties on the screen and in `--json`. On the game's own scripts, the 103 values that `summary` now shows are the 103 in their source. The hunt found no defect.
- Code review round 1 had 9 findings, 2 of them blocking. After `2>&1 | head -5` a run ended with exit code 120 instead of 2, fixed in 81effca. With two single files whose scripts have different names, `summary --against` showed untouched calls to the script's own functions as changed. 0079914 and e6d6dbc fixed that for calls.
- Round 2 had 9 findings, 2 of them blocking, both about two script names again: the script's own global functions and its own type also showed as changed. bf495eb fixed them by giving the original the new name before comparing.
- Round 3 had 10 findings, 5 of them blocking. Four were in that renaming, which could even hide a removed event handler, so 8759ba5 takes it out. As in 0.4.0, whatever names the script's own type shows as changed, and the README names the limit. The fifth was advice to move a damaged archive of an official add-on out of the game's folder, fixed in 9758a4f.
- Round 4 was clean. It had 8 findings, none of them blocking.
- We left the findings that don't block alone, except a few that were cheap to fix. Most of the ones left need a full disk, output that is closed early or before the start, a script edited by hand, or files with mismatched names. The rest are about wording or small details of the output.
- Security review round 1 found nothing. It checked that a mesh stored inside a model is read only within its own block and never opens a file, that names in an archive still can't lead outside the output folder, and that an `extract` stopped by a closed pipe doesn't end as a success. It also checked that nothing read from a file is run, that control characters in names aren't printed raw, that the CI job's rights are the same, and that the new test script holds no user or computer name. It compared 0.4.0 with this version on 28,394 changed copies of the test scripts, and this version hid no change that 0.4.0 showed.

## Release review of 0.4.0 (2026-12-22)

- Two reviews of everything changed since the 0.3.0 tag, both ending on v0.3.0..025dace: `/code-review high` in 6 rounds and `/security-review` in 2 rounds. Nearly all of the change is the new script, `model_render.py`.
- Before the reviews, a bug hunt ran every documented command, and compared the older commands with the 0.3.0 release in 802 runs, which gave the same output. It found that parts made of opaque glass or fiberglass were left out of the picture, fixed in 4344c9f, and two unclear error messages, fixed in 53638a3.
- Code review round 1 found 2 blocking problems, fixed in ce3fd96. A mod's archive could lose to the game's own when both hold the same file, and solid parts whose material sits in a folder with "glass" in its name were left out.
- Round 2 found 1 blocking problem, fixed in f91cfdf: solid parts of things that are named after glass, such as a magnifying glass's handle, were left out too.
- Round 3 found nothing that blocks. Two small finds were fixed in d0a7b3e: the printed size counted points that no triangle uses, and a color such as `rgb(300,0,0)` ended in a traceback.
- Round 4's own finds didn't block, but checking them on 123,162 models showed 1 blocking problem, fixed in 86427fe: a model that lists the same part twice was refused as damaged. Two models of a published mod do this.
- Round 5 was clean.
- Security review round 1 found 1 blocking problem, on Windows only, fixed in 025dace. Pillow looks for a file named `fribidi.dll`, and Windows also looked in the working folder, so a mod that holds such a file could have run its code when the script was run from the mod's folder. The working folder is now left out of that search.
- Code review round 6, on that fix, was clean. It had 10 findings (2 important, 8 nits). The two important ones were known from rounds 3 and 4, and we left them alone: a Pillow built without its font library fails on `--view all`, and a folder whose name ends in `.ba2` inside a searched folder stops the run with an error that names it.
- Security review round 2 found nothing. It ran the script from a folder full of planted DLLs and Python files, before and after the fix: the old commit loaded `fribidi.dll` from there, and the new one loaded nothing. It also checked that a path stored in a model is never opened as a path, that nothing read from a file is run, and that the new CI job can only read.

## Release review of 0.3.0 (2026-12-22)

- Two reviews of everything changed since the 0.2.0 tag, both ending on v0.2.0..e69e2af: `/code-review high` in 9 rounds and `/security-review` in 2 rounds.
- Before the reviews, a bug hunt ran the code behind the new `summary` command on more than 5,000 published scripts and the game's own, and compared the older commands with the 0.2.0 release in 35 runs, which gave the same output. It found one defect that 0.2.0 has too: a script that tests which type an array has (`akThings is Form[]`) couldn't be read. It was fixed in ce18ad4.
- Code review round 1 found 7 blocking problems, fixed in e6f9045. One is in 0.2.0 too: `compare` could call two scripts the same when one uses a different Auto property whose name starts with `temp`. The others were changes that `summary --against` missed or showed wrongly.
- Rounds 2 to 5 found 3, 3, 4 and 5 blocking problems, most of them in `summary --against`. They were fixed in 7a4c900, c6dd5d6, 5451902 and c9c6d19, except two from round 2 that the README names as known limits: plain values the compiler's optimizer works out beforehand, and a property read inside a trace line.
- Round 6 found 1 blocking problem, in the part that left out variables only a trace line reads. Rounds 4 and 5 had found problems there too, so 7e6458b takes that part out, and the README names the limit.
- Round 7 was clean. It reported three more possible problems in `summary --against`. Each was tested with scripts from the Creation Kit's compiler, and none of them happened.
- Security review round 1 found nothing. It checked that the new commands only read and print, that names inside a script or archive never become a path to open, that nothing read from a file is run, and that the new test files hold no user or computer names.
- After these rounds, two made-up test scripts were renamed to `PexDoor` and `PexDoorBase`, and the commits were made again with the new names. The commits named above are the remade ones.
- Code review round 8, on the remade commits, found 1 blocking problem: `summary --against` could show an unchanged function as changed when the script was compiled with `-release` or `-final`. It was fixed in e69e2af. Its two other finds need folders with mismatched or doubled scripts, so we left them alone.
- Code review round 9 was clean. Its one find was a round 8 find again: a script shows as new, not as a duplicate, when the original is the script's own subfolder and that folder holds the script twice.
- Security review round 2 found nothing that blocks. It checked the same areas as round 1, and whether a script can hide a change from `summary --against`. A `.pex` file edited by hand can: we made three such files, and `summary --against` called each one the same while `compare` called each one different. None of 5,989 scripts made by the compiler has these shapes, so the code is unchanged, and the README names the limit.

## Release review of 0.2.0 (2026-12-17)

- Two reviews of everything changed since the 0.1.0 tag, ending on v0.1.0..fc482ba: `/code-review high` in 4 rounds and `/security-review` in 2 rounds.
- Code review round 1 found 1 blocking problem: the non-ASCII case fold for the Round 4 leftover had been put into the name match that `list`, `diff` and `pex_compare.py` use, but the game ignores only the case of A to Z. It was fixed in 1575ca1: the game-facing match is A to Z only again, and only `extract`'s skip check folds every letter, as Windows does. Round 2 was clean. It had one non-blocking find (some Greek letters with an iota subscript fold apart although Windows treats them as one), which we left alone as a contrived file name.
- Security review round 1 found nothing. It checked the kept invalid UTF-8 bytes against the folder-containment check, the wider device-name list, the new exit code, the texture header row size and the CI release job.
- A first CI run failed on Windows only, from a test that gave the folder check a short temporary path; the test was fixed in 8c76f3c. Code review round 3 (v0.1.0..8c76f3c) found 1 blocking problem: keeping invalid UTF-8 bytes made `compare --json` print lone surrogate escapes, which strict JSON readers outside Python refuse. It was fixed in fc482ba: the JSON shows each such byte as the text `\xNN`.
- Code review round 4 (v0.1.0..fc482ba) was clean. Its one non-blocking find (on Linux, `extract` skips both names of a pair such as an accented capital and its small form) is the documented Windows-style skip from round 1, announced for each entry, so we left it. Security review round 2 on the same range found nothing; it checked the same areas again plus the JSON output change.
- Before the reviews, a bug hunt compared this version with the 0.1.0 release on three real mod archives: output and exit codes were the same except where a fix changes them.
- This release fixes six of the seven Round 4 leftovers; the command names are left as they are, which is the author's call.

## Full-source review of 0.1.0 (2026-12-03)

- Two reviews of the whole source at the released tag: `/code-review high` and `/security-review`. Our review notes call this Round 4. It was the first full-source review since the release reviews below.
- The code review reported 3 important findings and 5 nits. The security review reported 0 findings.
- A triage pass proved each finding and found nothing that blocked, so no new release was made.
- The 7 leftovers are non-UTF-8 string bytes that compare equal, `extract` exiting 0 when every write failed, non-ASCII case pairs, missed device names, `where --data` being ignored, the DDS pitch, and the command names. They are recorded in our review notes (Round 4, 2026-12-03) and are open next steps for the tool.

## Release review of 0.1.0 (2026-11-18)

- Twelve rounds of `/code-review` at medium level ran before the release, one commit of fixes per round. The main finds were a wrong slice in the temporary-variable rename, build path, user and machine fields being compared, duplicate-name handling, and safer file writing in `extract`. A final security fix commit followed.
- `/security-review` ran on the whole tree twice, on every fix commit, and once more in full on the last commit. None of the runs found anything at 8 of 10 confidence or higher.
- Two low-severity items were left on purpose (an up-front lz4 check that can still ask for lz4, and a cosmetic ambiguity in how `clean()` writes characters above U+00FF). The notes do not record per-round finding counts.

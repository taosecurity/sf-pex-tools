# sf-pex-tools: audits

Backfilled on 2026-12-04 from our review notes; each review ran on the date in its heading.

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

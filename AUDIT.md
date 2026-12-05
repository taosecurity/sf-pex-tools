# sf-pex-tools: audits

Backfilled on 2026-12-04 from ToolReviews\NOTES.md and the tool's notes; each review ran on the date in its heading.

## Full-source review of 0.1.0 (2026-12-03)

- Two reviews of the whole source at the released tag: `/code-review high` and `/security-review`. Our review notes call this Round 4. It was the first full-source review since the release reviews below.
- The code review reported 3 important findings and 5 nits. The security review reported 0 findings.
- A triage pass proved each finding and found nothing that blocked, so no new release was made.
- The 7 leftovers are non-UTF-8 string bytes that compare equal, `extract` exiting 0 when every write failed, non-ASCII case pairs, missed device names, `where --data` being ignored, the DDS pitch, and the command names. They are recorded in our review notes (Round 4, 2026-12-03) and are open next steps for the tool.

## Release review of 0.1.0 (2026-11-18)

- Twelve rounds of `/code-review` at medium level ran before the release, one commit of fixes per round. The main finds were a wrong slice in the temporary-variable rename, build path, user and machine fields being compared, duplicate-name handling, and safer file writing in `extract`. A final security fix commit followed.
- `/security-review` ran on the whole tree twice, on every fix commit, and once more in full on the last commit. None of the runs found anything at 8 of 10 confidence or higher.
- Two low-severity items were left on purpose (an up-front lz4 check that can still ask for lz4, and a cosmetic ambiguity in how `clean()` writes characters above U+00FF). The notes do not record per-round finding counts.

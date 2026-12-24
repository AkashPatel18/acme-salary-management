# How AI was used

A running log. It records only what actually happened.

## Setup
Claude Code is the orchestrator. It plans with me and delegates to four agents defined in `.claude/agents/`: devops, tester, developer and reviewer. Shared rules are in `CLAUDE.md`.

## Log
| Stage | What happened | What I changed or rejected, and why |
|---|---|---|
| Workflow | The first design had five agents, including a planner | Removed the planner: a subagent cannot discuss the plan with me |
| Workflow | The first design ran every slice through three handoffs | Kept the full loop for login, salary changes and insights; the rest use a lighter loop |
| Scope | The first plan had no login | Added login with two roles |
| Planning | AI drafted the requirements, architecture, decisions and slices | Approved as drafted; chose Render for hosting |
| S1 review | The reviewer agent found that CI could pass with no UI in the image, missing assets returned a 200 page, and the API schema was public | Fixed all three, with failing tests first for the two in the backend |
| S2 review | The reviewer agent found that a failed query could print salaries to the logs, and that some generated names matched public figures | Hid query values in errors, changed the name lists, and added tests for both |
| Scope | The approved plan had two roles | I cut it to HR Manager only, because the brief names one user |
| S3 tests | The tester agent checked its tests against a throwaway implementation, then broke that in 14 ways to prove the tests catch mistakes | Kept the tests; the developer agent was not allowed to edit them |
| S3 review | The reviewer agent load-tested login and found that about 100 simultaneous requests froze the app for up to 60 seconds. All tests had passed | Rejected the first idea, a lock around password checks, because measurements showed it made the freeze worse. Requests now queue before taking a thread or connection |
| S3 browser check | The tester agent found "Sign out" off the edge of a phone screen, which no other test had caught | Fixed the header, and added a phone-width check to the browser test |
| S4 review | The reviewer agent compared over 2,000 list pages with its own calculation and found no mismatch. It also found that very long search text could stall the app, and that the test for stable paging could not fail | Limited the search text, corrected the test, and moved salary next to the name so it shows on a phone |
| S5 review | The reviewer agent found that an open edit form could save one person's details onto another after a jump in the browser history, and that Cancel closed the dialog while a deactivation still went through | Fixed both, with tests. I also set limits the developer agent had asked about: hire dates one year ahead, and today's date accepted for leaving in every time zone |
| S6 review | The reviewer agent compared 900 generated salary histories with its own calculation and found no mismatch, but saw the page confirm a change beside the old salary when a reload failed | The page now warns and offers to try again |
| S6 browser check | The tester agent found that pressing Back during a save left the old salary in the list | Fixed for all changes, with a test. Also moved the status next to the date, because a planned raise looked real on a phone |
| S7 tests | The plan, also written with AI, relied on PostgreSQL's built-in median. The tester agent found that it returns a floating-point number, against our own money rule | Corrected the plan, and kept a test that fails if a float is used |
| S7 review | The reviewer agent compared 4,899 answers with its own calculation; every figure matched. It also found that the page could show the last filter's totals under a new country, with no sign at all when offline | Old figures now disappear at once, and being offline shows an error. Added two tests, because the reviewer had shown that breaking two correct lines failed no test |
| S7 browser check | The tester agent answered the four questions in `REQUIREMENTS.md` using only the app. "Who is paid well below the median?" meant reading a list that mixed low and high pay | Added a filter for below or above the median, which was not in the plan |
| S7 fixes | The developer agent made four commits while the type check was failing, because its script did not stop on the error | Fixed in the next commit. The history was not rewritten |
| S8 review | The orchestrator asked the reviewer agent to measure large requests. One 200 MB request, without signing in, pushed the memory to over 900 MB on a host with 512 MB. The weakness had been there since login was built, and earlier reviews had missed it | The first fix limited the size of a request, but the next review showed that eight smaller ones still used 549 MB. After two failed rounds the agents stopped and asked me, and I approved one more. An import is now read only after the session check |
| S8 browser check | The tester agent dropped the connection just after a save. The page said the people had not been added, although they had | The page now says that they may have been added and offers to check again. Also added employee codes and accepted values, to make corrections easier |
| S8 third round | The reviewer agent's own suggestion, sending the file as plain text, had two side effects. The developer agent's test showed that slow uploads would hold database connections. The next review showed that another page on the same company domain could import people in the user's name | The session check now gives its connection back before the upload, and only CSV requests are accepted |
| Final audit | The reviewer agent compared the project with every line of the brief | Corrected outdated lines in the documents, measured test coverage, and stopped other sites from framing the app |
| Design | I asked for a look like Linear's, after every feature was done | The change touches only styles and layout. All existing tests passed without edits. Field borders are darker than Linear's, so that they are easy to see |

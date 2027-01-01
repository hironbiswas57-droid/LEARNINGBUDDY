# LearnMate usability improvements

The follow-up survey contains five named responses. Four respondents identified as students and said they did not build LearnMate. The findings are self-reported and need a moderated retest. No participant names are published here.

| Reported issue or idea | Feasibility | Decision and check |
| --- | --- | --- |
| Search bar and clearer navigation | High | Added examples and a quick guide to the Answer Library. Browser test selects an example and clears the filters. |
| Unclear next step after no result | High | Added clear-filter and study-assistant actions. Browser test opens the assistant with the query in the link. Asking requires sign-in. |
| Finding the source | High | The first source is visible beside each answer. Browser capture confirms the link appears. |
| Sample without signing up | High | Guest browsing remains available in the library; private assistant conversations still require an account. Added guest guidance. |
| Easier notes organization | High for search | Added title and subject filtering to the PDF shelf. Upload and private storage remain unchanged. |
| Simpler dashboard and tutorials | Medium | Quick guide added to the library. A unified dashboard needs separate design and testing. |
| Dark mode | Medium | Defer until the full set of screens can be checked for readability. |
| Picture upload and visual search | Medium to large | Defer. Requires image handling and a suitable visual-search service. |
| Maths grading errors and pop-ups | Needs confirmation | One respondent reported these. Reproduce the exact task with the participant before changing grading or notifications. |
| More reliable study assistant and trusted materials | Medium | Keep existing source and review features. Test answer quality on a defined set of questions before claiming improvement. |

## Evidence and checks

The before/after images in `docs/usability-evidence/` show the same local guest screen. Automated browser checks cover search suggestions, reset, assistant handoff and a mobile no-result view. Type checking, linting and the production build were run. These checks establish that the controls work, and do not establish improved user satisfaction. Ask independent learners to repeat the same tasks and collect fresh SUS ratings before making that claim.

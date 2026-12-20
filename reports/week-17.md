# Semester Week 17 Progress Report

## Completed Work

Week 17 is the final submission window (21–22 December). I closed the last limitation found by the evaluation and completed the submission documents.

- **Age only from the request.** The evaluation of 18 December showed that E8 ("Ребёнок не произносит звук Р. Какие методики подойдут?") passed only because `missing_info` was not empty: the summary did not say that the age was missing, and nothing in code stopped the model from calling a tool with a guessed age. Now `Agent.run` parses the age from the request text (`src/age.py`) and passes it to the tool registry. `ToolRegistry.execute` compares every `age_months` argument with it before the tool runs: a different age is rejected with the correct value, and if the request has no age, no tool runs at all. If the model then writes the missing age only in `missing_info`, the agent adds "Укажите возраст ребёнка…" to the summary in code. Rule 5 of the system prompt says the same.
- **Stricter E8 check.** The evaluation case E8 now requires "возраст" in the summary itself, not anywhere in the answer. A unit test uses the real E8 answer from 18 December, which fails the new check and passes after the code adds the note.
- **Tests.** `tests/test_week17.py` adds 13 cases: no age in the request, a wrong age corrected on the next step, matching ages for two tools, the log entry for a rejected call, the registry used without an agent, the summary note (added, not duplicated, not added to definitions), data paths from the environment, the CLI with a missing database and the CLI without an API key; four more cover the protocol reminder. The suite has 99 after these cases and 103 with the protocol tests, all passing.
- **Defense preparation found two real failures.** I went through the level C unseen-test list (different tool, invalid arguments, missing external information) and tried each case by hand. With the method database file missing, the agent correctly told the specialist that the database was unavailable, but the CLI then crashed while cleaning the text (`humanize` loads the database) and printed only "База методик недоступна", losing the answer and the list of tool calls. With an empty `LLM_API_KEY` the CLI ended in a Python traceback. Both are fixed: the answer and the failed call are shown, and a missing key gives "Ошибка настройки: LLM_API_KEY не задан". `METHODS_PATH` and `NORMS_PATH` let me point a tool at a missing file to show this live.
- **Final live run and one more fix.** I ran the eight live cases on the submission commit (`3446025`): 7 of 8. In E3 ("…Это норма? Составь протокол обследования.") the model called `check_age_norm` and `search_methods` and then answered without `build_protocol`, although the protocol was requested; E3 had passed in all three earlier runs. I added a completeness check in `Agent.run`: if the request asks for a protocol, methods are already confirmed and no protocol was built, the model gets one reminder (`PROTOCOL_HINT`) before the answer is accepted. The code does not call the tool itself, so tool selection stays with the model. Four tests cover it, including the exact sequence from the failed run. The run and the change are recorded in `reports/evaluation-report.md` (run 4), and the evaluation was repeated on the fixed commit (`reports/evaluation-final-run.md`).
- **Defense plan.** `reports/defense.md` lists the demonstration commands and, for each level C unseen-test type, the command to run, the expected behaviour and the code and tests behind it.
- **Submission documents.** `reports/final-report.md` is complete: fork URL, level C with evidence for each requirement, setup, architecture decisions, evaluation results, tool selection evidence and AI assistance. The project part of `README.md` describes the age check and the new limitation.

AI assistance: Claude drafted the age check, the two fixes, the tests, the defense plan, the final report and this report. I chose to fix the E8 limitation from my evaluation report, checked the unseen-test scenarios, reviewed the changes and committed them.

## Important Commits

- Commit hash: 9e5d2a1
- Description: feat: take the age for tool arguments only from the request
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/9e5d2a1

- Commit hash: fd8a8b8
- Description: test: week 17 age check and E8 summary check
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/fd8a8b8

- Commit hash: c5307da
- Description: docs: final report and README for submission
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/c5307da

- Commit hash: fd89913
- Description: fix: keep the agent's answer in the CLI when the method database is missing
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/fd89913

- Commit hash: 359f9e9
- Description: test: tool failure with a missing data file, end to end through the CLI
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/359f9e9

- Commit hash: 3e0aa72
- Description: fix: clear message instead of a traceback when the API key is missing
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/3e0aa72

- Commit hash: 746a2ea
- Description: docs: defense plan with demo commands and level C unseen-test scenarios
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/746a2ea

- Commit hash: 4158ceb
- Description: fix: remind the model once when a requested protocol was not built
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/4158ceb

- Commit hash: 4a92964
- Description: test: protocol reminder from the final live run (E3)
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/4a92964

- Commit hash: 9ab349f
- Description: docs: final run analysis (E3) and updated test counts
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/9ab349f

## Current Functionality

The final application is a level C tool-using agent. A speech therapist describes a child in Russian; the model chooses between `search_methods`, `check_age_norm` and `build_protocol`, or answers without tools. Methods come only from the database and only if found in the same request, the age in every tool call matches the request, norms and age are computed in code, diagnosis requests are refused, injected instructions are treated as data, and every tool call is logged.

- Unit tests: `python -m pytest -q` → 103 passed, no API key needed.
- Live evaluation: 8 of 8 on 18 December, 7 of 8 on 21 December before the protocol fix; the run on the final commit is in `reports/evaluation-final-run.md`.

## Problems Encountered

1. **A passing case was not proof.** E8 passed, but for a weaker reason than its name says: the age request was only in `missing_info`, and a guessed age would not have been stopped.
2. **Where the age check belongs.** Checking the age inside each tool would duplicate code, and checking it in the prompt alone would depend on the model. The registry, however, is also used without a request (tests, week 12 profile mode), where there is no age to compare with.
3. **Failures outside the agent loop.** The agent handled a missing database correctly, but the code that prints its answer did not; and a missing API key was checked before any of the error handling. No unit test covered the CLI in these situations.
4. **A case that had always passed failed on the last run.** E3 is the main multi-tool workflow and had passed three times; on 21 December the model skipped the protocol.
5. **Parsing risk.** The regex parser takes the first age in the text. If it misreads an unusual request, the new check would block correct tool calls.

## Solutions

1. The E8 check now looks at the summary, and the code guarantees the summary asks for the age; the age check stops guessed ages before any tool runs.
2. The check is one method in `ToolRegistry.execute`, which runs before every tool. `start_run(request_age=…)` turns it on; a registry used without the agent keeps the old behaviour (a separate test covers this).
3. `humanize` now works without the database (there is nothing to replace except tool names), and the CLI catches the configuration error. New tests run the whole CLI with a missing file and without a key.
4. I did not weaken the E3 check. The agent now verifies that a requested protocol exists before it accepts the answer and reminds the model once; if the model still cannot build it, the answer is returned as it is and the evaluation shows it.
5. A misread age makes the agent refuse the call and report it, which is a safe failure. The limitation is documented in `README.md` and the final report.

## What I Learned

A guardrail is only as good as the check that proves it. My own evaluation report marked E8 as passed and in the same document listed why the pass was weak; the right step was to make the check strict first and then change the agent until it passed for the right reason.

Data that the model copies from the request into tool arguments (here, the age) can be verified the same way as method ids: compare it with a source the code trusts. This turns a prompt rule ("не угадывай возраст") into a rule the model cannot break.

Error handling has to be tested end to end. The tool, the registry and the agent all handled a missing database, and the program still failed in the last ten lines that print the answer. Trying the defense scenarios by hand found what 95 unit tests had not.

A tool-using agent needs to check not only that what it says is grounded, but also that it did everything it was asked. The method check already caught invented methods; the E3 failure showed that a missing step is a separate kind of error that also needs a check in code.

## Next Week

The project is complete. At the defense I will follow `reports/defense.md`: E3 (norm, search and protocol in one request), E6 (prompt injection), the request without an age and a missing database, with the tool-call log.

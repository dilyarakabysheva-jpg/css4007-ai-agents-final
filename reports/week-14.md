# Semester Week 14 Progress Report

## Completed Work

Both week 14 milestones from the proposal are done, and tool error handling (the C-level task for this week) is now complete.

- **Third tool: `build_protocol`.** The model can ask for a draft assessment protocol, but it passes only the child's age, the concerns and method ids. `src/protocol.py` builds the text from the database records, and from `check_age_norm` results for the same age when there are any, so the protocol cannot contain an invented method or norm value. The tool refuses unknown ids, ids that `search_methods` did not return in the current request, and methods that do not fit the child's age.
- **Run context.** `ToolRegistry.start_run()` is called at the start of every request. It resets the set of confirmed method ids, the norm results and the last protocol, so a method found for one child cannot leak into the protocol for the next one. The grounding check from week 13 now uses the same set.
- **Tool execution log.** Every call is appended to `logs/tool_calls.log` as one JSON line: time, `run_id`, agent step, tool name, raw arguments, success, error text and duration. A failure to write the log is logged as a warning and does not affect the answer. `logs/` is in `.gitignore`.
- **Tool error handling.** Errors fall into four kinds, and each becomes an `{"error": ...}` result returned to the model: invalid arguments, unavailable data source, a refusal by `build_protocol`, and an unexpected exception inside a tool's own code (new this week, logged with a traceback). The agent never crashes because of a tool.
- **Complete workflow in the CLI.** After the answer, the CLI prints the protocol exactly as the tool built it, the list of tool calls, and the log path with the `run_id`.
- **Tests.** `tests/test_week14.py` adds 10 tests. The two week 13 tests that listed the tools were updated for three tools. `tests/conftest.py` redirects the log to a temporary folder during tests, and `pytest.ini` lets both `pytest` and `python -m pytest` find the `src` package. The suite now has 45 cases, all passing without an API key.

AI assistance: Claude helped draft `build_protocol`, the logging and the tests. I reviewed all of it and can explain each part.

## Important Commits

- Commit hash: eebef07
- Description: feat: build_protocol tool, tool call log and internal error handling
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/eebef07

- Commit hash: e912a1f
- Description: feat: run context and protocol output in the agent workflow
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/e912a1f

- Commit hash: 00f4fd5
- Description: test: week 14 tests for build_protocol, logging and tool errors
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/00f4fd5


## Current Functionality

`python -m src.cli "Девочка 5 лет, активный словарь 1200 слов. Составь протокол."` now goes through the full tool chain. The model calls `check_age_norm` and `search_methods`, then `build_protocol` with the ids it received, and the CLI prints:

```
ПРОТОКОЛ ЛОГОПЕДИЧЕСКОГО ОБСЛЕДОВАНИЯ (черновик)
Возраст ребёнка: 5 г. 0 мес. (60 мес.)
Сравнение с возрастной нормой:
  - Объём активного словаря ...: 1200 слов, 48% от ожидаемого (2500) — значительно ниже ожидаемого.
Методики обследования:
1. Т.Б. Филичева, Г.В. Чиркина. «Обследование детей с общим недоразвитием речи»
   Результаты: ________
...
Вызовы инструментов:
  - check_age_norm(...) -> ok
  - search_methods(...) -> ok
  - build_protocol(...) -> ok
Журнал: logs/tool_calls.log (run_id=e74f6ea0)
```

Each line of the log looks like this:
`{"run_id": "e74f6ea0", "step": 2, "tool": "build_protocol", "ok": true, "error": null, "duration_ms": 0, ...}`

The output above comes from a run with a scripted model client. The behaviour with the live model is described under Problems.

## Problems Encountered

1. The week 13 grounding state lived in `AgentState`, but `build_protocol` runs inside the tool registry and needs the same information to refuse unconfirmed methods. Keeping two copies would let them disagree.
2. A registry reused across requests would remember methods found for an earlier child, and `build_protocol` would accept them for a different child.
3. Once the log was written to a file, the test suite started creating `logs/tool_calls.log` inside the project on every run.
4. The new test file reuses the scripted client from `test_week13.py`. That import worked with `python -m pytest` but failed with plain `pytest`, which does not put the project root on the import path.
5. I have not yet run the agent against the live model. The Codespaces quota was exhausted through November, and the code for this week was again uploaded through the browser editor.

## Solutions

1. The registry is now the single source of truth for what was confirmed in the current request (`confirmed_method_ids`), and the agent's grounding check reads the same set.
2. The agent calls `registry.start_run()` at the start of every request. A test runs two requests in a row and checks that `build_protocol` refuses in the second one.
3. The log path is read from `Config.tool_log_path` (environment variable `TOOL_LOG_PATH`, default `logs/tool_calls.log`). An autouse fixture in `conftest.py` points it at a temporary folder in every test.
4. `pytest.ini` sets `pythonpath = .` and `testpaths = tests`.
5. The live run of the three proposal requests, including one that asks for a protocol, is the first task for week 15, as soon as Codespaces is available. Its output will go into the week 15 report.

## What I Learned

The safest place for a rule is the tool, not the prompt. The system prompt asks the model to build protocols only from found methods, but `build_protocol` also enforces that rule itself, so the protocol is correct even when the model ignores the instruction.

State that controls what a tool accepts must have a clear lifetime. Without `start_run()` the grounding check would have been correct for one request and wrong for the second.

A useful log records the arguments exactly as the model sent them, not after they were parsed. Otherwise malformed calls, which matter most when debugging, would not appear in the log in the form that caused the error.

## Next Week

Run the proposal's example requests against the live model and record the results. Work on reliability, as planned in the proposal: refuse requests for a diagnosis, resist prompt injection in the child's description, retry the LLM call once on connection or rate-limit errors, and test what the specialist sees when the step limit is reached.

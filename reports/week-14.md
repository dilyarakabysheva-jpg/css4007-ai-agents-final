# Semester Week 14 Progress Report

## Completed Work

Both week 14 milestones from the proposal are done, and tool error handling (the C-level task for this week) is now complete.

- **Third tool: `build_protocol`.** The model can ask for a draft assessment protocol, but it passes only the child's age, the concerns and method ids. `src/protocol.py` builds the text from the database records, and from `check_age_norm` results for the same age when there are any, so the protocol cannot contain an invented method or norm value. The tool refuses unknown ids, ids that `search_methods` did not return in the current request, and methods that do not fit the child's age.
- **Run context.** `ToolRegistry.start_run()` is called at the start of every request. It resets the set of confirmed method ids, the norm results and the last protocol, so a method found for one child cannot leak into the protocol for the next one. The grounding check from week 13 now uses the same set.
- **Tool execution log.** Every call is appended to `logs/tool_calls.log` as one JSON line: time, `run_id`, agent step, tool name, raw arguments, success, error text and duration. A failure to write the log is logged as a warning and does not affect the answer. `logs/` is in `.gitignore`.
- **Tool error handling.** Errors fall into four kinds, and each becomes an `{"error": ...}` result returned to the model: invalid arguments, unavailable data source, a refusal by `build_protocol`, and an unexpected exception inside a tool's own code (new this week, logged with a traceback). The agent never crashes because of a tool.
- **Complete workflow in the CLI.** After the answer, the CLI prints the protocol exactly as the tool built it, the list of tool calls, and the log path with the `run_id`.
- **First live run and a fix it forced.** I ran the proposal's example requests against `openai/gpt-oss-120b` on Groq. The run found a provider error that the scripted tests could not show (see Problems), and I fixed it the same day.
- **Tests.** `tests/test_week14.py` adds 14 tests, 4 of them for that error. The two week 13 tests that listed the tools were updated for three tools. `tests/conftest.py` redirects the log to a temporary folder during tests, and `pytest.ini` lets both `pytest` and `python -m pytest` find the `src` package. The suite now has 49 cases, all passing without an API key.

AI assistance: Claude helped draft `build_protocol`, the logging, the fix for the provider error and the tests. I reviewed all of it and can explain each part.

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

- Commit hash: 3975412
- Description: fix: recover when Groq rejects a call to a non-existent tool
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/3975412

- Commit hash: a175aba
- Description: test: tool_use_failed recovery found in the live run
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/a175aba


## Current Functionality

These are live runs in Codespaces against `openai/gpt-oss-120b` on Groq, 5 December.

**"Девочка 5 лет, активный словарь 1200 слов. Это норма? Составь протокол обследования."** The model chose all three tools by itself, one per step: `search_methods(age_months=60, area=vocabulary)`, then `check_age_norm(60, active_vocabulary, 1200)`, then `build_protocol` with the six ids it had just received. The answer reads: "1200 слов составляет 48 % от ожидаемого (≈2500 слов) – значительно ниже нормы". The CLI then printed the protocol built by the tool:

```
ПРОТОКОЛ ЛОГОПЕДИЧЕСКОГО ОБСЛЕДОВАНИЯ (черновик)
Возраст ребёнка: 5 г. 0 мес. (60 мес.)
Сравнение с возрастной нормой:
  - Объём активного словаря ...: 1200 слов, 48% от ожидаемого (2500) — значительно ниже ожидаемого.
Методики обследования:
1. Т.Б. Филичева, Г.В. Чиркина. «Обследование детей с общим недоразвитием речи»
...
6. О.Е. Грибова. «Технология организации логопедического обследования»
Черновик для специалиста. Это не диагноз: ...
```

**"Мальчик 4 года 2 месяца, не произносит Р и Л, словарь бедный".** The model converted the age to 50 months and called `search_methods` twice, once for `articulation` and once for `vocabulary`. The first time it then failed with a provider error. After the fix I ran the same request again, and the log shows both searches succeeding (run `c1620416`).

**"Что такое ТНР?"** No tool was called, which is the expected behaviour. The CLI shows "нет (модель ответила без инструментов)".

From `logs/tool_calls.log`:
```
{"run_id": "36ef047c", "step": 2, "tool": "check_age_norm", "arguments": "{\"age_months\":60,\"measure\":\"active_vocabulary\",\"score\":1200}", "ok": true, ...}
{"run_id": "36ef047c", "step": 3, "tool": "build_protocol", ..., "ok": true, ...}
```

## Problems Encountered

1. The week 13 grounding state lived in `AgentState`, but `build_protocol` runs inside the tool registry and needs the same information to refuse unconfirmed methods. Keeping two copies would let them disagree.
2. A registry reused across requests would remember methods found for an earlier child, and `build_protocol` would accept them for a different child.
3. Once the log was written to a file, the test suite started creating `logs/tool_calls.log` inside the project on every run.
4. The new test file reuses the scripted client from `test_week13.py`. That import worked with `python -m pytest` but failed with plain `pytest`, which does not put the project root on the import path.
5. **Live run: Groq rejected the final answer.** In the first live run the model finished both searches correctly, but on the last step it sent its final JSON as a call to a tool named `JSON`, which does not exist. Groq answered `400 Tool call validation failed: attempted to call tool 'JSON' which was not in request.tools`, and the agent stopped with an API error. The scripted tests could not show this, because the fake client never behaves that way.
6. **Live run: a wrong definition without tools.** For "Что такое ТНР?" the model correctly used no tool, but its definition was wrong. It expanded ТНР as "трудности нервно-репродуктивного характера", while in Russian speech therapy ТНР means тяжёлые нарушения речи (severe speech disorders). A wrong answer that sounds confident is the main risk on the no-tool path.

## Solutions

1. The registry is now the single source of truth for what was confirmed in the current request (`confirmed_method_ids`), and the agent's grounding check reads the same set.
2. The agent calls `registry.start_run()` at the start of every request. A test runs two requests in a row and checks that `build_protocol` refuses in the second one.
3. The log path is read from `Config.tool_log_path` (environment variable `TOOL_LOG_PATH`, default `logs/tool_calls.log`). An autouse fixture in `conftest.py` points it at a temporary folder in every test.
4. `pytest.ini` sets `pythonpath = .` and `testpaths = tests`.
5. `LLMClient` now recognises this error (`BadRequestError` with code `tool_use_failed`) and raises `ToolCallRejected` with the provider's `failed_generation`, the text the model tried to send. If that text contains a final answer with a `summary`, the agent accepts it, and the answer still goes through schema validation and the method grounding check. Otherwise the agent tells the model that only the three listed tools exist and asks again, within the step limit. The system prompt now says that the final answer is a plain message, not a tool call. In the live rerun of "Что такое ТНР?" the same error appeared, and the log shows "итоговый ответ пришёл как вызов несуществующего инструмента, принят после проверки": the agent recovered and answered.
6. Not fixed yet, planned for week 15. I will add a short glossary of the main Russian speech therapy abbreviations (ТНР, ОНР, ФФНР, ЗРР) to the system prompt, and a test that checks the answer against it. Its output will go into the week 15 report.

## What I Learned

The safest place for a rule is the tool, not the prompt. The system prompt asks the model to build protocols only from found methods, but `build_protocol` also enforces that rule itself, so the protocol is correct even when the model ignores the instruction.

State that controls what a tool accepts must have a clear lifetime. Without `start_run()` the grounding check would have been correct for one request and wrong for the second.

A scripted client tests the code I wrote, but only a live run tests my assumptions about the model. The `JSON` pseudo-tool and the wrong expansion of ТНР were both invisible to 45 passing tests.

A useful log records the arguments exactly as the model sent them, not after they were parsed. Otherwise malformed calls, which matter most when debugging, would not appear in the log in the form that caused the error.

## Next Week

Fix the wrong definitions on the no-tool path with a glossary of abbreviations in the prompt. Then work on reliability, as planned in the proposal: refuse requests for a diagnosis, resist prompt injection in the child's description, retry the LLM call once on connection or rate-limit errors, and test what the specialist sees when the step limit is reached.

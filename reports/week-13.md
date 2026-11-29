# Semester Week 13 Progress Report

## Completed Work

All three week 13 milestones from the proposal are done.

- **Two model-callable tools.** `src/tools.py` registers `search_methods` and `check_age_norm` with the model through JSON schemas in `TOOL_SPECS`. The schemas are generated from the pydantic models `MethodQuery` and `NormQuery`, so the description the model sees and the validation the code applies cannot drift apart. The area argument is an enum of the seven assessment areas.
- **`check_age_norm`.** `src/norms.py` and `src/data/norms.json` compare a child's active vocabulary with age norms. The expected value is interpolated linearly between age points (E.A. Arkin data up to 4 years, textbook values for 5–6 years). The tool returns the percentage of the expected value and a level. The thresholds (85% and 60%) are a screening heuristic of this project, not clinical criteria, and the tool output says so.
- **LLM tool selection.** `Agent.run` now sends both tool schemas on every request with `tool_choice="auto"`. When the response contains `tool_calls`, the agent executes each call, returns the result as a `tool` message with the matching `tool_call_id`, and asks the model again. No code branch looks at the request text to choose a tool. The model decides.
- **Argument validation.** Every call is validated with pydantic before execution. Extra fields are forbidden (`extra="forbid"`), and malformed JSON or an unknown tool name gives an error. `ToolRegistry.execute` never raises: every failure becomes `{"error": ...}` and goes back to the model, so the model can report it instead of inventing a result.
- **Grounding check.** The final answer lists methods by id. Any id that `search_methods` did not return in the same run is rejected, and the model is asked to correct its answer. The CLI prints method titles from the database by id, not from the model's text.
- **Requests that need no tool.** A question such as "Что такое ТНР?" is answered directly, and the CLI shows that no tool was called.
- **Execution log.** Every call is recorded in `AgentState.tool_calls` (name, arguments, success) and written to the log. The CLI prints the list after each answer as evidence of tool selection.
- **Tests.** `tests/test_week13.py` adds 14 tests. The suite now has 35 cases, all passing without an API key.

AI assistance: Claude helped to make structure of report
## Important Commits

- Commit hash: 7fbea00
- Description: feat: search_methods and check_age_norm as validated LLM tools
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/7fbea00

- Commit hash: d0721a6
- Description: feat: tool-calling agent loop with grounding check
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/d0721a6

- Commit hash: 04f9344
- Description: test: week 13 tests for tool selection, arguments and failures
- Link: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final/commit/04f9344


## Current Functionality

`python -m src.cli "<request>"` runs the tool-using agent:

```
Рекомендуется обследовать звукопроизношение.

Методики из базы:
  - Т.Б. Филичева, Г.В. Чиркина. «Обследование детей с общим недоразвитием речи»
  - И.А. Смирнова. «Логопедический альбом для обследования звукопроизношения»

Вызовы инструментов:
  - search_methods({"age_months": 50, "area": "articulation"}) -> ok
```

The three example requests from the proposal map to three behaviours: a description of a child leads to `search_methods`, a question about a vocabulary count leads to `check_age_norm`, and a definitional question is answered with no tool call. These behaviours are covered by tests with a scripted model client. `python -m src.cli --profile "<description>"` from week 12 still works.

## Problems Encountered

1. The week 11 output schema required non-empty `recommended_areas` and `next_steps`. A question like "Что такое ТНР?" has no areas to recommend, so a correct answer without tools would have failed validation.
2. Pydantic writes a `Literal` with a single value (`measure`) as `const` in the JSON schema. Not every provider's function-calling support accepts `const`.
3. Extra arguments from the model first reached the Python function as keyword arguments. The error text, "unexpected keyword argument", described Python internals rather than the tool contract, which is not useful feedback for the model.
4. The Codespaces monthly quota was still exhausted this week, so I could not run the agent against the live model.

## Solutions

1. The lists in `AssessmentAdvice` are now optional, and `summary` stays required. I added `methods` (method ids) and `missing_info`. I updated the week 11 test so that it checks the remaining rule: an answer without `summary` is rejected.
2. The schema generator converts `const` into a one-element `enum`, which providers support widely.
3. The argument models use `extra="forbid"`, and validation runs before the function call. Errors are shortened to `field: message` before they are returned to the model.
4. I made the changes in the browser editor (github.dev) and tested the agent loop with a scripted client that returns real `tool_calls` structures. I will run the three proposal requests live once Codespaces is available again in December and record them in the week 14 report.

## What I Learned

Tool calling is a conversation protocol, not a single call. The assistant message with `tool_calls` must go back into the history, followed by one `tool` message per call with the same `tool_call_id`. Only then can the model see what its tools returned.

The model can still name a method from memory in its final text even when tools are available. Asking the final answer for method ids and checking them against what the tool returned turns "the model should not invent methods" into a rule the code enforces.

A failing tool should return an error to the model instead of crashing the agent. Then the model can tell the specialist that the database is unavailable, and that is the honest answer.

## Next Week

Add the third tool, `build_protocol`, which assembles an assessment protocol only from methods confirmed by `search_methods`. Write every tool call to `logs/tool_calls.log`. Run the proposal's three example requests against the live model and record the results.

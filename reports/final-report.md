# Final Report

## Fork URL and Final Commit Hash

- Fork: https://github.com/dilyarakabysheva-jpg/css4007-ai-agents-final
- Branch: `main`
- Final commit hash: the head of `main` at submission time, which is the last week 17 report commit. The exact hash is given in the submission form, because a commit cannot contain its own hash. The last code change is the week 17 age check (see `reports/week-17.md`).

## Demonstrated Level and Functionality

**Level C: a tool-using agent.** Speech Therapy Assessment Assistant for speech therapists (логопеды) working with children aged 1–8 years in Kazakhstan.

A specialist describes a child in free Russian text. The agent (`openai/gpt-oss-120b` on Groq) decides on its own whether to:

- search a curated database of 11 Russian-language assessment methods (`search_methods`);
- compare a vocabulary count with age norms (`check_age_norm`);
- build a draft assessment protocol from methods it has found (`build_protocol`);
- answer directly without tools (definitions such as "Что такое ТНР?").

The answer is a validated JSON object (summary, areas, method ids, next steps, missing data). The CLI shows method titles from the database, not from the model's text, prints the protocol, lists every tool call and ends with "Это не диагноз. Решение принимает специалист."

C-level requirements and where they are met:

| Requirement | Evidence |
|---|---|
| ≥ 2 meaningful tools | 3 tools in `src/tools.py` |
| Tools registered with the LLM, LLM decides | JSON schemas from pydantic models, `tool_choice="auto"`, no `if` on the request text |
| Real execution, results returned to the LLM | `Agent._run_tools` adds each result as a `tool` message |
| Answer based on tool results | method grounding check in `Agent.run`; `build_protocol` accepts only confirmed ids; a requested protocol is checked before the answer is accepted |
| Requests without tools | E1 (glossary definition, no tool calls) |
| Argument validation | pydantic models with `extra="forbid"`, age range 12–96 months, enums for areas and measures; since week 17 the age must match the request |
| Failed tools and unavailable information | every failure becomes `{"error": …}` for the model; E7 (age out of range), E8 (no age) |
| ≥ 8 tests | 103 unit tests + 8 live evaluation cases |
| Tool execution logs | `logs/tool_calls.log`, one JSON line per call |

## Setup and Execution

```bash
pip install -r requirements.txt
cp .env.example .env            # put the Groq key after LLM_API_KEY=
python -m pytest -q             # 103 tests, no API key needed
python -m src.cli "Девочка 5 лет, активный словарь 1200 слов. Это норма? Составь протокол обследования."
LOG_LEVEL=INFO python -m src.cli "..."   # shows every agent step
python -m src.evaluate                   # live evaluation E1–E8, writes reports/evaluation-report.md
```

All settings (model, base URL, step limit, timeout, retries, log path) are environment variables, listed in `README.md` and `.env.example`. The API key is never written to logs.

## Architecture and Decisions

```
request → wrap as data (<<<ЗАПРОС … ЗАПРОС>>>) → Agent.run → LLM with 3 tool schemas
   ↑                                                              │ tool_calls / final JSON
   └──── tool results ({"…"} or {"error": …}) ◄── ToolRegistry.execute (validated args)
final JSON → schema → grounding → diagnosis check → missing-age note → CLI
```

Main decisions and why:

1. **The database, not the model, is the source of methods.** A general chatbot recommended English tests (GFTA-2, PPVT-4) that are not used in Kazakhstan. Here a method id can appear in the answer only if `search_methods` returned it in the same request (`registry.start_run()` resets this per request).
2. **Numbers are computed in code.** Age in months is parsed by a regex (`src/age.py`) because the model made arithmetic errors ("4 года 2 месяца" → 52). Norm comparison is done by `check_age_norm`.
3. **Failures are data for the model.** Invalid arguments, a missing database file or an exception inside a tool never crash the agent; the model receives the error and reports it honestly.
4. **Guardrails are enforced in code, not only in the prompt.** Even if the model followed an injection, it could not name a method outside the database or build a protocol from unconfirmed ids.
5. **Provider problems are handled explicitly.** Groq often rejects the final answer as a call to a non-existent `JSON` tool; the agent recovers it from `failed_generation` and validates it as usual (week 14). Rate limits are retried with `Retry-After` (week 15).
6. **Week 17: age only from the request.** Tool arguments with an age different from the request are rejected, and without an age in the request no tool runs. This closes the E8 limitation from the evaluation: the agent cannot pick methods for a guessed age, and the summary itself asks for the age.
7. **Week 17: failures found while preparing the defense.** With the method database missing, the CLI used to drop the agent's honest answer and print only an error; now the answer and the failed tool call are shown. A missing API key used to end in a traceback; now it is a clear message. Data file paths can be set with `METHODS_PATH` and `NORMS_PATH`, so a tool failure can be shown live.
8. **Week 17: completeness check for a requested protocol.** In the live run of 21 December the model built no protocol in E3 although it was asked for. The code does not call `build_protocol` itself; it checks that the requested result exists and, if not, sends the model one reminder. Tool selection stays with the model.

## Evaluation Results and Limitations

- **Unit tests:** `python -m pytest -q` → **103 passed** (scripted model client with real `tool_calls` structures; provider errors, injection, diagnosis, step limit, logging, age check, missing data file, missing API key, protocol reminder).
- **Live evaluation:** five runs of the same eight cases (E1–E8). Runs 1 and 2 gave 7/8 (E7: a wrong check; E5: a real agent weakness, fixed in the prompt), run 3 on 18 December gave 8/8. Run 4 on 21 December gave 7/8: in E3 the model skipped `build_protocol`; a completeness check in code now reminds it once. The run on the final commit is in `reports/evaluation-final-run.md`. Failure analysis of every run: `reports/evaluation-report.md`.

Limitations:

- The method database (11 methods) and the norms (active vocabulary only) are small and hand-curated; values must be checked against printed sources before real use.
- The model is not deterministic; one passing run is evidence, not a guarantee.
- The diagnosis check is pattern-based and can miss an unusual wording.
- The age parser takes the first age in the text; an unusual wording can make it refuse a tool call (safe failure, but the specialist has to rephrase).
- Free-tier Groq rate limits make a full live evaluation take several minutes.

## Tool Selection Evidence (C/A)

From the live evaluation of 18 December (tool calls chosen by the model, recorded in `logs/tool_calls.log` and in the report):

| Case | Request | Tools chosen | Why this is correct |
|---|---|---|---|
| E1 | "Что такое ТНР?" | none | definition from the glossary, no child data |
| E2 | boy 4 y 2 m, Р and Л, poor vocabulary | `search_methods` ×3 | one search per assessment area, age 50 months |
| E3 | girl 5 y, 1200 words, "норма?", protocol | `check_age_norm` → `search_methods` → `build_protocol` | number + norm question, then methods, then the requested protocol |
| E4 | boy 4 y, 1500 words, "соответствует?" | `check_age_norm` only | norm question without a protocol request |
| E7 | child of 10 | none | outside 12–96 months, explained without tools |

The same code produced different tool sequences for different requests; there is no hard-coded call order.

## State, Multi-step Trace, and Guardrails (A)

Not required for level C. The defense plan with demo commands and the level C unseen-test scenarios is in `reports/defense.md`. What the agent has anyway:

- **State per request:** `AgentState` (messages, tool call journal, step counter, recovered rejections) and the registry run context (`run_id`, confirmed method ids, norm results, request age, last protocol).
- **Multi-step loop with a limit:** `AGENT_MAX_STEPS` (default 8); on the limit the agent stops with a clear message listing the tools it called.
- **Trace:** each tool call is logged with `run_id`, step, raw arguments, ok/error and duration; `LOG_LEVEL=INFO` shows each step.
- **Guardrails:** request passed as delimited data, diagnosis rejection and rewrite, supported age range, method grounding, age grounding (week 17), retries with timeout.

## Research Paper and Presentation (A)

Not applicable: the project is submitted at level C.

## AI Assistance Disclosure

AI coding assistance (Claude) was used throughout the project. From week 12 on it drafted most of the code, tests and report text under my direction. I chose the topic, the scope and the method database, ran every live test and evaluation, reported the problems they found (wrong age arithmetic, the `JSON` pseudo-tool, internal names in the output, the E5 and E7 failures, the E8 limitation) and decided what to change. I reviewed and committed each change. Each weekly report states what was AI-assisted that week.

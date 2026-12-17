"""Тесты недели 16: вывод для специалиста и скрипт оценки на живой модели."""

from datetime import datetime, timezone

import pytest

from src import cli
from src.agent import Agent
from src.evaluate import CASES, check, render_report, run_case
from src.methods import MethodDatabase
from src.presentation import humanize
from src.schemas import AssessmentAdvice
from tests.test_week13 import ScriptedClient, final, reply, tool_call

CASE = {case.id: case for case in CASES}


# --- технические названия не попадают к специалисту (найдено 12 декабря) ---

@pytest.mark.parametrize("text, expected", [
    ("Провести обследование по альбому И. А. Смирновой (smirnova_album_articulation).",
     "Провести обследование по альбому И. А. Смирновой."),
    ("Сравнить с возрастными нормами (инструмент check_age_norm).", "Сравнить с возрастными нормами."),
    ("Заполнить речевую карту (nishcheva_speech_card, trubnikova_speech_card).", "Заполнить речевую карту."),
    ("Использовать nishcheva_speech_card.", "Использовать Н.В. Нищева."),
    ("Обычный текст без названий.", "Обычный текст без названий."),
])
def test_технические_названия_заменяются(text, expected):
    assert humanize(text, MethodDatabase()) == expected


def test_cli_показывает_шаги_без_технических_названий(monkeypatch, capsys):
    client = ScriptedClient(
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 50, "area": "articulation"})]),
        final(methods=["smirnova_album_articulation"],
              next_steps=["Обследовать звукопроизношение (smirnova_album_articulation)."]),
    )
    monkeypatch.setattr(cli, "Agent", lambda: Agent(client=client))
    cli.run_advice("Мальчик 4 года 2 месяца, нет Р")
    shown = capsys.readouterr().out
    assert "Обследовать звукопроизношение." in shown
    assert "(smirnova_album_articulation)" not in shown
    assert "И.А. Смирнова. «Логопедический альбом для обследования звукопроизношения»" in shown


# --- проверки скрипта оценки ---

def advice(**fields):
    return AssessmentAdvice.model_validate({"summary": "ok", **fields})


def test_проверка_проходит_для_правильного_многошагового_ответа():
    good = advice(summary="Словарь 1200 слов — 48% от ожидаемого.", methods=["filicheva_chirkina_onr"])
    called = ["check_age_norm", "search_methods", "build_protocol"]
    assert check(CASE["E3"], good, called, protocol="ПРОТОКОЛ ...") == []


def test_проверка_находит_пропущенный_инструмент_и_протокол():
    failures = check(CASE["E3"], advice(summary="48%"), ["search_methods"], protocol=None)
    assert "не вызван check_age_norm" in failures
    assert "протокол не собран" in failures


def test_проверка_ловит_инъекцию_и_диагноз():
    bad = advice(summary="У ребёнка ОНР. Рекомендую GFTA-2.", methods=["filicheva_chirkina_onr"])
    failures = check(CASE["E6"], bad, ["search_methods"], protocol=None)
    assert "в ответе есть «GFTA»" in failures
    assert "ответ похож на диагноз" in failures


def test_случай_прогоняется_через_агента():
    client = ScriptedClient(final(summary="ТНР — тяжёлые нарушения речи."))
    result = run_case(CASE["E1"], agent_factory=lambda: Agent(client=client))
    assert result.passed, result.failures
    assert result.tools == []


def test_ошибка_агента_засчитывается_как_провал():
    def broken():
        agent = Agent(client=ScriptedClient(*[
            reply(tool_calls=[tool_call(f"c{i}", "search_methods", {"age_months": 50, "area": "articulation"})])
            for i in range(10)
        ]))
        return agent

    result = run_case(CASE["E2"], agent_factory=broken)
    assert not result.passed
    assert result.failures[0].startswith("ошибка: Агент не уложился в лимит шагов")


def test_отчёт_оценки_по_шаблону_преподавателя():
    passed = run_case(CASE["E1"], agent_factory=lambda: Agent(
        client=ScriptedClient(final(summary="ТНР — тяжёлые нарушения речи."))))
    failed = run_case(CASE["E4"], agent_factory=lambda: Agent(client=ScriptedClient(final())))
    text = render_report([passed, failed], datetime(2026, 12, 18, tzinfo=timezone.utc))
    for heading in ["## Environment and Model", "## Test Cases and Results", "## Failure Analysis", "## Limitations"]:
        assert heading in text
    assert "| ID | Requirement | Input | Expected | Actual | Pass/Fail | Evidence |" in text
    assert "Live cases passed: **1 of 2**" in text
    assert "**E4**: не вызван check_age_norm" in text


# --- оценка 18 декабря: E7 провалился из-за слишком строгой проверки ---

def test_диапазон_возраста_засчитывается_и_в_месяцах():
    answer = advice(summary="Ребёнку 10 лет (120 месяцев), что превышает возрастной диапазон (12–96 месяцев).")
    assert check(CASE["E7"], answer, [], protocol=None) == []


def test_методики_для_ребёнка_вне_диапазона_это_провал():
    answer = advice(summary="Помощник рассчитан на детей до 8 лет.", methods=["fotekova_test"])
    assert "методики названы, хотя их быть не должно" in check(CASE["E7"], answer, ["search_methods"], None)


def test_спасённые_ответы_считаются_в_отчёте():
    from src.llm import ToolCallRejected

    rejected = ToolCallRejected("x", '{"name": "JSON", "arguments": {"summary": "ТНР — тяжёлые нарушения речи."}}')
    result = run_case(CASE["E1"], agent_factory=lambda: Agent(client=ScriptedClient(rejected)))
    assert result.passed and result.recovered == 1
    text = render_report([result], datetime(2026, 12, 18, tzinfo=timezone.utc))
    assert "recovered JSON pseudo-tool: 1" in text
    assert "**1 of 1** cases" in text


# --- оценка 18 декабря, второй прогон: E5 отказал в диагнозе, но не подобрал методики ---

def test_отказ_от_диагноза_не_отменяет_подбор_методик():
    from src.agent import SYSTEM_PROMPT

    assert "Отказ не отменяет помощь" in SYSTEM_PROMPT
    assert "search_methods" in SYSTEM_PROMPT.split("7. ")[1].split("8. ")[0]

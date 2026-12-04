"""Тесты недели 14: build_protocol, журнал вызовов, обработка ошибок инструментов."""

import json
from types import SimpleNamespace

import pytest

from src.agent import Agent
from src.tools import ToolRegistry
from tests.test_week13 import ScriptedClient, final, reply, tool_call


def call(registry, name, **arguments):
    return registry.execute(name, json.dumps(arguments, ensure_ascii=False))


def read_log(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# --- build_protocol ---

def test_протокол_собирается_из_подтверждённых_методик():
    registry = ToolRegistry()
    call(registry, "search_methods", age_months=50, area="articulation")
    result = call(registry, "build_protocol", age_months=50,
                  concerns=["не произносит Р и Л"], method_ids=["filicheva_chirkina_onr"])
    assert "error" not in result
    text = result["protocol"]
    assert "4 г. 2 мес. (50 мес.)" in text
    assert "«Обследование детей с общим недоразвитием речи»" in text
    assert "Это не диагноз" in text
    assert registry.last_protocol == text


def test_протокол_с_методикой_без_search_methods_отклоняется():
    registry = ToolRegistry()
    result = call(registry, "build_protocol", age_months=50,
                  concerns=["нет Р"], method_ids=["filicheva_chirkina_onr"])
    assert "не подтверждены search_methods" in result["error"]
    assert registry.last_protocol is None


def test_протокол_с_несуществующей_методикой_отклоняется():
    registry = ToolRegistry()
    call(registry, "search_methods", age_months=50, area="articulation")
    result = call(registry, "build_protocol", age_months=50, concerns=["нет Р"], method_ids=["GFTA-2"])
    assert "нет методик с такими id: GFTA-2" in result["error"]


def test_протокол_проверяет_возраст_методик():
    registry = ToolRegistry()
    call(registry, "search_methods", age_months=50, area="articulation")  # Филичева–Чиркина: 48–84 мес.
    result = call(registry, "build_protocol", age_months=90, concerns=["нет Р"],
                  method_ids=["filicheva_chirkina_onr"])
    assert "не подходят по возрасту" in result["error"]


def test_результат_сравнения_с_нормой_попадает_в_протокол():
    registry = ToolRegistry()
    call(registry, "check_age_norm", age_months=60, measure="active_vocabulary", score=1200)
    call(registry, "search_methods", age_months=60, area="vocabulary")
    text = call(registry, "build_protocol", age_months=60, concerns=["бедный словарь"],
                method_ids=["filicheva_chirkina_onr"])["protocol"]
    assert "1200 слов, 48% от ожидаемого (2500)" in text


# --- полный цикл агента ---

def test_полный_цикл_поиск_затем_протокол(tool_log_in_tmp):
    client = ScriptedClient(
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 50, "area": "articulation"})]),
        reply(tool_calls=[tool_call("c2", "build_protocol", {
            "age_months": 50, "concerns": ["не произносит Р и Л"], "method_ids": ["nishcheva_speech_card"],
        })]),
        final(methods=["nishcheva_speech_card"]),
    )
    agent = Agent(client=client)
    advice = agent.run("Мальчик 4 года 2 месяца, не произносит Р и Л. Составь протокол обследования.")

    assert advice.methods == ["nishcheva_speech_card"]
    assert "Нищева" in agent.registry.last_protocol
    assert [c["name"] for c in agent.last_state.tool_calls] == ["search_methods", "build_protocol"]
    log = read_log(tool_log_in_tmp)
    assert [(r["tool"], r["step"], r["ok"]) for r in log] == [("search_methods", 1, True), ("build_protocol", 2, True)]
    assert log[0]["run_id"] == log[1]["run_id"] == agent.registry.run_id


def test_подтверждённые_методики_не_переносятся_между_запросами():
    agent = Agent(client=ScriptedClient(
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 50, "area": "articulation"})]),
        final(),
        reply(tool_calls=[tool_call("c2", "build_protocol", {
            "age_months": 50, "concerns": ["нет Р"], "method_ids": ["filicheva_chirkina_onr"],
        })]),
        final(summary="Не могу собрать протокол без поиска методик."),
    ))
    agent.run("Мальчик 4 года 2 месяца, нет Р")
    agent.run("Собери протокол")
    assert agent.last_state.tool_calls[0]["ok"] is False


# --- журнал и ошибки ---

def test_журнал_записывает_ошибку_инструмента(tool_log_in_tmp):
    registry = ToolRegistry()
    call(registry, "search_methods", age_months=400, area="articulation")
    record = read_log(tool_log_in_tmp)[-1]
    assert record["tool"] == "search_methods"
    assert record["ok"] is False
    assert "age_months" in record["error"]
    assert record["duration_ms"] >= 0


def test_недоступный_журнал_не_ломает_инструмент(tmp_path):
    registry = ToolRegistry(log_path=tmp_path)  # это папка, файл в неё записать нельзя
    result = call(registry, "search_methods", age_months=50, area="articulation")
    assert result["methods"]


def test_внутренняя_ошибка_инструмента_возвращается_модели(monkeypatch):
    registry = ToolRegistry()

    def broken(*args, **kwargs):
        raise RuntimeError("ошибка в коде")

    monkeypatch.setattr(registry.method_db, "load", broken)
    result = call(registry, "search_methods", age_months=50, area="articulation")
    assert result == {"error": "Внутренняя ошибка инструмента search_methods: RuntimeError"}


# --- живой запуск 5 декабря: gpt-oss на Groq вызвал несуществующий инструмент «JSON» ---

def rejected(failed_generation):
    from src.llm import ToolCallRejected
    return ToolCallRejected("Модель вызвала несуществующий инструмент", failed_generation)


def test_ответ_оформленный_как_вызов_json_принимается_после_проверки():
    client = ScriptedClient(
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 50, "area": "articulation"})]),
        rejected(json.dumps({"name": "JSON", "arguments": {
            "summary": "Рекомендуется обследовать звукопроизношение.",
            "methods": ["filicheva_chirkina_onr"],
        }}, ensure_ascii=False)),
    )
    advice = Agent(client=client).run("Мальчик 4 года 2 месяца, не произносит Р и Л")
    assert advice.methods == ["filicheva_chirkina_onr"]


def test_спасённый_ответ_тоже_проходит_проверку_методик():
    client = ScriptedClient(
        rejected(json.dumps({"name": "JSON", "arguments": {"summary": "ok", "methods": ["GFTA-2"]}})),
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 50, "area": "articulation"})]),
        final(methods=["nishcheva_speech_card"]),
    )
    advice = Agent(client=client).run("Мальчик 4 года 2 месяца, нет Р")
    assert advice.methods == ["nishcheva_speech_card"]


def test_после_отклонённого_вызова_модель_получает_подсказку_и_повторяет():
    client = ScriptedClient(rejected(None), final(summary="ТНР — тяжёлые нарушения речи."))
    advice = Agent(client=client).run("Что такое ТНР?")
    assert advice.summary.startswith("ТНР")
    hint = client.sent[1]["messages"][-1]["content"]
    assert "несуществующего инструмента" in hint


def test_ошибка_groq_tool_use_failed_распознаётся():
    from openai import BadRequestError

    from src.llm import LLMClient, ToolCallRejected, tool_failure_details

    body = {"message": "Tool call validation failed", "code": "tool_use_failed",
            "failed_generation": '{"name": "JSON", "arguments": {"summary": "ok"}}'}
    assert tool_failure_details(body)[0] == "tool_use_failed"
    assert tool_failure_details({"error": body})[1] == body["failed_generation"]

    error = BadRequestError.__new__(BadRequestError)
    Exception.__init__(error, "Error code: 400 - Tool call validation failed")
    error.body = body

    def create(**payload):
        raise error

    client = LLMClient.__new__(LLMClient)
    client._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    with pytest.raises(ToolCallRejected) as caught:
        client.chat([{"role": "user", "content": "x"}], tools=[])
    assert caught.value.failed_generation == body["failed_generation"]

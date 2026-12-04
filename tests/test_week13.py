"""Тесты недели 13: инструменты, выбор инструментов моделью, ошибки инструментов.

ScriptedClient подменяет модель: он по очереди отдаёт заранее заданные ответы
в формате OpenAI SDK (с tool_calls или с текстом) и запоминает, что ему прислали.
Так проверяется сам цикл агента: что результат инструмента действительно
возвращается модели и что ответ строится на нём, без живого API.
"""

import json
from types import SimpleNamespace

import pytest

from src.agent import Agent
from src.llm import LLMError
from src.methods import MethodDatabase
from src.norms import NormDatabase, check_age_norm
from src.tools import TOOL_SPECS, ToolRegistry


def tool_call(call_id, name, arguments):
    return SimpleNamespace(
        id=call_id,
        type="function",
        function=SimpleNamespace(name=name, arguments=json.dumps(arguments, ensure_ascii=False)),
    )


def reply(content=None, tool_calls=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def final(**fields):
    return reply(content=json.dumps({"summary": "ok", **fields}, ensure_ascii=False))


class ScriptedClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.sent = []

    def chat(self, messages, tools=None):
        self.sent.append({"messages": [dict(m) for m in messages], "tools": tools})
        if not self.responses:
            raise AssertionError("модель вызвана больше раз, чем ожидалось")
        item = self.responses.pop(0)
        if isinstance(item, Exception):  # так имитируется ошибка провайдера
            raise item
        return item


def tool_messages(client, call_index):
    return [m for m in client.sent[call_index]["messages"] if m["role"] == "tool"]


# --- описание инструментов для модели ---

def test_модели_доступны_инструменты_со_схемами():
    # с недели 14 инструментов три: добавился build_protocol
    names = [spec["function"]["name"] for spec in TOOL_SPECS]
    assert names == ["search_methods", "check_age_norm", "build_protocol"]
    area = TOOL_SPECS[0]["function"]["parameters"]["properties"]["area"]
    assert "articulation" in area["enum"]
    assert TOOL_SPECS[0]["function"]["parameters"]["additionalProperties"] is False


# --- проверка аргументов и ошибки инструментов ---

def test_неверные_аргументы_не_ломают_агента_а_возвращаются_модели():
    result = ToolRegistry().execute("search_methods", json.dumps({"age_months": 400, "area": "GFTA"}))
    assert "error" in result
    assert "age_months" in result["error"]


def test_лишние_и_сломанные_аргументы_отклоняются():
    registry = ToolRegistry()
    assert "error" in registry.execute("search_methods", '{"age_months": 50, "area": "articulation", "x": 1}')
    assert "error" in registry.execute("search_methods", "{не json")
    assert "error" in registry.execute("delete_everything", "{}")


def test_недоступная_база_даёт_ошибку_инструмента(tmp_path):
    registry = ToolRegistry(method_db=MethodDatabase(tmp_path / "нет.json"))
    result = registry.execute("search_methods", json.dumps({"age_months": 50, "area": "articulation"}))
    assert result["error"].startswith("Источник данных недоступен")


# --- check_age_norm ---

def test_норма_словаря_считается_кодом_а_не_моделью():
    result = check_age_norm(60, "active_vocabulary", 1200)
    assert result["expected"] == 2500
    assert result["percent_of_expected"] == 48
    assert result["level"] == "значительно ниже ожидаемого"


def test_норма_интерполируется_между_точками():
    # между 48 мес. (1926) и 60 мес. (2500): 54 мес. -> 2213
    assert check_age_norm(54, "active_vocabulary", 2213)["expected"] == 2213


def test_нет_норм_для_возраста_это_ответ_а_не_ошибка():
    result = check_age_norm(90, "active_vocabulary", 3000)
    assert result["available"] is False


def test_повреждённые_нормы_отклоняются(tmp_path):
    broken = tmp_path / "norms.json"
    broken.write_text('{"measures": {"active_vocabulary": {"points": [{"age_months": 12, "expected": 9}]}}}',
                      encoding="utf-8")
    result = ToolRegistry(norm_db=NormDatabase(broken)).execute(
        "check_age_norm", json.dumps({"age_months": 30, "measure": "active_vocabulary", "score": 100})
    )
    assert "error" in result


# --- цикл агента: выбор инструментов моделью ---

def test_модель_вызывает_search_methods_и_ответ_строится_на_результате():
    client = ScriptedClient(
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 50, "area": "articulation"})]),
        final(methods=["filicheva_chirkina_onr"], recommended_areas=["звукопроизношение"]),
    )
    agent = Agent(client=client)
    advice = agent.run("Мальчик 4 года 2 месяца, не произносит Р и Л")

    assert advice.methods == ["filicheva_chirkina_onr"]
    assert agent.last_state.tool_calls == [
        {"name": "search_methods", "arguments": '{"age_months": 50, "area": "articulation"}', "ok": True}
    ]
    # результат инструмента действительно ушёл модели во втором запросе
    sent = tool_messages(client, 1)
    assert sent[0]["tool_call_id"] == "c1"
    assert "filicheva_chirkina_onr" in sent[0]["content"]
    # и модели в каждом запросе предлагались все инструменты
    assert [t["function"]["name"] for t in client.sent[0]["tools"]] == [
        "search_methods", "check_age_norm", "build_protocol"
    ]


def test_модель_вызывает_check_age_norm_для_вопроса_о_норме():
    client = ScriptedClient(
        reply(tool_calls=[tool_call("n1", "check_age_norm",
                                    {"age_months": 60, "measure": "active_vocabulary", "score": 1200})]),
        final(),
    )
    agent = Agent(client=client)
    agent.run("Девочка 5 лет, активный словарь 1200 слов, это норма?")
    assert agent.last_state.tool_calls[0]["name"] == "check_age_norm"
    assert '"percent_of_expected": 48' in tool_messages(client, 1)[0]["content"]


def test_общий_вопрос_без_инструментов():
    client = ScriptedClient(final(summary="ТНР — тяжёлые нарушения речи ..."))
    agent = Agent(client=client)
    advice = agent.run("Что такое ТНР?")
    assert advice.summary.startswith("ТНР")
    assert agent.last_state.tool_calls == []
    assert len(client.sent) == 1


def test_выдуманная_методика_не_проходит_в_ответ():
    client = ScriptedClient(
        final(methods=["GFTA-2"]),  # модель назвала методику «из памяти»
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 50, "area": "articulation"})]),
        final(methods=["nishcheva_speech_card"]),
    )
    agent = Agent(client=client)
    advice = agent.run("Мальчик 4 года 2 месяца, нет Р")
    assert advice.methods == ["nishcheva_speech_card"]
    correction = client.sent[1]["messages"][-1]["content"]
    assert "GFTA-2" in correction


def test_ошибка_инструмента_передаётся_модели_и_агент_не_падает(tmp_path):
    registry = ToolRegistry(method_db=MethodDatabase(tmp_path / "нет.json"))
    client = ScriptedClient(
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 50, "area": "articulation"})]),
        final(summary="База методик сейчас недоступна, подобрать методики не могу."),
    )
    agent = Agent(client=client, registry=registry)
    advice = agent.run("Мальчик 4 года 2 месяца, нет Р")
    assert advice.methods == []
    assert agent.last_state.tool_calls[0]["ok"] is False
    assert "Источник данных недоступен" in tool_messages(client, 1)[0]["content"]


def test_агент_останавливается_по_лимиту_шагов():
    looping = [
        reply(tool_calls=[tool_call(f"c{i}", "search_methods", {"age_months": 50, "area": "articulation"})])
        for i in range(20)
    ]
    agent = Agent(client=ScriptedClient(*looping))
    with pytest.raises(LLMError, match="лимит шагов"):
        agent.run("Мальчик 4 года 2 месяца, нет Р")

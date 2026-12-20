"""Тесты недели 17: возраст в аргументах инструментов берётся только из запроса.

Ограничение из оценки 18 декабря (E8): без возраста агент не должен подбирать
методики для угаданного возраста, а summary должен прямо просить указать возраст.
"""

import json

from src.agent import MISSING_AGE_NOTE, Agent
from src.evaluate import CASES, check
from src.schemas import AssessmentAdvice
from src.tools import AGE_MISSING_ERROR, ToolRegistry
from tests.test_week13 import ScriptedClient, final, reply, tool_call

CASE = {case.id: case for case in CASES}


def last_tool_result(client):
    """Что агент вернул модели на последний вызов инструмента."""
    tool_messages = [m for m in client.sent[-1]["messages"] if m["role"] == "tool"]
    return json.loads(tool_messages[-1]["content"])


def test_без_возраста_в_запросе_поиск_не_выполняется():
    client = ScriptedClient(
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 60, "area": "articulation"})]),
        final(missing_info=["возраст ребёнка"]),
    )
    agent = Agent(client=client)
    advice = agent.run("Ребёнок не произносит звук Р. Какие методики подойдут?")
    assert last_tool_result(client) == {"error": AGE_MISSING_ERROR}
    assert agent.last_state.tool_calls[0]["ok"] is False
    assert agent.registry.confirmed_method_ids == set()  # угаданный возраст ничего не подтвердил
    assert advice.methods == []


def test_возраст_в_аргументах_не_совпадает_с_запросом():
    client = ScriptedClient(
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 52, "area": "articulation"})]),
        reply(tool_calls=[tool_call("c2", "search_methods", {"age_months": 50, "area": "articulation"})]),
        final(methods=["smirnova_album_articulation"]),
    )
    agent = Agent(client=client)
    advice = agent.run("Мальчик 4 года 2 месяца, не произносит Р и Л")
    first = json.loads([m for m in client.sent[1]["messages"] if m["role"] == "tool"][0]["content"])
    assert "50" in first["error"] and "52" in first["error"]
    assert [c["ok"] for c in agent.last_state.tool_calls] == [False, True]
    assert advice.methods == ["smirnova_album_articulation"]


def test_совпадающий_возраст_проходит_во_все_инструменты():
    client = ScriptedClient(
        reply(tool_calls=[
            tool_call("n1", "check_age_norm", {"age_months": 60, "measure": "active_vocabulary", "score": 1200}),
            tool_call("s1", "search_methods", {"age_months": 60, "area": "vocabulary"}),
        ]),
        final(),
    )
    agent = Agent(client=client)
    agent.run("Девочка 5 лет, активный словарь 1200 слов")
    assert all(call["ok"] for call in agent.last_state.tool_calls)


def test_ошибка_возраста_записывается_в_журнал(tool_log_in_tmp):
    client = ScriptedClient(
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 60, "area": "articulation"})]),
        final(missing_info=["возраст"]),
    )
    Agent(client=client).run("Ребёнок не произносит Р")
    record = json.loads(tool_log_in_tmp.read_text(encoding="utf-8").splitlines()[-1])
    assert record["ok"] is False and record["error"] == AGE_MISSING_ERROR


def test_реестр_без_агента_возраст_не_сверяет():
    registry = ToolRegistry()
    result = registry.execute("search_methods", {"age_months": 50, "area": "articulation"})
    assert "methods" in result


def test_summary_просит_возраст_если_модель_написала_только_в_missing_info():
    client = ScriptedClient(final(summary="Нужно обследование артикуляции.", missing_info=["возраст ребёнка"]))
    advice = Agent(client=client).run("Ребёнок не произносит звук Р. Какие методики подойдут?")
    assert advice.summary == "Нужно обследование артикуляции. " + MISSING_AGE_NOTE


def test_summary_не_меняется_если_возраст_уже_упомянут_или_есть_в_запросе():
    client = ScriptedClient(final(summary="Укажите возраст ребёнка.", missing_info=["возраст"]))
    assert Agent(client=client).run("Ребёнок не произносит Р").summary == "Укажите возраст ребёнка."
    client = ScriptedClient(final(summary="Нужны данные.", missing_info=["возраст родителей"]))
    assert Agent(client=client).run("Мальчик 5 лет, не произносит Р").summary == "Нужны данные."


def test_определение_без_возраста_не_получает_лишнюю_приписку():
    client = ScriptedClient(final(summary="ТНР — тяжёлые нарушения речи."))
    assert Agent(client=client).run("Что такое ТНР?").summary == "ТНР — тяжёлые нарушения речи."


def test_проверка_E8_требует_возраст_именно_в_summary():
    # реальный ответ из оценки 18 декабря: прошёл только за счёт missing_info
    old = AssessmentAdvice(summary="Для оценки и коррекции проблемы с произношением звука Р необходимо "
                                   "провести логопедическое обследование в области артикуляции.",
                           missing_info=["Возраст ребёнка"])
    assert "в summary нет «возраст»" in check(CASE["E8"], old, [], protocol=None)
    old.summary += " " + MISSING_AGE_NOTE
    assert check(CASE["E8"], old, [], protocol=None) == []


# --- отказ инструмента на защите: база недоступна (найдено 21 декабря) ---

def test_пути_к_данным_берутся_из_окружения(tmp_path, monkeypatch):
    from src.config import Config
    from src.methods import MethodDatabase
    from src.norms import NormDatabase
    monkeypatch.setattr(Config, "methods_path", str(tmp_path / "m.json"))
    monkeypatch.setattr(Config, "norms_path", str(tmp_path / "n.json"))
    assert MethodDatabase().path == tmp_path / "m.json"
    assert NormDatabase().path == tmp_path / "n.json"
    assert MethodDatabase(tmp_path / "явный.json").path == tmp_path / "явный.json"


def test_без_переменных_используются_файлы_проекта(monkeypatch):
    from src.config import Config
    from src.methods import DEFAULT_PATH, MethodDatabase
    monkeypatch.setattr(Config, "methods_path", None)
    assert MethodDatabase().path == DEFAULT_PATH


def test_cli_показывает_ответ_агента_если_база_недоступна(tmp_path, monkeypatch, capsys):
    from src import cli
    from src.config import Config
    monkeypatch.setattr(Config, "methods_path", str(tmp_path / "нет.json"))
    client = ScriptedClient(
        reply(tool_calls=[tool_call("c1", "search_methods", {"age_months": 50, "area": "articulation"})]),
        final(summary="База методик недоступна, методики подобрать не удалось.",
              next_steps=["Повторить search_methods позже."]),
    )
    monkeypatch.setattr(cli, "Agent", lambda: Agent(client=client))
    monkeypatch.setattr("sys.argv", ["cli", "Мальчик 4 года 2 месяца, нет Р"])
    assert cli.main() == 0
    shown = capsys.readouterr().out
    assert "База методик недоступна, методики подобрать не удалось." in shown
    assert "Повторить поиск методик в базе позже." in shown
    assert "search_methods" in shown and "-> ошибка" in shown
    tool_message = [m for m in client.sent[-1]["messages"] if m["role"] == "tool"][0]
    assert "Источник данных недоступен" in json.loads(tool_message["content"])["error"]


def test_cli_без_ключа_api_даёт_понятное_сообщение(monkeypatch, capsys):
    from src import cli
    from src.config import Config
    monkeypatch.setattr(Config, "api_key", None)
    monkeypatch.setattr("sys.argv", ["cli", "Что такое ТНР?"])
    assert cli.main() == 1
    assert "Ошибка настройки: LLM_API_KEY не задан" in capsys.readouterr().out


# --- протокол просили, но не собрали (финальный прогон 21 декабря, E3) ---

from src.agent import PROTOCOL_HINT  # noqa: E402

E3_REQUEST = "Девочка 5 лет, активный словарь 1200 слов. Это норма? Составь протокол обследования."
NORM = tool_call("n1", "check_age_norm", {"age_months": 60, "measure": "active_vocabulary", "score": 1200})
SEARCH = tool_call("s1", "search_methods", {"age_months": 60, "area": "vocabulary"})
PROTOCOL = tool_call("p1", "build_protocol", {"age_months": 60, "concerns": ["бедный словарь"],
                                              "method_ids": ["strebeleva_diagnostics"]})


def hints_sent(client):
    return [m for m in client.sent[-1]["messages"] if m["role"] == "user" and m["content"] == PROTOCOL_HINT]


def test_пропущенный_протокол_модель_получает_напоминание_и_собирает_его():
    client = ScriptedClient(
        reply(tool_calls=[NORM, SEARCH]),
        final(summary="Словарь 48% от нормы.", methods=["strebeleva_diagnostics"]),  # как в прогоне 21 декабря
        reply(tool_calls=[PROTOCOL]),
        final(summary="Словарь 48% от нормы, протокол собран.", methods=["strebeleva_diagnostics"]),
    )
    agent = Agent(client=client)
    advice = agent.run(E3_REQUEST)
    assert len(hints_sent(client)) == 1
    assert [c["name"] for c in agent.last_state.tool_calls] == ["check_age_norm", "search_methods", "build_protocol"]
    assert agent.registry.last_protocol is not None
    assert advice.summary == "Словарь 48% от нормы, протокол собран."


def test_напоминание_о_протоколе_отправляется_только_один_раз():
    client = ScriptedClient(
        reply(tool_calls=[SEARCH]),
        final(summary="Методики найдены.", methods=["strebeleva_diagnostics"]),
        final(summary="Протокол собрать не удалось.", methods=["strebeleva_diagnostics"]),
    )
    agent = Agent(client=client)
    advice = agent.run(E3_REQUEST)
    assert len(hints_sent(client)) == 1
    assert advice.summary == "Протокол собрать не удалось."
    assert agent.registry.last_protocol is None


def test_без_просьбы_о_протоколе_напоминания_нет():
    client = ScriptedClient(reply(tool_calls=[SEARCH]), final(methods=["strebeleva_diagnostics"]))
    Agent(client=client).run("Девочка 5 лет, бедный словарь")
    assert hints_sent(client) == []
    assert len(client.sent) == 2


def test_без_найденных_методик_напоминания_нет():
    # «Что такое протокол?» или запрос без возраста: собирать протокол не из чего
    client = ScriptedClient(final(summary="Протокол обследования — документ специалиста."))
    Agent(client=client).run("Что такое протокол обследования?")
    assert len(client.sent) == 1

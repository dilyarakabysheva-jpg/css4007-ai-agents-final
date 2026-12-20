import logging
import sys

from pydantic import ValidationError

from .agent import AgeOutOfRangeError, Agent, MissingDataError
from .config import Config
from .llm import LLMError
from .methods import MethodDatabase, MethodDatabaseError, search_methods
from .presentation import humanize
from .protocol import format_age
from .schemas import AREA_NAMES_RU

DISCLAIMER = "Это не диагноз. Решение принимает специалист."


def run_advice(request):
    """Неделя 13: модель сама решает, вызывать ли search_methods и check_age_norm."""
    agent = Agent()
    advice = agent.run(request)
    state = agent.last_state

    db = MethodDatabase()
    print(humanize(advice.summary, db))
    if advice.recommended_areas:
        print("\nНаправления обследования:")
        for area in advice.recommended_areas:
            print(f"  - {AREA_NAMES_RU.get(area, area)}")
    if advice.methods:
        # Названия берутся из базы по id, а не из текста модели.
        print("\nМетодики из базы:")
        for method_id in advice.methods:
            method = db.get(method_id)
            if method:
                print(f"  - {method.authors}. «{method.title}»")
    if advice.next_steps:
        print("\nСледующие шаги:")
        for step in advice.next_steps:
            print(f"  - {humanize(step, db)}")
    if advice.missing_info:
        print("\nНе хватает данных:")
        for item in advice.missing_info:
            print(f"  - {humanize(item, db)}")

    if agent.registry.last_protocol:
        print("\n" + "=" * 60)
        print(agent.registry.last_protocol)
        print("=" * 60)

    print("\nВызовы инструментов:")
    if not state.tool_calls:
        print("  нет (модель ответила без инструментов)")
    for call in state.tool_calls:
        status = "ok" if call["ok"] else "ошибка"
        print(f"  - {call['name']}({call['arguments']}) -> {status}")
    if state.tool_calls:
        print(f"Журнал: {agent.registry.log_path} (run_id={agent.registry.run_id})")


def run_profile(request):
    """Неделя 12: профиль ребёнка + методики из локальной базы.

    Порядок вызовов здесь пока фиксированный. На неделе 13 search_methods
    станет инструментом, и решать, когда его вызывать, будет модель.
    """
    profile = Agent().extract_profile(request)
    print(f"Возраст: {format_age(profile.age_months)}")
    print("Жалобы: " + "; ".join(profile.concerns))
    if not profile.areas:
        print("\nМодель не определила направления обследования. Уточните описание.")
        return
    db = MethodDatabase()
    for area in profile.areas:
        print(f"\n{AREA_NAMES_RU[area].capitalize()}:")
        methods = search_methods(profile.age_months, area, db=db)
        if not methods:
            print("  В базе нет методики для этого возраста и направления.")
        for method in methods:
            print(f"  - {method.authors}. «{method.title}» — {method.checks}")


def main():
    # По умолчанию только предупреждения; подробный ход работы: LOG_LEVEL=INFO
    logging.basicConfig(level=getattr(logging, Config.log_level, logging.WARNING),
                        format="%(levelname)s %(message)s")
    args = sys.argv[1:]
    profile_mode = bool(args) and args[0] == "--profile"
    if profile_mode:
        args = args[1:]
    request = " ".join(args)
    if not request.strip():
        print("Опиши ребёнка и запрос. Примеры:")
        print('  python -m src.cli "мальчик 4 года 2 месяца, не произносит Р и Л"')
        print('  python -m src.cli --profile "мальчик 4 года 2 месяца, не произносит Р и Л"')
        return 1
    try:
        if profile_mode:
            run_profile(request)
        else:
            run_advice(request)
    except AgeOutOfRangeError as error:
        print(f"{error}.")
        return 1
    except MissingDataError as error:
        print(f"{error}. Дополните описание и повторите запрос.")
        return 1
    except MethodDatabaseError as error:
        print(f"База методик недоступна: {error}")
        return 1
    except LLMError as error:
        print(f"Ошибка: {error}")
        return 1
    except RuntimeError as error:  # нет ключа API (Config.validate): сообщение вместо трассировки
        print(f"Ошибка настройки: {error}")
        return 1
    except (ValidationError, ValueError) as error:
        print(f"Данные не прошли валидацию: {error}")
        return 1
    print(f"\n{DISCLAIMER}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Инструменты, которые модель может вызвать сама (неделя 13).

Модель видит только JSON-схемы из TOOL_SPECS. Какой инструмент вызвать
и вызывать ли вообще, решает модель: здесь нет ни одного if по тексту запроса.
ToolRegistry.execute никогда не бросает исключение наружу: любая ошибка
превращается в {"error": ...}, который возвращается модели, чтобы она
честно сообщила о ней, а не придумала результат.
"""

import json
import logging

from pydantic import ValidationError

from .methods import MethodDatabase, MethodDatabaseError, search_methods
from .norms import NormDatabase, NormDatabaseError, check_age_norm
from .schemas import MethodQuery, NormQuery

logger = logging.getLogger(__name__)


def _parameters(model):
    """JSON-схема аргументов из pydantic-модели, без служебных title."""
    schema = model.model_json_schema()
    schema.pop("title", None)
    schema.pop("description", None)
    for prop in schema.get("properties", {}).values():
        prop.pop("title", None)
        if "const" in prop:  # одно значение Literal -> enum, его понимают все провайдеры
            prop["enum"] = [prop.pop("const")]
    return schema


TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "search_methods",
            "description": (
                "Ищет методики логопедического обследования в локальной базе по возрасту ребёнка "
                "в месяцах и направлению обследования. Вызывай для КАЖДОГО направления, по которому "
                "хочешь назвать методики. Называть можно только методики из результата этого инструмента."
            ),
            "parameters": _parameters(MethodQuery),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_age_norm",
            "description": (
                "Сравнивает числовой результат ребёнка с возрастной нормой. Сейчас доступен показатель "
                "active_vocabulary — объём активного словаря в словах. Вызывай, когда в запросе есть "
                "конкретное число и вопрос, соответствует ли оно возрасту."
            ),
            "parameters": _parameters(NormQuery),
        },
    },
]


class ToolRegistry:
    def __init__(self, method_db=None, norm_db=None):
        self.method_db = method_db or MethodDatabase()
        self.norm_db = norm_db or NormDatabase()
        self._handlers = {
            "search_methods": self._search_methods,
            "check_age_norm": self._check_age_norm,
        }

    @property
    def specs(self):
        return TOOL_SPECS

    def execute(self, name, arguments):
        """Выполняет вызов модели. arguments — JSON-строка, как её прислала модель."""
        handler = self._handlers.get(name)
        if handler is None:
            result = {"error": f"Неизвестный инструмент: {name}"}
        else:
            try:
                args = json.loads(arguments) if isinstance(arguments, str) else dict(arguments or {})
                if not isinstance(args, dict):
                    raise ValueError("аргументы должны быть JSON-объектом")
                result = handler(args)
            except (json.JSONDecodeError, ValueError, TypeError) as error:
                result = {"error": f"Неверные аргументы для {name}: {_short(error)}"}
            except (MethodDatabaseError, NormDatabaseError) as error:
                result = {"error": f"Источник данных недоступен: {error}"}
        logger.info("tool %s(%s) -> %s", name, arguments, "error" if "error" in result else "ok")
        return result

    def _search_methods(self, args):
        query = MethodQuery.model_validate(args)
        found = search_methods(query.age_months, query.area, db=self.method_db)
        if not found:
            return {
                "methods": [],
                "message": "В базе нет методики для этого возраста и направления.",
            }
        return {
            "methods": [
                {
                    "id": m.id,
                    "title": m.title,
                    "authors": m.authors,
                    "age_months": f"{m.age_min_months}-{m.age_max_months}",
                    "checks": m.checks,
                }
                for m in found
            ]
        }

    def _check_age_norm(self, args):
        query = NormQuery.model_validate(args)
        return check_age_norm(query.age_months, query.measure, query.score, db=self.norm_db)


def _short(error):
    """Короткий текст ошибки валидации для модели, без длинных трейсов pydantic."""
    if isinstance(error, ValidationError):
        return "; ".join(
            f"{'.'.join(str(p) for p in item['loc']) or 'arguments'}: {item['msg']}"
            for item in error.errors()
        )
    return str(error)

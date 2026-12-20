"""Инструменты, которые модель может вызвать сама.

Модель видит только JSON-схемы из TOOL_SPECS. Какой инструмент вызвать
и вызывать ли вообще, решает модель: здесь нет ни одного if по тексту запроса.
ToolRegistry.execute никогда не бросает исключение наружу: любая ошибка
превращается в {"error": ...}, который возвращается модели, чтобы она
честно сообщила о ней, а не придумала результат.

Неделя 14: третий инструмент build_protocol, контекст запуска
(какие методики подтверждены search_methods именно в этом запросе)
и журнал каждого вызова в logs/tool_calls.log.

Неделя 17: возраст в аргументах сверяется с возрастом из запроса специалиста
(src/age.py). Если в запросе возраста нет, инструмент с возрастом не выполняется:
модель не может подобрать методики для угаданного возраста.
"""

import json
import logging
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from .config import Config
from .methods import MethodDatabase, MethodDatabaseError, search_methods
from .norms import NormDatabase, NormDatabaseError, check_age_norm
from .protocol import build_protocol_text
from .schemas import MethodQuery, NormQuery, ProtocolRequest

logger = logging.getLogger(__name__)

MAX_LOGGED_ARGUMENTS = 2000

AGE_NOT_CHECKED = object()  # реестр без запроса: возраст не с чем сверять
AGE_MISSING_ERROR = (
    "В запросе специалиста нет возраста ребёнка. Не угадывай возраст: "
    "напиши в missing_info, что нужен возраст, и попроси его указать."
)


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
    {
        "type": "function",
        "function": {
            "name": "build_protocol",
            "description": (
                "Собирает черновик протокола обследования для специалиста. Вызывай, только когда "
                "специалист просит протокол, бланк или план обследования, и только ПОСЛЕ search_methods: "
                "method_ids — это id из результатов search_methods в этом разговоре. "
                "Результаты check_age_norm для этого возраста попадут в протокол сами."
            ),
            "parameters": _parameters(ProtocolRequest),
        },
    },
]


class ToolRegistry:
    def __init__(self, method_db=None, norm_db=None, log_path=None):
        self.method_db = method_db or MethodDatabase()
        self.norm_db = norm_db or NormDatabase()
        self.log_path = Path(log_path) if log_path else Path(Config.tool_log_path)
        self._handlers = {
            "search_methods": self._search_methods,
            "check_age_norm": self._check_age_norm,
            "build_protocol": self._build_protocol,
        }
        self.start_run()

    @property
    def specs(self):
        return TOOL_SPECS

    def start_run(self, run_id=None, request_age=AGE_NOT_CHECKED):
        """Сбрасывает контекст: подтверждённые методики не переносятся между запросами.

        request_age — возраст в месяцах, найденный в тексте запроса, или None, если
        возраста в запросе нет. По умолчанию (AGE_NOT_CHECKED) возраст не сверяется:
        так реестр можно использовать отдельно от агента.
        """
        self.run_id = run_id or uuid.uuid4().hex[:8]
        self.request_age = request_age
        self.confirmed_method_ids = set()
        self.norm_results = []
        self.last_protocol = None

    def execute(self, name, arguments, step=None):
        """Выполняет вызов модели. arguments — JSON-строка, как её прислала модель."""
        started = time.monotonic()
        handler = self._handlers.get(name)
        if handler is None:
            result = {"error": f"Неизвестный инструмент: {name}"}
        else:
            try:
                args = json.loads(arguments) if isinstance(arguments, str) else dict(arguments or {})
                if not isinstance(args, dict):
                    raise ValueError("аргументы должны быть JSON-объектом")
                result = self._check_age(args) or handler(args)
            except (json.JSONDecodeError, ValueError, TypeError) as error:
                result = {"error": f"Неверные аргументы для {name}: {_short(error)}"}
            except (MethodDatabaseError, NormDatabaseError) as error:
                result = {"error": f"Источник данных недоступен: {error}"}
            except Exception as error:  # noqa: BLE001 — ошибка в коде инструмента не должна ронять агента
                logger.exception("инструмент %s упал", name)
                result = {"error": f"Внутренняя ошибка инструмента {name}: {type(error).__name__}"}
        duration_ms = round((time.monotonic() - started) * 1000)
        self._write_log(name, arguments, result, step, duration_ms)
        return result

    def _check_age(self, args):
        """Возраст в аргументах должен прийти из запроса, а не из догадки модели.

        Возвращает {"error": ...} или None, если всё в порядке.
        """
        if self.request_age is AGE_NOT_CHECKED or "age_months" not in args:
            return None
        if self.request_age is None:
            return {"error": AGE_MISSING_ERROR}
        if args["age_months"] != self.request_age:
            return {
                "error": (
                    f"В запросе возраст {self.request_age} мес., а в аргументах {args['age_months']}. "
                    f"Используй age_months={self.request_age}."
                )
            }
        return None

    # --- инструменты ---

    def _search_methods(self, args):
        query = MethodQuery.model_validate(args)
        found = search_methods(query.age_months, query.area, db=self.method_db)
        self.confirmed_method_ids.update(m.id for m in found)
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
        result = check_age_norm(query.age_months, query.measure, query.score, db=self.norm_db)
        if result.get("available"):
            self.norm_results.append(result)
        return result

    def _build_protocol(self, args):
        request = ProtocolRequest.model_validate(args)

        unknown = [i for i in request.method_ids if self.method_db.get(i) is None]
        if unknown:
            return {"error": "В базе нет методик с такими id: " + ", ".join(unknown)}

        unconfirmed = [i for i in request.method_ids if i not in self.confirmed_method_ids]
        if unconfirmed:
            return {
                "error": (
                    "Эти методики не подтверждены search_methods в этом запросе: "
                    + ", ".join(unconfirmed)
                    + ". Сначала вызови search_methods."
                )
            }

        methods = [self.method_db.get(i) for i in request.method_ids]
        wrong_age = [m.id for m in methods if not m.fits_age(request.age_months)]
        if wrong_age:
            return {"error": "Методики не подходят по возрасту: " + ", ".join(wrong_age)}

        norms = [n for n in self.norm_results if n["age_months"] == request.age_months]
        text = build_protocol_text(request.age_months, request.concerns, methods, norms)
        self.last_protocol = text
        return {"protocol": text, "method_ids": request.method_ids}

    # --- журнал ---

    def _write_log(self, name, arguments, result, step, duration_ms):
        raw = arguments if isinstance(arguments, str) else json.dumps(arguments, ensure_ascii=False)
        record = {
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "run_id": self.run_id,
            "step": step,
            "tool": name,
            "arguments": raw[:MAX_LOGGED_ARGUMENTS],
            "ok": "error" not in result,
            "error": result.get("error"),
            "duration_ms": duration_ms,
        }
        logger.info("tool %s(%s) -> %s", name, record["arguments"], "ok" if record["ok"] else "error")
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as log:
                log.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as error:
            # журнал не должен ломать ответ специалисту
            logger.warning("не удалось записать журнал инструментов %s: %s", self.log_path, error)


def _short(error):
    """Короткий текст ошибки валидации для модели, без длинных трейсов pydantic."""
    if isinstance(error, ValidationError):
        return "; ".join(
            f"{'.'.join(str(p) for p in item['loc']) or 'arguments'}: {item['msg']}"
            for item in error.errors()
        )
    return str(error)

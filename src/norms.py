"""Возрастные нормы и сравнение с ними результата ребёнка.

Сравнение с нормой — арифметика, поэтому её делает код, а не модель.
Модель только решает, когда вызвать check_age_norm, и пересказывает результат.
"""

import json
import logging
from pathlib import Path

from .config import Config
from .schemas import NormQuery

logger = logging.getLogger(__name__)

DEFAULT_PATH = Path(__file__).parent / "data" / "norms.json"

# Пороги — эвристика проекта для скрининга, а не клинический критерий.
WITHIN_RATIO = 0.85
FAR_BELOW_RATIO = 0.6


class NormDatabaseError(Exception):
    """Файл норм недоступен или повреждён."""


class NormDatabase:
    def __init__(self, path=None):
        # явный путь (тесты) > переменная окружения > файл проекта
        self.path = Path(path or Config.norms_path or DEFAULT_PATH)
        self._data = None

    def load(self):
        if self._data is not None:
            return self._data
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise NormDatabaseError(f"Файл норм не найден: {self.path}") from error
        except json.JSONDecodeError as error:
            raise NormDatabaseError(f"Файл норм повреждён: {self.path}") from error
        measures = raw.get("measures") if isinstance(raw, dict) else None
        if not isinstance(measures, dict) or not measures:
            raise NormDatabaseError("В файле норм нет раздела measures")
        for name, measure in measures.items():
            points = measure.get("points") or []
            ages = [p.get("age_months") for p in points]
            if len(points) < 2 or ages != sorted(ages) or len(set(ages)) != len(ages):
                raise NormDatabaseError(f"Нормы {name}: нужны минимум 2 точки по возрастанию возраста")
        self._data = raw
        return raw


def expected_value(points, age_months):
    """Линейная интерполяция между соседними возрастными точками."""
    for left, right in zip(points, points[1:]):
        if left["age_months"] <= age_months <= right["age_months"]:
            span = right["age_months"] - left["age_months"]
            share = (age_months - left["age_months"]) / span
            return round(left["expected"] + share * (right["expected"] - left["expected"]))
    return None


def check_age_norm(age_months, measure, score, db=None):
    """Сравнивает результат ребёнка с возрастной нормой.

    Неверные аргументы -> ValidationError. Возраст вне таблицы норм ->
    результат с available=False: это честное «норм нет», а не ошибка.
    """
    query = NormQuery(age_months=age_months, measure=measure, score=score)
    data = (db or NormDatabase()).load()
    measure_data = data["measures"].get(query.measure)
    if measure_data is None:
        return {"available": False, "message": f"В базе нет норм для показателя {query.measure}"}

    points = measure_data["points"]
    expected = expected_value(points, query.age_months)
    if expected is None:
        low, high = points[0]["age_months"], points[-1]["age_months"]
        return {
            "available": False,
            "message": f"Нормы есть только для возраста {low}–{high} мес., ребёнку {query.age_months} мес.",
        }

    ratio = query.score / expected if expected else 0.0
    if ratio >= WITHIN_RATIO:
        level = "в пределах ожидаемого или выше"
    elif ratio >= FAR_BELOW_RATIO:
        level = "ниже ожидаемого"
    else:
        level = "значительно ниже ожидаемого"

    result = {
        "available": True,
        "measure": query.measure,
        "description": measure_data["description"],
        "age_months": query.age_months,
        "score": query.score,
        "expected": expected,
        "unit": measure_data["unit"],
        "percent_of_expected": round(ratio * 100),
        "level": level,
        "source": measure_data["source"],
        "note": "Ориентировочные значения для скрининга, не диагностический критерий.",
    }
    logger.info("check_age_norm(%s, %s, %s) -> %s%%", query.age_months, query.measure, query.score, result["percent_of_expected"])
    return result

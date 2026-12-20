"""Как ответ агента показывается специалисту (неделя 16).

В живых запусках 12 декабря модель писала в «Следующих шагах» внутренние
названия: id методик («smirnova_album_articulation») и имена инструментов
(«инструмент check_age_norm»). Логопеду они ничего не говорят. Здесь они
заменяются понятными словами перед выводом. Это делает код, а не промпт,
поэтому замена срабатывает всегда.
"""

import re

from .methods import MethodDatabaseError

TOOL_NAMES_RU = {
    "search_methods": "поиск методик в базе",
    "check_age_norm": "сравнение с возрастной нормой",
    "build_protocol": "составление протокола обследования",
}

_TOOL_WORD = re.compile(r"\b(?:инструмент[а-я]*|функци[а-я]*|tool)\s+(?=(?:search_methods|check_age_norm|build_protocol)\b)",
                        re.IGNORECASE)


def humanize(text, method_db):
    """Убирает технические названия из текста для специалиста.

    Пометка в скобках вроде «(smirnova_album_articulation)» или «(инструмент check_age_norm)»
    удаляется целиком: рядом обычно уже написано то же самое по-русски.
    Оставшиеся id методик заменяются авторами, имена инструментов — русскими названиями.
    """
    if not text:
        return text
    try:
        methods = method_db.load()
    except MethodDatabaseError:
        # база недоступна: агент уже сообщил об этом в ответе, его нельзя терять.
        # Без базы нечего заменять, кроме имён инструментов.
        methods = []
    ids = [m.id for m in methods]
    technical = "|".join(re.escape(name) for name in [*TOOL_NAMES_RU, *ids])
    result = re.sub(
        rf"\s*\(\s*(?:см\.\s*)?(?:инструмент[а-я]*\s+)?(?:{technical})(?:\s*,\s*(?:{technical}))*\s*\)",
        "",
        text,
    )
    result = _TOOL_WORD.sub("", result)
    for name, label in TOOL_NAMES_RU.items():
        result = re.sub(rf"\b{name}\b", label, result)
    for method in methods:
        result = re.sub(rf"\b{re.escape(method.id)}\b", method.authors, result)
    return re.sub(r"\s+([.,;:])", r"\1", result).strip()

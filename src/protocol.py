"""Текст черновика протокола обследования.

Протокол собирается только из записей базы методик и результатов
check_age_norm. Модель передаёт лишь id методик и жалобы, поэтому
придумать в протоколе методику или цифру нормы она не может.
"""

from .schemas import AREA_NAMES_RU

DISCLAIMER = "Черновик для специалиста. Это не диагноз: заключение делает логопед по результатам обследования."
BLANK = "_" * 40


def format_age(months):
    return f"{months // 12} г. {months % 12} мес. ({months} мес.)"


def build_protocol_text(age_months, concerns, methods, norms):
    lines = [
        "ПРОТОКОЛ ЛОГОПЕДИЧЕСКОГО ОБСЛЕДОВАНИЯ (черновик)",
        "",
        "Дата обследования: ____________   Специалист: ____________________",
        f"Возраст ребёнка: {format_age(age_months)}",
        "Жалобы и наблюдения: " + "; ".join(concerns),
    ]

    if norms:
        lines += ["", "Сравнение с возрастной нормой:"]
        for norm in norms:
            lines.append(
                f"  - {norm['description']}: {norm['score']} {norm['unit']}, "
                f"{norm['percent_of_expected']}% от ожидаемого ({norm['expected']}) — {norm['level']}. "
                f"Источник: {norm['source']}."
            )

    lines += ["", "Методики обследования:"]
    for number, method in enumerate(methods, start=1):
        areas = ", ".join(AREA_NAMES_RU[a] for a in method.areas)
        lines += [
            f"{number}. {method.authors}. «{method.title}»",
            f"   Направления: {areas}",
            f"   Что проверяется: {method.checks}",
            f"   Результаты: {BLANK}",
        ]

    lines += [
        "",
        f"Заключение специалиста: {BLANK}",
        "",
        DISCLAIMER,
    ]
    return "\n".join(lines)

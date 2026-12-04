from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# Направления обследования. Английские коды, потому что на неделе 13
# они станут значениями enum в JSON-схеме инструмента search_methods.
Area = Literal[
    "articulation",        # звукопроизношение
    "phonemic",            # фонематическое восприятие
    "syllable_structure",  # слоговая структура слова
    "vocabulary",          # словарь
    "grammar",             # грамматический строй
    "coherent_speech",     # связная речь
    "literacy",            # письмо и чтение
]

AREA_NAMES_RU = {
    "articulation": "звукопроизношение",
    "phonemic": "фонематическое восприятие",
    "syllable_structure": "слоговая структура слова",
    "vocabulary": "словарь",
    "grammar": "грамматический строй речи",
    "coherent_speech": "связная речь",
    "literacy": "письмо и чтение",
}

MIN_AGE_MONTHS = 12
MAX_AGE_MONTHS = 96


class ChildProfile(BaseModel):
    """Данные ребёнка. Возраст ограничен дошкольным и младшим школьным возрастом."""

    age_months: int = Field(ge=MIN_AGE_MONTHS, le=MAX_AGE_MONTHS)
    concerns: list[str] = Field(min_length=1)
    areas: list[Area] = Field(default_factory=list)

    @field_validator("concerns")
    @classmethod
    def clean(cls, value):
        items = [item.strip() for item in value if item.strip()]
        if not items:
            raise ValueError("concerns не может быть пустым")
        return items

    @field_validator("areas")
    @classmethod
    def unique_areas(cls, value):
        return list(dict.fromkeys(value))


class ProfileExtraction(BaseModel):
    """Сырой результат извлечения из свободного текста.

    Поля могут быть пустыми: модель не должна придумывать возраст,
    если его нет в описании. Полноту проверяет to_profile().
    """

    age_months: int | None = None
    concerns: list[str] = Field(default_factory=list)
    areas: list[Area] = Field(default_factory=list)

    def missing_fields(self):
        missing = []
        if self.age_months is None:
            missing.append("возраст ребёнка")
        if not [c for c in self.concerns if c.strip()]:
            missing.append("жалобы или наблюдаемые трудности")
        return missing


class Method(BaseModel):
    """Одна методика из локальной базы src/data/methods.json."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    authors: str = Field(min_length=1)
    age_min_months: int = Field(ge=0)
    age_max_months: int = Field(ge=0)
    areas: list[Area] = Field(min_length=1)
    checks: str = Field(min_length=1)

    @model_validator(mode="after")
    def age_range_is_ordered(self):
        if self.age_min_months > self.age_max_months:
            raise ValueError(f"{self.id}: age_min_months больше age_max_months")
        return self

    def fits_age(self, age_months):
        return self.age_min_months <= age_months <= self.age_max_months


class MethodQuery(BaseModel):
    """Аргументы search_methods. Лишние поля от модели запрещены."""

    model_config = ConfigDict(extra="forbid")

    age_months: int = Field(ge=MIN_AGE_MONTHS, le=MAX_AGE_MONTHS)
    area: Area


Measure = Literal["active_vocabulary"]


class NormQuery(BaseModel):
    """Аргументы check_age_norm. Лишние поля от модели запрещены."""

    model_config = ConfigDict(extra="forbid")

    age_months: int = Field(ge=MIN_AGE_MONTHS, le=MAX_AGE_MONTHS)
    measure: Measure
    score: int = Field(ge=0, le=20000)


class ProtocolRequest(BaseModel):
    """Аргументы build_protocol. Методики передаются только по id."""

    model_config = ConfigDict(extra="forbid")

    age_months: int = Field(ge=MIN_AGE_MONTHS, le=MAX_AGE_MONTHS)
    concerns: list[str] = Field(min_length=1, max_length=10)
    method_ids: list[str] = Field(min_length=1, max_length=10)

    @field_validator("concerns", "method_ids")
    @classmethod
    def clean_items(cls, value):
        items = list(dict.fromkeys(item.strip() for item in value if item.strip()))
        if not items:
            raise ValueError("список не может быть пустым")
        return items


class AssessmentAdvice(BaseModel):
    """Итоговый ответ агента в строгой форме.

    С недели 13 списки могут быть пустыми: на общий вопрос («Что такое ТНР?»)
    агент отвечает без направлений и методик. methods — это id методик,
    и каждый из них должен прийти из вызова search_methods в этом же запуске.
    """

    summary: str = Field(min_length=1)
    recommended_areas: list[str] = Field(default_factory=list)
    methods: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)

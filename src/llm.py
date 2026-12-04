import logging

from openai import APIConnectionError, APIError, BadRequestError, OpenAI, RateLimitError

from .config import Config

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """Ошибка работы с моделью, понятная пользователю."""


class ToolCallRejected(LLMError):
    """Провайдер отклонил вызов инструмента, которого нет в списке.

    Так ведёт себя gpt-oss на Groq: итоговый JSON модель иногда оформляет как вызов
    несуществующего инструмента «JSON», и Groq отвечает 400 tool_use_failed.
    failed_generation — то, что модель пыталась отправить; агент может это использовать.
    """

    def __init__(self, message, failed_generation=None):
        super().__init__(message)
        self.failed_generation = failed_generation


def tool_failure_details(body):
    """Достаёт (code, failed_generation) из тела ошибки Groq в любом из двух видов."""
    if not isinstance(body, dict):
        return None, None
    inner = body.get("error") if isinstance(body.get("error"), dict) else body
    return inner.get("code"), inner.get("failed_generation")


class LLMClient:
    def __init__(self):
        Config.validate()
        self._client = OpenAI(api_key=Config.api_key, base_url=Config.base_url)

    def chat(self, messages, tools=None):
        payload = {
            "model": Config.model,
            "messages": messages,
            "temperature": 0.2,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        try:
            return self._client.chat.completions.create(**payload)
        except BadRequestError as error:
            code, failed_generation = tool_failure_details(getattr(error, "body", None))
            if code == "tool_use_failed" or "tool call validation failed" in str(error).lower():
                logger.warning("провайдер отклонил вызов инструмента: %s", error)
                raise ToolCallRejected("Модель вызвала несуществующий инструмент", failed_generation) from error
            raise LLMError(f"Ошибка API: {error}") from error
        except RateLimitError as error:
            raise LLMError("Лимит запросов исчерпан, попробуй позже") from error
        except APIConnectionError as error:
            raise LLMError("Нет связи с провайдером LLM") from error
        except APIError as error:
            raise LLMError(f"Ошибка API: {error}") from error
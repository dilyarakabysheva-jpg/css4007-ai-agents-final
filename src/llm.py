import logging
import time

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


class _Retryable(Exception):
    """Внутренний маркер: временный сбой, запрос стоит повторить."""

    def __init__(self, user_message, wait=None):
        super().__init__(user_message)
        self.user_message = user_message
        self.wait = wait  # сколько просит подождать провайдер (Retry-After), секунд


def retry_after_seconds(error):
    """Читает заголовок Retry-After из ответа 429. Groq присылает его при лимите токенов в минуту."""
    headers = getattr(getattr(error, "response", None), "headers", None) or {}
    value = headers.get("retry-after") or headers.get("Retry-After")
    try:
        return max(0.0, float(value)) if value is not None else None
    except (TypeError, ValueError):
        return None


def tool_failure_details(body):
    """Достаёт (code, failed_generation) из тела ошибки Groq в любом из двух видов."""
    if not isinstance(body, dict):
        return None, None
    inner = body.get("error") if isinstance(body.get("error"), dict) else body
    return inner.get("code"), inner.get("failed_generation")


class LLMClient:
    def __init__(self):
        Config.validate()
        # Встроенные скрытые повторы SDK выключены: повторяем сами, явно и с записью в лог.
        self._client = OpenAI(
            api_key=Config.api_key,
            base_url=Config.base_url,
            timeout=Config.llm_timeout,
            max_retries=0,
        )

    def chat(self, messages, tools=None):
        """Запрос к модели. Сбой связи и лимит запросов повторяются Config.llm_retries раз
        с растущей паузой; ошибки запроса (400) не повторяются: повтор их не исправит."""
        attempts = Config.llm_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                return self._chat_once(messages, tools)
            except _Retryable as error:
                if attempt == attempts:
                    raise LLMError(error.user_message) from error.__cause__
                pause = Config.llm_backoff * 2 ** (attempt - 1)
                if error.wait is not None:
                    # провайдер сам сказал, сколько ждать; больше llm_max_wait не ждём
                    pause = max(pause, min(error.wait, Config.llm_max_wait))
                logger.warning("%s, повтор %s из %s через %.1f с",
                               error.user_message, attempt, attempts - 1, pause)
                time.sleep(pause)

    def _chat_once(self, messages, tools):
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
            raise _Retryable(
                "Лимит запросов исчерпан, попробуй позже", wait=retry_after_seconds(error)
            ) from error
        except APIConnectionError as error:
            raise _Retryable("Нет связи с провайдером LLM") from error
        except APIError as error:
            raise LLMError(f"Ошибка API: {error}") from error
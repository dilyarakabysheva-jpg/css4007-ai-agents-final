import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    api_key = os.getenv("LLM_API_KEY")
    base_url = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    model = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
    max_steps = int(os.getenv("AGENT_MAX_STEPS", "8"))
    tool_log_path = os.getenv("TOOL_LOG_PATH", "logs/tool_calls.log")
    llm_timeout = float(os.getenv("LLM_TIMEOUT", "60"))
    llm_retries = int(os.getenv("LLM_RETRIES", "2"))
    llm_backoff = float(os.getenv("LLM_BACKOFF", "1.0"))
    llm_max_wait = float(os.getenv("LLM_MAX_WAIT", "30"))
    log_level = os.getenv("LOG_LEVEL", "WARNING").upper()
    # другие файлы данных: например, чтобы показать отказ инструмента на защите
    methods_path = os.getenv("METHODS_PATH")
    norms_path = os.getenv("NORMS_PATH")

    @classmethod
    def validate(cls):
        if not cls.api_key:
            raise RuntimeError("LLM_API_KEY не задан. Проверь файл .env")
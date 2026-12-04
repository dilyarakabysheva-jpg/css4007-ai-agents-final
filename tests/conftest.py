import pytest

from src.config import Config


@pytest.fixture(autouse=True)
def tool_log_in_tmp(tmp_path, monkeypatch):
    """Тесты пишут журнал инструментов во временную папку, а не в logs/ проекта."""
    path = tmp_path / "tool_calls.log"
    monkeypatch.setattr(Config, "tool_log_path", str(path))
    return path

import io
import json
from subprocess import CompletedProcess

import pytest

from app import opencode_runner
from app.opencode_runner import OpenCodeInvalidOutputError, _validate_model_output
from app.schemas import SummarizeNewsRequest

VALID_OUTPUT = """Топ событий:

1. Компания выпустила продукт

Кратко:
Компания сообщила о выпуске продукта.

Почему это важно:
Продукт стал доступен пользователям.

Источники:
- Example: https://example.com/news
"""


def make_payload() -> SummarizeNewsRequest:
    return SummarizeNewsRequest.model_validate(
        {
            "articles": [
                {
                    "title": "Company released a product",
                    "url": "https://example.com/news",
                    "description": "The product is available.",
                }
            ],
            "top_k": 3,
        }
    )


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        (VALID_OUTPUT, True),
        ("Пожалуйста, уточните, какие новости вас интересуют?", False),
        (VALID_OUTPUT + "\n损坏", False),
        ("Топ событий:\n\n1. Без структуры", False),
    ],
)
def test_output_validation(output: str, expected: bool) -> None:
    assert _validate_model_output(output, top_k=3)[0] is expected


def test_retries_invalid_conversational_output(monkeypatch, tmp_path) -> None:
    responses = iter(["Пожалуйста, уточните входные данные?", VALID_OUTPUT])
    calls = []

    def fake_run(temp_dir, prompt):
        calls.append((temp_dir, prompt))
        return CompletedProcess(["opencode"], 0, stdout=next(responses), stderr="")

    monkeypatch.setattr(opencode_runner, "PROJECT_TMP_DIR", tmp_path)
    monkeypatch.setattr(opencode_runner.settings, "OPENCODE_MAX_ATTEMPTS", 2)
    monkeypatch.setattr(opencode_runner, "_run_opencode", fake_run)

    assert opencode_runner.run_opencode_news_summary(make_payload()) == VALID_OUTPUT.strip()
    assert len(calls) == 2
    assert "never ask for clarification" in calls[1][1]
    assert list(tmp_path.iterdir()) == []


def test_rejects_invalid_output_after_retry(monkeypatch, tmp_path) -> None:
    def fake_run(temp_dir, prompt):
        return CompletedProcess(["opencode"], 0, stdout="Уточните новости?", stderr="")

    monkeypatch.setattr(opencode_runner, "PROJECT_TMP_DIR", tmp_path)
    monkeypatch.setattr(opencode_runner.settings, "OPENCODE_MAX_ATTEMPTS", 2)
    monkeypatch.setattr(opencode_runner, "_run_opencode", fake_run)

    with pytest.raises(OpenCodeInvalidOutputError):
        opencode_runner.run_opencode_news_summary(make_payload())


def test_opencode_go_transport_embeds_workspace_files(monkeypatch, tmp_path) -> None:
    (tmp_path / "TRANSLATE.md").write_text("Translate every article", encoding="utf-8")
    (tmp_path / "translation_input.json").write_text('{"articles":[{"id":1}]}', encoding="utf-8")
    captured = {}

    class FakeResponse(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        response = {"content": [{"type": "thinking", "thinking": "hidden"}, {"type": "text", "text": "ГОТОВО"}]}
        return FakeResponse(json.dumps(response).encode("utf-8"))

    monkeypatch.setattr(opencode_runner.settings, "OPENCODE_MODEL", "opencode-go/qwen3.7-plus")
    monkeypatch.setattr(opencode_runner, "_load_opencode_go_key", lambda: "test-secret")
    monkeypatch.setattr(opencode_runner, "urlopen", fake_urlopen)

    result = opencode_runner._run_opencode(tmp_path, "Follow the files")
    request_body = json.loads(captured["request"].data)
    model_input = request_body["messages"][0]["content"]

    assert result.stdout == "ГОТОВО"
    assert request_body["model"] == "qwen3.7-plus"
    assert "TRANSLATE.md" in model_input
    assert "Translate every article" in model_input
    assert "translation_input.json" in model_input
    assert captured["request"].headers["X-api-key"] == "test-secret"


def test_opencode_go_key_prefers_runtime_secret(monkeypatch) -> None:
    from pydantic import SecretStr

    monkeypatch.setattr(opencode_runner.settings, "OPENCODE_API_KEY", SecretStr("runtime-secret"))

    assert opencode_runner._load_opencode_go_key() == "runtime-secret"

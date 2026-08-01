from subprocess import CompletedProcess

import pytest

from app import translation
from app.opencode_runner import OpenCodeInvalidOutputError


def test_translate_articles_returns_russian_text_and_preserves_source_language(monkeypatch, tmp_path) -> None:
    output = """{"translations":[
      {"id":1,"title_ru":"Новый научный результат","text_ru":"Исследователи сообщили о новом результате. Работа продолжается.","summary_ru":"Исследователи представили новый научный результат. Работа над исследованием продолжается."}
    ]}"""
    monkeypatch.setattr(translation, "PROJECT_TMP_DIR", tmp_path)
    monkeypatch.setattr(
        translation,
        "_run_opencode",
        lambda temp_dir, prompt: CompletedProcess(["opencode"], 0, stdout=output, stderr=""),
    )

    result = translation.translate_articles_to_russian(
        [
            {
                "url": "https://example.com/news",
                "title": "New research result",
                "text": "Researchers reported a new result. Work continues.",
                "language": "en",
                "original_language": "en",
            }
        ]
    )

    assert result[0]["language"] == "ru"
    assert result[0]["original_language"] == "en"
    assert result[0]["title"] == "Новый научный результат"
    assert result[0]["text"].endswith("Работа продолжается.")
    assert result[0]["summary_generated_by"] == "ai"


def test_translation_rejects_conversational_response() -> None:
    with pytest.raises(OpenCodeInvalidOutputError):
        translation._parse_translations("Пожалуйста, пришлите исходный текст", expected_count=1)


def test_translation_rejects_missing_article() -> None:
    value = '{"translations":[{"id":1,"title_ru":"Первая новость","text_ru":"Это полный русский текст новости."}]}'

    with pytest.raises(OpenCodeInvalidOutputError):
        translation._parse_translations(value, expected_count=2)


def test_translation_excerpt_ends_at_complete_sentence() -> None:
    long_text = ("Первое предложение содержит важные факты. " * 100) + "Оборванный хвост"

    excerpt = translation._complete_excerpt(long_text)

    assert len(excerpt) <= translation.MAX_TRANSLATION_CHARS
    assert excerpt.endswith(".")


def test_unified_ai_processing_keeps_russian_body_and_adds_summary() -> None:
    article = {
        "title": "Исходный русский заголовок",
        "text": "Исходный русский текст без перефразирования.",
        "language": "ru",
        "original_language": "ru",
    }

    result = translation._apply_translation(
        article,
        {
            "title": "Заголовок, предложенный моделью",
            "text": "Текст, предложенный моделью.",
            "summary": "Краткое содержание русской статьи, подготовленное моделью в том же запросе.",
        },
    )

    assert result["title"] == article["title"]
    assert result["text"] == article["text"]
    assert result["summary_generated_by"] == "ai"
    assert result["summary"].startswith("Краткое содержание")

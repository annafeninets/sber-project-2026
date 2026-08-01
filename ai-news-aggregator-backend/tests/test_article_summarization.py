from subprocess import CompletedProcess

from app import article_summarization


def test_article_summarization_returns_one_russian_summary_per_article(monkeypatch, tmp_path) -> None:
    output = """{"summaries":[
      {"id":1,"summary_ru":"Компания представила новую технологию. Решение станет доступно пользователям в августе."}
    ]}"""
    monkeypatch.setattr(article_summarization, "PROJECT_TMP_DIR", tmp_path)
    monkeypatch.setattr(
        article_summarization,
        "_run_opencode",
        lambda temp_dir, prompt: CompletedProcess(["opencode"], 0, stdout=output, stderr=""),
    )

    result = article_summarization.summarize_articles_in_russian(
        [{"title": "Новая технология", "text": "Компания представила технологию. Запуск состоится в августе."}]
    )

    assert result == [
        {
            "index": 0,
            "summary": "Компания представила новую технологию. Решение станет доступно пользователям в августе.",
        }
    ]

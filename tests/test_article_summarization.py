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


def test_article_summarization_runs_batches_and_restores_source_order(monkeypatch) -> None:
    offsets = []

    def fake_batch(articles, offset=0):
        offsets.append(offset)
        return [{"index": offset + index, "summary": f"summary-{offset + index}"} for index in range(len(articles))]

    monkeypatch.setattr(article_summarization, "_summarize_batch", fake_batch)
    articles = [{"title": f"article-{index}"} for index in range(11)]

    result = article_summarization.summarize_articles_in_russian(articles)

    assert sorted(offsets) == [0, 5, 10]
    assert [item["index"] for item in result] == list(range(11))

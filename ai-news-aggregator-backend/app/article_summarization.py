import json
import re
import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from app.ingestion.language import detect_language
from app.opencode_runner import OpenCodeError, OpenCodeInvalidOutputError, _clean_model_output, _run_opencode

SUMMARY_BATCH_SIZE = 5
SUMMARY_CONCURRENCY = 2
MAX_SUMMARY_INPUT_CHARS = 3200
PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_TMP_DIR = PROJECT_ROOT / ".tmp"
SUMMARY_PROMPT = (
    "Read SUMMARY.md and summary_input.json. Write a concise Russian summary for every article. "
    "Return only the required JSON object, without Markdown or commentary. Never ask questions."
)


def summarize_articles_in_russian(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return AI summaries keyed by the stable position in ``articles``."""
    batches = [
        (articles[offset : offset + SUMMARY_BATCH_SIZE], offset)
        for offset in range(0, len(articles), SUMMARY_BATCH_SIZE)
    ]
    if len(batches) <= 1:
        return _summarize_batch(*batches[0]) if batches else []

    summaries: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(SUMMARY_CONCURRENCY, len(batches))) as executor:
        futures = {executor.submit(_summarize_batch, batch, offset): offset for batch, offset in batches}
        for future in as_completed(futures):
            summaries.extend(future.result())
    return sorted(summaries, key=lambda item: item["index"])


def _summarize_batch(articles: list[dict[str, Any]], offset: int = 0) -> list[dict[str, Any]]:
    if not articles:
        return []

    PROJECT_TMP_DIR.mkdir(exist_ok=True)
    temp_dir = PROJECT_TMP_DIR / f"summary-{uuid.uuid4().hex}"
    temp_dir.mkdir()
    try:
        payload = {
            "articles": [
                {
                    "id": offset + index,
                    "title": article.get("title") or "",
                    "text": _summary_input(article.get("text") or article.get("title") or ""),
                }
                for index, article in enumerate(articles, start=1)
            ]
        }
        (temp_dir / "summary_input.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (temp_dir / "SUMMARY.md").write_text(_summary_instructions(), encoding="utf-8")
        (temp_dir / "opencode.json").write_text(
            json.dumps(
                {
                    "$schema": "https://opencode.ai/config.json",
                    "permission": {
                        "read": "allow",
                        "skill": "deny",
                        "edit": "deny",
                        "bash": "deny",
                        "webfetch": "deny",
                        "websearch": "deny",
                        "question": "deny",
                    },
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        result = _run_opencode(temp_dir, SUMMARY_PROMPT)
        parsed = _parse_summaries(
            _clean_model_output(result.stdout), expected_ids=set(range(offset + 1, offset + 1 + len(articles)))
        )
        return [{"index": item_id - 1, "summary": parsed[item_id]} for item_id in sorted(parsed)]
    except OSError as exc:
        raise OpenCodeError(f"Failed to prepare article summary workspace: {exc}") from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _summary_input(value: str) -> str:
    normalized = " ".join(value.split())
    if len(normalized) <= MAX_SUMMARY_INPUT_CHARS:
        return normalized
    excerpt = normalized[:MAX_SUMMARY_INPUT_CHARS]
    sentence_end = max(excerpt.rfind("."), excerpt.rfind("!"), excerpt.rfind("?"))
    return excerpt[: sentence_end + 1] if sentence_end > MAX_SUMMARY_INPUT_CHARS // 2 else excerpt.rstrip()


def _parse_summaries(value: str, expected_ids: set[int]) -> dict[int, str]:
    if not value:
        raise OpenCodeInvalidOutputError("article summary response is empty")
    candidate = value
    if not candidate.startswith("{"):
        start, end = candidate.find("{"), candidate.rfind("}")
        if start < 0 or end <= start:
            raise OpenCodeInvalidOutputError("article summary response is not JSON")
        candidate = candidate[start : end + 1]
    try:
        payload = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise OpenCodeInvalidOutputError(f"article summary response contains invalid JSON: {exc.msg}") from exc

    rows = payload.get("summaries") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise OpenCodeInvalidOutputError("article summary response has no summaries array")
    summaries: dict[int, str] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), int):
            raise OpenCodeInvalidOutputError("article summary item has an invalid id")
        summary = " ".join(str(row.get("summary_ru") or "").split())
        if not 40 <= len(summary) <= 700:
            raise OpenCodeInvalidOutputError("article summary has an invalid length")
        if "�" in summary or not re.search(r"[А-Яа-яЁё]", summary) or detect_language(summary) != "ru":
            raise OpenCodeInvalidOutputError("article summary is not valid Russian text")
        summaries[row["id"]] = summary
    if set(summaries) != expected_ids:
        raise OpenCodeInvalidOutputError("article summary response does not contain every requested id exactly once")
    return summaries


def _summary_instructions() -> str:
    return """# Краткое содержание статей

В `summary_input.json` находится массив русскоязычных новостных статей.

Для каждой статьи напиши краткое содержание на русском языке:
- 2–3 предложения, до 700 символов;
- сохрани главный факт, участников, дату и числа, если они есть;
- не добавляй выводы, оценки и факты, которых нет в статье;
- не копируй заголовок вместо содержания;
- обработай каждый входной `id` ровно один раз.

Верни только JSON строго такого вида:
{"summaries":[{"id":1,"summary_ru":"Краткое содержание статьи."}]}
"""

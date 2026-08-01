import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Any

from app.config.settings import settings
from app.ingestion.language import detect_language
from app.opencode_runner import (
    OpenCodeError,
    OpenCodeInvalidOutputError,
    _clean_model_output,
    _run_opencode,
)

TRANSLATION_BATCH_SIZE = 2
TRANSLATION_CONCURRENCY = 2
MAX_TRANSLATION_CHARS = 1000
PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_TMP_DIR = PROJECT_ROOT / ".tmp"
TRANSLATION_PROMPT = (
    "Read TRANSLATE.md and translation_input.json. Localize every item into Russian and summarize it in the same response. "
    "Return only the required JSON object, without Markdown or commentary. Never ask questions."
)


def translate_articles_to_russian(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Translate when needed and summarize every article in one AI request.

    The historical name remains as a compatibility wrapper for teammates'
    branches and tests. Russian articles are intentionally accepted too:
    their original title and body stay untouched while the same response
    supplies ``summary_ru``. A foreign article receives translation and
    summary together, so it never travels through two separate prompts.
    """
    translated: list[dict[str, Any]] = []
    for offset in range(0, len(articles), TRANSLATION_BATCH_SIZE):
        translated.extend(_translate_batch(articles[offset : offset + TRANSLATION_BATCH_SIZE]))
    return translated


def _translate_batch(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not articles:
        return []

    PROJECT_TMP_DIR.mkdir(exist_ok=True)
    temp_dir = PROJECT_TMP_DIR / f"translation-{uuid.uuid4().hex}"
    temp_dir.mkdir()
    try:
        payload = {
            "target_language": "ru",
            "articles": [
                {
                    "id": index,
                    "source_language": article.get("original_language") or article.get("language") or "unknown",
                    "title": article.get("title") or "",
                    "text": _complete_excerpt(article.get("text") or article.get("title") or ""),
                }
                for index, article in enumerate(articles, start=1)
            ],
        }
        (temp_dir / "translation_input.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (temp_dir / "TRANSLATE.md").write_text(_translation_instructions(), encoding="utf-8")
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

        last_reason = "empty response"
        for attempt in range(1, settings.OPENCODE_MAX_ATTEMPTS + 1):
            prompt = TRANSLATION_PROMPT
            if attempt > 1:
                prompt += f" The previous response was rejected: {last_reason}. Return valid JSON now."
            result = _run_opencode(temp_dir, prompt)
            try:
                translations = _parse_translations(_clean_model_output(result.stdout), len(articles))
                return [_apply_translation(article, translations[index]) for index, article in enumerate(articles, 1)]
            except OpenCodeInvalidOutputError as exc:
                last_reason = str(exc)

        raise OpenCodeInvalidOutputError(
            f"OpenCode returned invalid article translations after {settings.OPENCODE_MAX_ATTEMPTS} attempts: "
            f"{last_reason}"
        )
    except OSError as exc:
        raise OpenCodeError(f"Failed to prepare translation workspace: {exc}") from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _complete_excerpt(value: str) -> str:
    normalized = " ".join(value.split())
    if len(normalized) <= MAX_TRANSLATION_CHARS:
        return normalized
    excerpt = normalized[:MAX_TRANSLATION_CHARS]
    sentence_end = max(excerpt.rfind("."), excerpt.rfind("!"), excerpt.rfind("?"))
    if sentence_end >= MAX_TRANSLATION_CHARS // 2:
        return excerpt[: sentence_end + 1]
    return excerpt.rstrip()


def _parse_translations(value: str, expected_count: int) -> dict[int, dict[str, str]]:
    if not value:
        raise OpenCodeInvalidOutputError("translation response is empty")
    lowered = value.casefold()
    if any(marker in lowered for marker in ("уточните", "пришлите", "предоставьте", "не могу перевести")):
        raise OpenCodeInvalidOutputError("translation response asks a question or refuses the task")

    candidate = value
    if not candidate.startswith("{"):
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start < 0 or end <= start:
            raise OpenCodeInvalidOutputError("translation response is not JSON")
        candidate = candidate[start : end + 1]
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise OpenCodeInvalidOutputError(f"translation response contains invalid JSON: {exc.msg}") from exc

    rows = parsed.get("translations") if isinstance(parsed, dict) else None
    if not isinstance(rows, list):
        raise OpenCodeInvalidOutputError("translation response has no translations array")

    translations: dict[int, dict[str, str]] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), int):
            raise OpenCodeInvalidOutputError("translation item has an invalid id")
        title = str(row.get("title_ru") or "").strip()
        text = str(row.get("text_ru") or "").strip()
        if not title or not text:
            raise OpenCodeInvalidOutputError("translation item has an empty title or text")
        if "�" in title or "�" in text:
            raise OpenCodeInvalidOutputError("translation contains corrupted characters")
        language_sample = f"{title}. {text}"
        if not re.search(r"[А-Яа-яЁё]", language_sample) or detect_language(language_sample) != "ru":
            raise OpenCodeInvalidOutputError("translation item is not Russian")
        if row["id"] in translations:
            raise OpenCodeInvalidOutputError("translation response contains a duplicate id")
        summary = " ".join(str(row.get("summary_ru") or "").split())
        if not 40 <= len(summary) <= 700:
            raise OpenCodeInvalidOutputError("translation item has an invalid Russian summary")
        translations[row["id"]] = {"title": title, "text": text, "summary": summary}

    expected_ids = set(range(1, expected_count + 1))
    if set(translations) != expected_ids:
        raise OpenCodeInvalidOutputError("translation response does not contain every requested id exactly once")
    return translations


def _apply_translation(article: dict[str, Any], translation: dict[str, str]) -> dict[str, Any]:
    result = dict(article)
    source_language = article.get("original_language") or article.get("language") or "unknown"
    if source_language != "ru":
        result["title"] = translation["title"]
        result["text"] = translation["text"]
    result["summary"] = translation["summary"]
    result["summary_generated_by"] = "ai"
    result["language"] = "ru"
    result["original_language"] = source_language
    return result


def _translation_instructions() -> str:
    return """# Перевод и краткое содержание новостей

В `translation_input.json` находится массив статей. За один проход подготовь русскую версию и краткое содержание каждой статьи.

Требования:
- если `source_language` равен `ru`, не переводи и не перефразируй заголовок и текст: верни их без смысловых изменений;
- если статья не на русском, переведи её заголовок и текст;
- сохрани все факты, имена, даты, числа и смысл исходника;
- не добавляй факты, оценки, пояснения или выводы;
- не сокращай перевод текста;
- отдельно напиши краткое содержание на 2–3 предложения, до 700 символов;
- названия компаний, продуктов и моделей можно оставлять в оригинальном написании;
- весь остальной текст должен быть естественным русским языком;
- обработай каждый входной `id` ровно один раз;
- не задавай вопросов и не добавляй комментарии.

Верни только JSON строго такого вида:

{"translations":[{"id":1,"title_ru":"Переведённый заголовок","text_ru":"Переведённый текст","summary_ru":"Краткое содержание на русском языке."}]}
"""

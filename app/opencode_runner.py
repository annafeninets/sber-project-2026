import json
import os
import re
import shutil
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.config.settings import settings
from app.schemas import Article, SummarizeNewsRequest

MAX_ARTICLES_FOR_AGENT = 60
MAX_CONTENT_CHARS = 1800
OPENCODE_PROMPT = (
    "Read TASK.md and input_news.json. The complete news-event-summary skill is embedded in TASK.md "
    "and is mandatory. Do not ask questions: the input is complete. Follow the requested output format "
    "exactly and return only the final plain-text answer in Russian."
)
SKILL_NAME = "news-event-summary"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_SKILL_DIR = PROJECT_ROOT / ".opencode" / "skills" / SKILL_NAME
PROJECT_TMP_DIR = PROJECT_ROOT / ".tmp"
OPENCODE_GO_MESSAGES_URL = "https://opencode.ai/zen/go/v1/messages"


class OpenCodeError(RuntimeError):
    """Raised when OpenCode exits with a non-zero status."""

    def __init__(self, message: str, stderr: str = "") -> None:
        super().__init__(message)
        self.stderr = stderr


class OpenCodeTimeoutError(RuntimeError):
    """Raised when OpenCode does not finish in time."""


class OpenCodeInvalidOutputError(OpenCodeError):
    """Raised when the model returns a conversational or malformed answer."""


def run_opencode_news_summary(payload: SummarizeNewsRequest) -> str:
    temp_dir: Path | None = None
    try:
        PROJECT_TMP_DIR.mkdir(exist_ok=True)
        temp_dir = PROJECT_TMP_DIR / f"opencode-{uuid.uuid4().hex}"
        temp_dir.mkdir()

        input_path = temp_dir / "input_news.json"
        task_path = temp_dir / "TASK.md"
        temp_skill_dir = temp_dir / ".opencode" / "skills" / SKILL_NAME

        skill_text = _load_skill()
        input_path.write_text(
            json.dumps(_build_agent_payload(payload), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        task_path.write_text(
            _build_task_markdown(payload) + "\n\n# Обязательная инструкция skill news-event-summary\n\n" + skill_text,
            encoding="utf-8",
        )
        shutil.copytree(PROJECT_SKILL_DIR, temp_skill_dir)
        (temp_dir / "opencode.json").write_text(
            json.dumps(
                {
                    "$schema": "https://opencode.ai/config.json",
                    "permission": {
                        "read": "allow",
                        "skill": "allow",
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

        last_output = ""
        last_reason = "empty response"
        for attempt in range(1, settings.OPENCODE_MAX_ATTEMPTS + 1):
            prompt = OPENCODE_PROMPT
            if attempt > 1:
                prompt += (
                    " Your previous answer was rejected because it did not match the required final format "
                    f"({last_reason}). Generate the answer again; never ask for clarification."
                )
            result = _run_opencode(temp_dir, prompt)
            candidate = _clean_model_output(result.stdout)
            is_valid, reason = _validate_model_output(candidate, payload.top_k)
            if is_valid:
                return candidate
            last_output = candidate
            last_reason = reason

        preview = last_output[:300].replace("\n", " ")
        raise OpenCodeInvalidOutputError(
            f"OpenCode returned an invalid summary after {settings.OPENCODE_MAX_ATTEMPTS} attempts: "
            f"{last_reason}. Output preview: {preview}"
        )
    except (OSError, shutil.Error) as exc:
        raise OpenCodeError(f"Failed to prepare OpenCode workspace: {exc}") from exc
    finally:
        if temp_dir is not None:
            shutil.rmtree(temp_dir, ignore_errors=True)


def _load_skill() -> str:
    skill_path = PROJECT_SKILL_DIR / "SKILL.md"
    if not skill_path.is_file():
        raise OpenCodeError(f"Required OpenCode skill is missing: {skill_path}")
    return skill_path.read_text(encoding="utf-8")


def _run_opencode(temp_dir: Path, prompt: str) -> subprocess.CompletedProcess[str]:
    if settings.OPENCODE_MODEL.startswith("opencode-go/"):
        return _run_opencode_go(temp_dir, prompt)

    try:
        opencode_command = _find_opencode_command()
        env = os.environ.copy()
        env.update(
            {
                "NO_COLOR": "1",
                "TERM": "dumb",
                "OPENCODE_DISABLE_AUTOUPDATE": "1",
            }
        )
        result = subprocess.run(
            [
                opencode_command,
                "run",
                "--model",
                settings.OPENCODE_MODEL,
                "--dir",
                str(temp_dir),
                prompt,
            ],
            cwd=temp_dir,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=settings.OPENCODE_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise OpenCodeTimeoutError("OpenCode timed out") from exc
    except FileNotFoundError as exc:
        raise OpenCodeError(
            "OpenCode CLI was not found. Make sure `opencode` is installed and available in PATH."
        ) from exc

    if result.returncode != 0:
        stderr = _strip_ansi(result.stderr).strip()
        message = "OpenCode failed"
        if stderr:
            message = f"{message}: {stderr[-1000:]}"
        raise OpenCodeError(message, stderr=stderr)
    return result


def _run_opencode_go(temp_dir: Path, prompt: str) -> subprocess.CompletedProcess[str]:
    """Call the configured OpenCode Go model directly when the CLI transport stalls in Docker."""
    model = settings.OPENCODE_MODEL.removeprefix("opencode-go/")
    api_key = _load_opencode_go_key()
    context_parts = [prompt]
    for filename in (
        "TASK.md",
        "input_news.json",
        "TRANSLATE.md",
        "translation_input.json",
        "SUMMARY.md",
        "summary_input.json",
    ):
        path = temp_dir / filename
        if path.is_file():
            context_parts.append(f"\n--- {filename} ---\n{path.read_text(encoding='utf-8')}")

    is_translation_batch = (temp_dir / "translation_input.json").is_file()
    is_summary_batch = (temp_dir / "summary_input.json").is_file()
    # Article batches have a strict compact JSON contract. A smaller output
    # ceiling prevents the model from spending minutes on overlong prose,
    # while still covering two translated excerpts plus their summaries.
    max_tokens = 4000 if is_translation_batch else (3000 if is_summary_batch else 12000)
    body = json.dumps(
        {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": "\n".join(context_parts)}],
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = Request(
        OPENCODE_GO_MESSAGES_URL,
        data=body,
        method="POST",
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
            "user-agent": "opencode/1.17.18",
        },
    )

    try:
        with urlopen(request, timeout=settings.OPENCODE_TIMEOUT_SECONDS) as response:
            payload = json.load(response)
    except HTTPError as exc:
        detail = exc.read(500).decode("utf-8", errors="replace")
        raise OpenCodeError(f"OpenCode Go failed with HTTP {exc.code}: {detail}") from exc
    except TimeoutError as exc:
        raise OpenCodeTimeoutError("OpenCode Go timed out") from exc
    except (OSError, URLError, json.JSONDecodeError) as exc:
        raise OpenCodeError(f"OpenCode Go request failed: {exc}") from exc

    content = payload.get("content") if isinstance(payload, dict) else None
    text_blocks = [
        str(block.get("text"))
        for block in content or []
        if isinstance(block, dict) and block.get("type") == "text" and block.get("text")
    ]
    output = "\n".join(text_blocks).strip()
    if not output:
        raise OpenCodeInvalidOutputError("OpenCode Go returned no text content")
    return subprocess.CompletedProcess(["opencode-go", model], 0, stdout=output, stderr="")


def _load_opencode_go_key() -> str:
    if settings.OPENCODE_API_KEY:
        key = settings.OPENCODE_API_KEY.get_secret_value().strip()
        if key:
            return key

    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    auth_path = data_home / "opencode" / "auth.json"
    try:
        auth = json.loads(auth_path.read_text(encoding="utf-8"))
        key = auth.get("opencode-go", {}).get("key")
    except (OSError, json.JSONDecodeError) as exc:
        raise OpenCodeError(f"Could not read OpenCode Go credentials from {auth_path}") from exc
    if not isinstance(key, str) or not key.strip():
        raise OpenCodeError("OpenCode Go credentials are not configured")
    return key.strip()


def _find_opencode_command() -> str:
    command = shutil.which("opencode") or shutil.which("opencode.cmd")
    if command is None:
        raise FileNotFoundError("opencode")
    return command


def _clean_model_output(value: str) -> str:
    value = _strip_ansi(value).strip()
    if value.startswith("```") and value.endswith("```"):
        value = re.sub(r"^```(?:text|markdown)?\s*", "", value)
        value = re.sub(r"\s*```$", "", value)
    replacements = {
        "signalizeровать": "сигнализировать",
        "фронтальных моделей": "frontier-моделей",
        "фронтальные модели": "frontier-модели",
        "фронтИрных": "frontier",
        "瓶颈ов": "узких мест",
    }
    for source, target in replacements.items():
        value = value.replace(source, target)
    return value.strip()


def _strip_ansi(value: str) -> str:
    return re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", value)


def _validate_model_output(value: str, top_k: int) -> tuple[bool, str]:
    if not value:
        return False, "the response is empty"

    lowered = value.casefold()
    clarification_markers = (
        "уточните",
        "пожалуйста, уточните",
        "предоставьте данные",
        "пришлите json",
        "нужна дополнительная информация",
        "не могли бы вы",
    )
    if any(marker in lowered for marker in clarification_markers):
        return False, "the response asks a clarifying question"
    if "�" in value or re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", value):
        return False, "the response contains corrupted or unexpected CJK characters"

    insufficient_prefix = "Во входных данных недостаточно новостных событий для группировки."
    if value.startswith(insufficient_prefix):
        if "http://" not in value and "https://" not in value:
            return False, "the insufficient-data response has no sources"
        return True, ""

    required_sections = ("Топ событий:", "Кратко:", "Почему это важно:", "Источники:")
    missing = [section for section in required_sections if section not in value]
    if missing:
        return False, f"missing required sections: {', '.join(missing)}"
    if not value.startswith("Топ событий:"):
        return False, "the response contains text before the digest"
    if "http://" not in value and "https://" not in value:
        return False, "the response has no source URLs"

    event_count = len(re.findall(r"(?m)^\d+\.\s+\S", value))
    if event_count < 1:
        return False, "the response contains no numbered events"
    if event_count > top_k:
        return False, f"the response contains {event_count} events, limit is {top_k}"
    return True, ""


def _build_agent_payload(payload: SummarizeNewsRequest) -> dict:
    articles = []
    selected_articles = _select_articles_for_agent(payload.articles)
    for index, article in enumerate(selected_articles, start=1):
        content = _truncate_text(article.text or article.description or article.title)
        articles.append(
            {
                "id": index,
                "title": article.title,
                "url": str(article.url),
                "source": article.source,
                "published_at": article.published_at,
                "language": article.language,
                "description": _truncate_text(article.description),
                "text": _truncate_text(article.text),
                "content_for_summary": content,
            }
        )

    return {
        "articles": articles,
        "total_input_articles": len(payload.articles),
        "articles_sent_to_agent": len(articles),
        "target_language": payload.target_language,
        "top_k": payload.top_k,
    }


def _truncate_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.split())
    if len(normalized) <= MAX_CONTENT_CHARS:
        return normalized
    return normalized[:MAX_CONTENT_CHARS].rstrip() + "..."


def _select_articles_for_agent(articles: list[Article]) -> list[Article]:
    ranked_articles = sorted(
        enumerate(articles),
        key=lambda item: (_article_quality_score(item[1]), _published_timestamp(item[1]), -item[0]),
        reverse=True,
    )
    return [article for _, article in ranked_articles[:MAX_ARTICLES_FOR_AGENT]]


def _article_quality_score(article: Article) -> int:
    score = 0
    if article.published_at:
        score += 4
    if article.text:
        score += 3
    if article.description:
        score += 2
    if article.source:
        score += 1
    return score


def _published_timestamp(article: Article) -> float:
    if not article.published_at:
        return 0.0

    value = article.published_at.strip()
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return 0.0

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.timestamp()


def _build_task_markdown(payload: SummarizeNewsRequest) -> str:
    return f"""# Задача

Ты — AI-редактор новостного агрегатора.

Тебе дан JSON-файл `input_news.json` со списком новостных статей.
Если исходных статей было больше, чем передано тебе, в JSON есть поля `total_input_articles` и `articles_sent_to_agent`.

Твоя задача — провести суммаризацию относительно событий, вокруг которых можно объединить полученные статьи.

Важно: не делай пересказ каждой статьи отдельно. Сначала найди события.

Одна карточка результата = одно событие.

Если несколько статей описывают одно и то же событие, объедини их в один блок.

Верни не больше {payload.top_k} событий.

Используй доступный skill `news-event-summary` как основную методику отбора, группировки и написания ответа.

## Что нужно сделать

1. Прочитай все статьи из `input_news.json`.
2. Найди основные события.
3. Объедини статьи, которые относятся к одному событию.
4. Отфильтруй нерелевантные, рекламные, справочные, индексные и технически битые результаты.
5. Отсортируй события по важности.
6. Верни топ событий.
7. Для каждого события напиши краткий пересказ на русском языке.
8. Укажи источники и ссылки.
9. Не выдумывай факты, которых нет во входных данных.
10. Если информации мало, честно напиши, что данных недостаточно.
11. Не добавляй технические комментарии.
12. Не объясняй, как ты анализировал.
13. Верни только готовый текст для пользователя.

## Как определять одно событие

Статьи относятся к одному событию, если у них совпадают:

- главная тема;
- ключевые участники;
- время или период события;
- основной факт.

Пример одного события:

- "OpenAI released a new model"
- "OpenAI launches new API model"
- "Разработчикам стала доступна новая модель OpenAI"

Пример разных событий:

- "OpenAI released a new model"
- "OpenAI signs cloud deal with Microsoft"

Это связанные темы, но разные события.

## Формат ответа

Ответ должен быть обычным текстом на русском языке.

Используй такой формат:

Топ событий:

1. <Название события>

Кратко:
<2–4 предложения, что произошло.>

Почему это важно:
<1–2 предложения только по входным фактам. Если важность прямо не следует из входа, напиши:
"Значимость события не уточняется во входных данных.">

Источники:
- <source>: <url>
- <source>: <url>

---

2. <Название события>

Кратко:
...

Почему это важно:
...

Источники:
...

## Требования к стилю

- Пиши понятно и нейтрально.
- Пиши как редактор новостной ленты, а не как автор научного обзора.
- Не используй кликбейт.
- Не используй слова вроде "шок", "сенсация", "революция", если этого нет в источниках.
- Не копируй длинные куски текста из статей.
- Не придумывай даты, цифры, имена, причины и последствия.
- Не выводи влияние, конкуренцию, расширение рынка или другие последствия, если они прямо не указаны во входных данных.
- Если статьи на английском, всё равно отвечай на русском.
- Если статья похожа на дубль, не делай под неё отдельное событие.
- Если входных статей много, выбери только самые важные события.
- Если `articles_sent_to_agent` меньше `total_input_articles`, не упоминай это в ответе; просто работай с переданными статьями как с выборкой наиболее свежих и информативных записей входа.
- Не добавляй разделы или абзацы про отброшенные материалы, если найдено хотя бы одно событие.
- Следи за чистым русским языком: не смешивай китайские, английские или битые фрагменты внутри русских слов.
- Не оставляй английские глаголы и служебные слова в русских предложениях, кроме названий продуктов, организаций, моделей, методов и устойчивых технических терминов.
- Перед финальным ответом исправь гибридные слова и неверные кальки: не "signalizeровать", а "указывать" или "сигнализировать"; не "фронтальные модели", а "frontier-модели", "передовые модели" или "модели передового уровня".
- Если во входе нет настоящих новостных событий, верни короткий ответ: "Во входных данных недостаточно новостных событий для группировки." Затем перечисли 1–3 наиболее близкие темы с источниками.
"""

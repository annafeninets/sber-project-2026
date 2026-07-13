import json
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.schemas import Article, SummarizeNewsRequest


OPENCODE_TIMEOUT_SECONDS = 180
MAX_ARTICLES_FOR_AGENT = 60
MAX_CONTENT_CHARS = 1800
OPENCODE_PROMPT = (
    "Use the news-event-summary skill. Read TASK.md and input_news.json. Follow the instructions exactly. "
    "Return only the final plain text answer in Russian."
)
SKILL_NAME = "news-event-summary"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_SKILL_DIR = PROJECT_ROOT / ".opencode" / "skills" / SKILL_NAME
PROJECT_TMP_DIR = PROJECT_ROOT / ".tmp"


class OpenCodeError(RuntimeError):
    """Raised when OpenCode exits with a non-zero status."""

    def __init__(self, message: str, stderr: str = "") -> None:
        super().__init__(message)
        self.stderr = stderr


class OpenCodeTimeoutError(RuntimeError):
    """Raised when OpenCode does not finish in time."""


def run_opencode_news_summary(payload: SummarizeNewsRequest) -> str:
    temp_dir: Path | None = None
    try:
        PROJECT_TMP_DIR.mkdir(exist_ok=True)
        temp_dir = PROJECT_TMP_DIR / f"opencode-{uuid.uuid4().hex}"
        temp_dir.mkdir()

        input_path = temp_dir / "input_news.json"
        task_path = temp_dir / "TASK.md"
        temp_skill_dir = temp_dir / ".opencode" / "skills" / SKILL_NAME

        input_path.write_text(
            json.dumps(_build_agent_payload(payload), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        task_path.write_text(_build_task_markdown(payload), encoding="utf-8")
        if PROJECT_SKILL_DIR.exists():
            shutil.copytree(PROJECT_SKILL_DIR, temp_skill_dir)

        try:
            opencode_command = _find_opencode_command()
            result = subprocess.run(
                [opencode_command, "run", OPENCODE_PROMPT],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=OPENCODE_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise OpenCodeTimeoutError("OpenCode timed out") from exc
        except FileNotFoundError as exc:
            raise OpenCodeError(
                "OpenCode CLI was not found. Make sure `opencode` is installed and available in PATH."
            ) from exc

        if result.returncode != 0:
            stderr = result.stderr.strip()
            message = "OpenCode failed"
            if stderr:
                message = f"{message}: {stderr}"
            raise OpenCodeError(message, stderr=stderr)

        return _clean_model_output(result.stdout.strip())
    except (OSError, shutil.Error) as exc:
        raise OpenCodeError(f"Failed to prepare OpenCode workspace: {exc}") from exc
    finally:
        if temp_dir is not None:
            shutil.rmtree(temp_dir, ignore_errors=True)


def _find_opencode_command() -> str:
    command = shutil.which("opencode") or shutil.which("opencode.cmd")
    if command is None:
        raise FileNotFoundError("opencode")
    return command


def _clean_model_output(value: str) -> str:
    replacements = {
        "signalizeровать": "сигнализировать",
        "фронтальных моделей": "frontier-моделей",
        "фронтальные модели": "frontier-модели",
        "фронтИрных": "frontier",
        "瓶颈ов": "узких мест",
    }
    for source, target in replacements.items():
        value = value.replace(source, target)
    return value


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
        parsed = parsed.replace(tzinfo=timezone.utc)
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
<1–2 предложения. Если важность неясна, напиши нейтрально.>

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

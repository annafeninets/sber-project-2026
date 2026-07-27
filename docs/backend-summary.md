# AI News Aggregator — реализация бэкенда

Документ описывает бэкенд проекта «AI News Aggregator»: архитектуру, модель
данных, полный цикл обработки новости, ML/NLP-компоненты, персонализацию,
авторизацию, API и инфраструктуру. Составлен по фактическому коду репозитория,
без домыслов — каждый раздел можно открыть и показать соответствующий файл.

---

## 1. Что делает система

Бэкенд собирает новости из нескольких источников (RSS, поисковые/news API),
скачивает и извлекает текст статьи, определяет язык и переводит на русский,
устраняет дубликаты, строит векторные embeddings, группирует статьи в единые
события («сюжеты», Story) через кластеризацию, доразмечает эти сюжеты темами
и генерирует их краткое AI-summary, а затем отдаёт персонализированную ленту
через FastAPI: с учётом явных подписок пользователя, его неявного поведения
(лайки/дочитывания/закладки), свежести и достоверности материала.

---

## 2. Технологический стек

| Слой | Технология |
|---|---|
| HTTP API | FastAPI (Python), Uvicorn |
| Очередь фоновых задач | Celery + Redis (broker и cache) |
| Основная БД | PostgreSQL + SQLAlchemy (async-репозитории) + Alembic-миграции |
| Векторный индекс | Qdrant |
| Embeddings | `BAAI/bge-m3` (sentence-transformers) |
| Извлечение текста статьи | `trafilatura` |
| NER / ключевые слова | spaCy (`ru_core_news_sm`) + KeyBERT-подобный извлекатель |
| Перевод и AI-summary | OpenCode CLI (запускается как subprocess, модель задаётся `OPENCODE_MODEL`) |
| Кластеризация | scikit-learn `DBSCAN` по косинусному расстоянию embeddings |
| Аутентификация | Argon2-хэш пароля (`pwdlib`), JWT access-токен, ротируемый refresh-токен в `HttpOnly`-cookie |
| Контейнеризация | Docker Compose: `api`, `worker`, `frontend` (Nginx + Vue 3 SPA), `postgres`, `redis`, `qdrant`, опционально `miniflux` |
| Тесты | pytest (182+ тестов), `ruff` для линтинга/форматирования |

---

## 3. Архитектура и границы модулей

```text
Браузер
   │ /api + access JWT; refresh только в HttpOnly cookie
   ▼
Nginx (frontend)
   │ добавляет внутренний X-API-Key
   ▼
FastAPI (app/api/main.py) ───────────────► PostgreSQL
   │                         пользователи, темы, подписки,
   │ Celery task             статьи, сюжеты, refresh-токены, read state
   ▼
Redis (broker/cache/lock) ◄────► Celery worker (app/worker.py)
                                     │
                                     ▼
   app/pipeline.py: DiscoverySource[] → download → extract →
   language detect → translation → dedup → save
                                     │
                                     ├──► PostgreSQL (Article)
                                     ├──► BGE-M3 embeddings → Qdrant
                                     └──► DBSCAN → Story / StoryUpdate
```

Проект сознательно разбит на модули с чёткими границами ответственности
(`docs/architecture.md`):

| Каталог | Отвечает за | Чего там не должно быть |
|---|---|---|
| `app/api` | HTTP, auth-зависимости, DTO/валидация | discovery и ML-циклы |
| `app/discovery` | получение ссылок/метаданных из внешних источников | запись в БД |
| `app/ingestion` | скачивание, извлечение текста, язык, перевод, дедупликация | HTTP-эндпоинты |
| `app/processing` | embeddings, кластеризация, NER, ключевые слова, story-linking | пользовательские права |
| `app/storage` | клиенты хранилищ и репозитории | бизнес-оркестрация |
| `app/pipeline.py` | порядок полного цикла сбора | детали конкретного API-провайдера |
| `app/worker.py` | Celery-задачи | периодическое расписание (его нет) |
| `app/personalization.py` | формула ранжирования ленты | доступ к БД |
| `app/trigger_engine.py` | уведомления по подпискам-триггерам | NLP-сопоставление |
| `app/digest_generator.py` | сборка дайджестов без LLM | генерация текста |

Это разделение — сознательное архитектурное решение: **discovery полностью
изолирован** от ingestion/ML/БД/очереди/API (см. `docs/discovery-provider.md`).
Источник новостей обязан вернуть нормализованный список словарей и не имеет
права сам писать в PostgreSQL или Qdrant. Это позволяет заменить весь способ
сбора новостей (например, отказаться от Miniflux в пользу другого API), не
трогая авторизацию, БД, очередь, ML-обработку и frontend.

### Модель безопасности — два независимых уровня

1. `X-API-Key` — подтверждает, что запрос прошёл через доверенный reverse
   proxy (Nginx добавляет его автоматически, браузер о нём не знает).
2. Bearer JWT — идентифицирует конкретного пользователя и используется для
   проверки владения ресурсом.

`X-API-Key` **не является** пользовательской авторизацией — это отдельный
периметр, который нельзя путать с аутентификацией пользователя.

---

## 4. Модель данных (PostgreSQL, SQLAlchemy 2.0 style)

Ниже — все таблицы с ключевыми полями и их назначением.

### 4.1. Контент

**`articles`** — отдельная статья с одного источника.
`url` (уникален), `title`, `content`, `summary`, `language` /
`original_language`, `authors` (JSON), `published_date`, `source`,
`source_type`, `hash` (SHA256 содержимого, уникален — второй уровень
дедупликации помимо URL), `embedding_id`, `importance_score`,
`summary_generated_by` (`extractive` / AI), `keywords` (JSON-список),
`entities` (JSON, NER), `search_vector` — **STORED generated column**
Postgres (`TSVECTOR`), пересчитывается СУБД автоматически при
`INSERT`/`UPDATE` `title`/`summary`/`content` и используется для полнотекстового
поиска; на SQLite (юнит-тесты) рендерится как обычный `TEXT`.

**`stories`** — событие: объединение нескольких статей об одном и том же.
`cluster_id` (уникален), `centroid` / `centroid_embedding` (вектор центра
кластера для сопоставления с будущими прогонами), `article_count`,
`topic_id` (какой discovery-топик привёл к этому сюжету).

**`story_updates`** — «батч» сюжета: статьи, добавленные к Story за один
конкретный прогон discovery, плюс summary, составленное **только** из них.
Ключевое архитектурное решение: **Story — постоянна, StoryUpdate — то, что
пользователь реально читает** и что можно пометить прочитанным отдельно от
самого события, которое продолжает жить и пополняться дальше.

**`story_update_reads`** — пользователь прочитал конкретный `StoryUpdate`.
Без `DELETE` (в отличие от чтения статей) — откат в непрочитанное для сюжета
не имеет смысла: как только появится новый батч статей, сюжет и так вернётся
в ленту.

**`topic_articles`**, **`story_articles`**, **`story_update_articles`** —
связующие many-to-many таблицы.

### 4.2. Пользователи, темы, доступ

**`users`** — `email` (уникален), `password_hash` (Argon2 через `pwdlib`).

**`topics`** — discovery-запрос (`query`), системный или пользовательский
(`is_system`, `owner_id`), `UniqueConstraint(owner_id, query)` — пользователь
не может дважды создать одну и ту же тему.

**`user_topics`** — подписка пользователя на топик (то, что видно в ленте).

**`user_triggers`** — «следить за: OpenAI / NVIDIA / Ukraine» — **отдельная**
от `user_topics` таблица: подписка на *уведомления* по конкретному топику,
независимо от того, подписан ли пользователь на него в ленте.
`UniqueConstraint(user_id, topic_id)`.

**`refresh_tokens`** — хранится **SHA256 хэш** refresh-токена, а не сам
секрет; `expires_at`, `revoked_at` — ротация делает использованный токен
недействительным.

**`user_reads`** — прочитанные статьи (в отличие от `story_update_reads`,
здесь есть `DELETE` — статью можно снова пометить непрочитанной).

### 4.3. Персонализация и вовлечённость

**`user_actions`** — агрегированное (не событийное!) состояние вовлечённости
пользователя в конкретную Story: одна строка на пару `(user_id, story_id)`,
которая **обновляется**, а не логируется построчно на каждое действие.
Поля: `opened`, `read_time_seconds`, `scroll_depth` (хранят **максимум**, а
не последнее значение — несколько заходов в одну историю должны накапливать
вовлечённость, а не перезаписываться более коротким повторным заходом),
`progress_reported` (флаг, отличающий «прогресс ещё не присылали» от
«подтверждённо почти не читал»), `liked`, `disliked`, `bookmarked`, `shared`,
`opened_source` (перешёл по ссылке на оригинал — более сильный сигнал, чем
чтение summary в приложении).

**`canonical_topics`** — фиксированный справочник тем (не растёт сам, не
генерируется LLM): классификатор выбирает теги *из* этого списка для Story,
это отдельная сущность от `topics` (discovery-запрос).

**`story_topics`** — мульти-лейбл: одна Story может относиться сразу к
нескольким `CanonicalTopic`.

**`notifications`** — создаётся Trigger Engine при появлении нового
`StoryUpdate` у Story с топиком, на который подписан `UserTrigger`.
`read_at` (отметил прочитанным) и **отдельно** `clicked_at` (реально перешёл
к Story) — без второго поля нечем измерить, работает ли Trigger Engine
реально, а не просто шумит уведомлениями.

**`digests`** — готовый дайджест (утренний/вечерний/недельный).
`story_ids` хранит **порядок id**, а не замороженный снимок контента: при
отдаче клиенту актуальные заголовок/summary достаются заново — они могли
обновиться уже после сборки дайджеста.

**`source_quality_samples`** — телеметрия по каждой попытке извлечь текст
статьи в продакшен-пайплайне (домен, исход, длина текста, язык не определён).
Копится сама на каждом обычном прогоне — кандидаты в domain denylist видны по
агрегату за N дней, а не только вручную по интеграционному тесту.

---

## 5. Полный цикл обработки одной новости

Единая точка входа — `app/pipeline.py::run_discovery_cycle`, вызывается из
трёх мест: CLI-фоновый прогон, `POST /discovery/search` (разовый поиск) и
ручной запуск темы `POST /topics/{id}/run` (через Celery worker).

```text
1. discovering   → DiscoveryService.discover(query, limit)
                    параллельный опрос всех источников, дедуп по URL,
                    изоляция ошибки одного провайдера от остальных
2. extracting    → process_articles(): download + trafilatura extraction
3. (язык/перевод)→ language detection; если язык ≠ ru → перевод через OpenCode
4. dedup         → по URL (unique) и по SHA256 контента (unique)
5. save          → Article в PostgreSQL; русскоязычные статьи публикуются
                    в ленте СРАЗУ, не дожидаясь остального обогащения
6. matching      → привязка найденных статей к Topic (TopicArticle)
7. indexing      → BGE-M3 embedding одной пачкой (batch) на все новые статьи
8. clustering    → DBSCAN (cosine distance) группирует статьи в Story
9. story-linking → story_linker: сравнение центроида нового кластера с
                    недавними Story той же темы (cosine similarity ≥ порог) —
                    либо создаётся новая Story, либо кластер становится
                    StoryUpdate уже существующего события
10. topic-tagging→ classify_story_topics: Story размечается CanonicalTopic
11. triggers     → Trigger Engine создаёт Notification подписанным пользователям
12. source-quality→ проверка агрегированного качества источников за окно
13. summarizing  → OpenCode: AI-summary для 1–2 крупнейших сюжетов за прогон
                    (лимит специально введён — каждый вызов OpenCode — это
                    отдельный subprocess до 180 секунд, без лимита прогон с
                    десятками историй растягивается на часы)
14. complete     → 100%, GET /jobs/{taskId} → success
```

Каждая фаза репортит прогресс через `progress_callback` — фронтенд опрашивает
`GET /jobs/{taskId}` и получает `phase`, `percent`, текст. Это UX-решение:
пользователь видит не «крутилку», а конкретный этап (поиск → извлечение →
перевод → индексация → кластеризация → summary).

### 5.1. Discovery — источники новостей

Единый контракт (`app/discovery/base.py`):

```python
class DiscoverySource(ABC):
    async def fetch(self, query: str | None = None, limit: int = 100) -> list[dict]: ...
    @property
    def source_type(self) -> SourceType: ...
```

Подключённые провайдеры (`app/discovery/clients/`): RSS (`rss_client.py`),
Miniflux (`miniflux.py`), Tavily, Serper, You.com, SearchAPI, Brave,
TheNewsAPI, Currents, MediaCloud. `DiscoveryService` (`service.py`) вызывает
их **параллельно** (`asyncio`), ограничивает время каждого источника,
изолирует ошибку одного провайдера от остальных, дедуплицирует по URL и
применяет общий `limit`. Отсутствие API-ключа у провайдера не ломает цикл —
источник просто возвращает пустой список.

### 5.2. Ingestion — извлечение, язык, перевод, обогащение

`app/ingestion/pipeline.py::process_articles`:

- **download + extract**: `trafilatura` скачивает исходную страницу и
  извлекает основной текст (а не полагается на `summary` из фида/API,
  которое может быть просто описанием, а не текстом статьи);
- **language detection**: определение языка исходного текста;
- **translation**: если язык не `ru`, текст уходит в OpenCode на перевод;
  если перевод не удался или язык не определён — статья не пропадает
  из ленты полностью, но и не публикуется как русскоязычная;
- **dedup**: по `url` (unique index) и по `hash` — SHA256 нормализованного
  содержимого (защита от статей с разными URL, но идентичным текстом,
  например при синдикации через несколько агрегаторов);
- **enrichment**: `keywords` (KeyBERT-подобный экстрактор, до 8 на статью) и
  `entities` (spaCy NER, `ru_core_news_sm`, до 10 на статью) — считаются
  **батчами** (`_enrich_articles_batch`), а не по одной статье, ради
  производительности;
- **source quality telemetry**: каждая попытка извлечения (успех/неудача,
  длина текста, домен) записывается в `source_quality_samples`.

### 5.3. Processing — embeddings, кластеризация, связывание сюжетов

**Embeddings** (`app/processing/embeddings.py`) — модель `BAAI/bge-m3`
(размерность 1024), считается одной пачкой на все новые статьи прогона —
батчинг снижает накладные расходы по сравнению с эмбеддингом каждой статьи
по отдельности. Вектор пишется в Qdrant (коллекция `news_articles`) с
`article_id` в payload.

**Кластеризация** (`app/processing/clustering.py`) — `DBSCAN` со
scikit-learn поверх **precomputed cosine distance matrix**:
`eps = 0.32`, `min_samples = 2`. Отдельная деталь реализации — **time
gate**: перед кластеризацией матрица расстояний модифицируется так, что
пары статей с разрывом публикации больше `STORY_CLUSTER_MAX_TIME_GAP_HOURS`
получают гарантированно большое расстояние (`1000.0`, заведомо больше
`eps`) — иначе DBSCAN мог бы объединить в один кластер семантически похожие,
но никак не связанные по времени публикации, статьи (например, тот же повод
случившийся с разницей в месяцы). Статьи без embedding в кластеризацию не
попадают; `min_samples=2` означает, что кластер размера 1 (после time-gate)
DBSCAN пометит как шум (`label == -1`) — такие статьи всё равно становятся
Story, просто «синглтоном» (`singleton_{idx}`), а не «шумом мимо ленты».

**Story linking** (`app/processing/story_linker.py`) — решает задачу
«это то же событие, что было в прошлом прогоне, или новое?»:
у каждой Story хранится **нормализованный центроид** её embeddings
(`centroid_embedding`). Для нового кластера считается его собственный
центроид и сравнивается через `cosine_similarity` с центроидами недавних
(`STORY_MATCH_LOOKBACK_DAYS`) Story той же темы. При совпадении выше порога
(`STORY_MATCH_SIMILARITY_THRESHOLD = 0.72`) новые статьи становятся не новой
Story, а очередным `StoryUpdate` существующей, а центроид пересчитывается
(`merge_centroid`) **с учётом прежнего размера кластера** (взвешенное
среднее, а не простое перезаписывание) — это позволяет одному событию
«жить» и пополняться новостями между разными запусками discovery, а не
дробиться на дубликаты историй при каждом новом прогоне.

**Story topics** (`app/processing/story_topics.py`) — размечает Story
тегами из фиксированного справочника `canonical_topics` через сравнение
embedding текста Story с embeddings названий тем (`STORY_TOPIC_MIN_SIMILARITY
= 0.22`), берёт до `STORY_TOPIC_MAX_LABELS = 3` тем.

### 5.4. AI-обработка текста: перевод и summary (OpenCode)

`app/opencode_runner.py` — вызывает OpenCode CLI как **subprocess**
(не отдельный HTTP-сервис) с таймаутом `OPENCODE_TIMEOUT_SECONDS = 180` и
до `OPENCODE_MAX_ATTEMPTS = 2` попыток; модель задаётся строкой
`provider/model` в `OPENCODE_MODEL`. Используется для:

- перевода текста статьи на русский (`app/translation.py`);
- summary отдельной статьи (`app/article_summarization.py`) —
  `summary_generated_by` в `articles` различает экстрактивный summary
  (`extractive`, дешёвый fallback) и AI-сгенерированный;
- итогового summary Story (`app/pipeline.py::_summarize_stories`) — сводит
  несколько статей одного события в единый связный текст, ограничено
  `max_stories_to_summarize` и `max_articles_per_story` за прогон именно
  из-за стоимости subprocess-вызова.

Формат промпта/инструкции для OpenCode вынесен в отдельный skill-файл
`.opencode/skills/news-event-summary/SKILL.md`, а не хардкожен в Python —
это позволяет менять поведение AI-summary без релиза кода.

Есть также самостоятельный HTTP-эндпоинт `POST /summarize-news`
(см. `News_Agent_Service.md`) — принимает список статей напрямую (в том
числе в «сыром» формате ответа NewsAPI/TheNewsAPI/Tavily/Google-Bing search,
которые нормализуются перед вызовом OpenCode) и возвращает готовый текстовый
дайджест по топ-событиям без сохранения в БД.

---

## 6. Персонализация ленты

### 6.1. Interest Score — неявный сигнал по одной Story

`app/personalization.py::compute_interest_score(action: UserAction)`:

взвешенная **сумма независимых сигналов** одного `UserAction`
(пользователь может одновременно лайкнуть, добавить в закладки и дочитать
один и тот же материал — сигналы не исключают друг друга):

| Сигнал | Условие | Вес (settings) |
|---|---|---|
| лайк | `liked` | `INTEREST_SCORE_LIKE = 5` |
| дизлайк | `disliked` | `INTEREST_SCORE_DISLIKE = -5` |
| закладка | `bookmarked` | `INTEREST_SCORE_BOOKMARK = 3` |
| дочитал | `opened` и `scroll_depth ≥ INTEREST_SCORE_COMPLETION_SCROLL_DEPTH (0.85)` | `INTEREST_SCORE_COMPLETED_READ = 2` |
| сразу закрыл | прогресс отправлен, `read_time ≤ 3с` и `scroll_depth ≤ 0.15` | `INTEREST_SCORE_QUICK_CLOSE = -2` |

Затем, если `INTEREST_SCORE_DECAY_ENABLED`, сумма домножается на
экспоненциальное затухание по времени последнего действия
(`updated_at`, half-life = `INTEREST_SCORE_DECAY_HALF_LIFE_HOURS = 168` ч,
т.е. неделя) — вовлечённость месячной давности не должна значить столько же,
сколько вчерашняя.

### 6.2. Итоговая формула ранжирования — compute_personalized_score

Используется для сортировки `GET /stories`. Комбинирует **четыре независимых
сигнала**, каждый со своим весом (`PERSONALIZATION_WEIGHT_*`, сумма весов не
обязана равняться 1 — это относительная важность компонент, не проценты):

```
score = W_explicit  * explicit
      + W_interest  * interest
      + W_freshness * freshness
      + W_relevance * trust_score
```

**explicit** — явное предпочтение пользователя к топику, приведшему к этой
Story. Не бинарный сигнал, а один из двух осознанных уровней:

- `UserTrigger` («следить за темой») — самый сильный сигнал, полный вес `1.0`;
- простая подписка на топик в ленте (`UserTopic`) без триггера — слабее:
  `PERSONALIZATION_EXPLICIT_SUBSCRIBED_SCORE` (< 1.0).

Если у пользователя есть и подписка, и триггер на один топик — они **не
складываются** (это один и тот же по сути сигнал, «мне интересна эта тема»),
берётся максимум, то есть `1.0`.

**interest** — среднее... точнее, **максимум** Interest Score пользователя
по `canonical_topics` этой Story (не среднее — одной действительно интересной
темы из нескольких у Story достаточно, чтобы поднять её в ленте; усреднение
размыло бы сигнал не относящимися к делу темами). Нормализуется в `[-1, 1]`
по правдоподобному максимуму (`лайк + дочитывание`), чтобы масштаб был
сопоставим с остальными тремя сигналами (тоже примерно `[0, 1]`).

**freshness** — экспоненциальное затухание по `published_at`:
`0.5 ** (age_hours / PERSONALIZATION_FRESHNESS_HALF_LIFE_HOURS)`,
half-life по умолчанию 18 часов; `age_hours` клэмпится к нулю (защита от
рассинхрона часов/будущего `published_at`, чтобы freshness никогда не
превышал `1.0`).

**relevance** — достоверность Story (`story_trust_score`, уже в `[0, 1]`),
считается по числу независимых источников и их согласованности.

Финальная сортировка ленты — по `personalized_score` **как основному ключу**,
`published_at` и `importance_score` — как разрыв ничьих
(`docs/ai5-integration.md`: раньше сортировка была в первую очередь по дате,
importance — вторичным сигналом; текущая версия делает `personalized_score`
главным ключом).

### 6.3. Trigger Engine — явные уведомления

```text
Story получила новый StoryUpdate
        ↓
Topic сюжета == topic, на который подписан UserTrigger?
        ↓ да
создаётся Notification (идемпотентно — не дублируется на повторный прогон)
```

Сопоставление — **прямое сравнение `topic_id`** (тот же id, что уже
привязан к Story при discovery-прогоне под этим топиком), без
дополнительного NLP/keyword-сопоставления по заголовкам. `Notification`
хранит отдельно `read_at` (пользователь открыл список уведомлений) и
`clicked_at` (реально перешёл к Story) — второе нужно, чтобы измерять,
работает ли Trigger Engine по существу, а не просто генерирует шум.

### 6.4. Digest Generator

PoC-версия внутри слоя персонализации (в проде — вынести в отдельный
сервис). **Без единого вызова LLM**: берёт топ Story по `importance_score`
среди русскоязычных статей за окно времени (тот же сигнал, что уже
используется в карточке `/stories`), опционально фильтруя по slug
`canonical_topics`, и сохраняет в `Digest.story_ids`. Типы: утренний,
вечерний, дневной/недельный по теме (`DIGEST_MORNING_HOUR`,
`DIGEST_EVENING_HOUR`, соответствующие `*_LOOKBACK_HOURS`). Контент — не
замороженный текст, а список id: `DigestRepository.stories_for_digest`
достаёт актуальные Story на момент запроса клиентом.

---

## 7. Аутентификация и авторизация

`app/security.py` + `app/api/main.py` (`/auth/*`):

1. `POST /auth/register` — хэширует пароль **Argon2** (`pwdlib.PasswordHash.recommended()`),
   сохраняет только хэш, сразу создаёт сессию (access + refresh).
2. `POST /auth/login` — проверка `verify_password` (отдельно защита от
   старых demo-аккаунтов: их hash начинается с `"!"` и заведомо не пройдёт
   верификацию, что переводит такие аккаунты на парольную схему при первой
   реальной регистрации с тем же email).
3. Access JWT: `HS256`, короткий TTL (`ACCESS_TOKEN_EXPIRE_MINUTES = 20`),
   claims включают `sub` (user id), `iss`, `iat`, `exp`, `type: "access"`,
   `jti` (случайный, `secrets.token_urlsafe`).
4. Refresh-токен: случайный секрет, отдаётся клиенту только в
   `HttpOnly` cookie (`REFRESH_COOKIE_NAME`), в БД хранится **SHA256 хэш**,
   а не сам токен (та же логика, что и для пароля — компрометация БД не
   даёт готовых токенов); TTL `REFRESH_TOKEN_EXPIRE_DAYS = 30`.
5. `POST /auth/refresh` — **ротация**: старый refresh-токен помечается
   `revoked_at`, выдаётся новый; повторное использование уже отозванного
   токена не проходит (защита от replay после кражи cookie).
6. `POST /auth/logout` / `/auth/logout-all` — отзыв одной или всех сессий
   пользователя.
7. `COOKIE_SECURE` — на HTTPS-проде обязательно `true` (cookie не уйдёт по
   HTTP), для локальной разработки без TLS выставляется `false`.

Отдельно — production-guard в `Settings.validate_production_secrets`
(`app/config/settings.py`): если `JWT_SECRET` оставлен дефолтным значением
для разработки, приложение не даст себя поднять в проде с таким секретом.

---

## 8. Фоновые задачи и очередь

API **никогда** не выполняет discovery/ML внутри HTTP-процесса — это
осознанное архитектурное ограничение: тяжёлые операции (сетевые запросы к
десятку источников, скачивание страниц, embeddings, кластеризация,
subprocess-вызовы OpenCode) заняли бы секунды-минуты, что недопустимо для
синхронного HTTP-ответа.

```text
POST /topics/{id}/run → 202 { taskId, status: "queued" }
                        ↓
                  Redis lock (TOPIC_JOB_LOCK_SECONDS = 1800) — не даёт
                  запустить сбор по одному и тому же топику дважды
                  одновременно
                        ↓
                  Celery task в контейнере worker
                        ↓
GET /jobs/{taskId} → pending | started | success | failure (+ фаза/процент)
```

Celery worker подтверждает задачу **после** выполнения (`acks_late`) — если
процесс упадёт посреди тяжёлой задачи, она не потеряется, а будет повторно
взята другим воркером; `worker_prefetch_multiplier=1` — воркер обрабатывает
по одной тяжёлой задаче за раз, не забирая из очереди задачи впрок (иначе
одна ML-задача блокировала бы прогресс остальных, уже находящихся у него в
буфере). Периодического планировщика по умолчанию нет
(`ENABLE_SCHEDULER=false`) — весь сбор запускается вручную пользователем/
оператором; опциональный `AsyncIOScheduler` (`app/scheduler.py`) сохранён из
более раннего решения (`AI-5`) и включается явно.

---

## 9. API — сводная таблица эндпоинтов

Все эндпоинты, кроме `/health*`, требуют внутренний `X-API-Key`;
пользовательские данные дополнительно требуют `Authorization: Bearer <JWT>`.

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/auth/register` | регистрация |
| POST | `/auth/login` | вход, access + refresh |
| POST | `/auth/refresh` | ротация сессии |
| POST | `/auth/logout` / `/auth/logout-all` | выход из одной/всех сессий |
| GET | `/auth/me` | текущий пользователь |
| PUT | `/auth/password` | смена пароля |
| GET/POST | `/topics` | список / создание тем |
| DELETE | `/topics/{id}` | удалить свою тему |
| POST/DELETE | `/topics/{id}/subscribe` | подписка на топик в ленте |
| POST | `/topics/{id}/run` | ручной запуск сбора (202 + taskId) |
| GET | `/topics/{id}/sources` | источники, привязанные к теме |
| GET | `/jobs/{taskId}` | статус Celery-задачи |
| POST | `/discovery/search` | разовый поиск без привязки к теме (202 + taskId) |
| GET | `/discovery/search/{taskId}` | статус разового поиска |
| GET | `/news` | лента статей, фильтры (`topic`, `q`, `source`, `dateFrom/To`, `sort`), пагинация |
| GET | `/news/{id}` | одна статья |
| POST/DELETE | `/news/{id}/read` | статус прочтения статьи |
| GET | `/articles`, `/articles/{id}` | «сырой» доступ к русскоязычным статьям |
| GET | `/stories` | персонализированная лента сюжетов (см. §6.2) |
| GET | `/stories/{id}` | сюжет целиком: AI-summary + все статьи |
| POST | `/stories/{id}/read` | пометить последнее обновление сюжета прочитанным (каскадно закрывает и более ранние) |
| GET/POST | `/stories/{id}/actions` | текущий `UserAction` / частичное обновление вовлечённости (Interest Score) |
| GET | `/search` | семантический поиск через Qdrant |
| POST | `/triggers`, GET `/triggers`, DELETE `/triggers/{id}` | «следить за темой» |
| GET | `/notifications` | список уведомлений |
| POST | `/notifications/{id}/read` / `/click` | отметки взаимодействия |
| GET | `/notifications/stats` | агрегированная статистика вовлечённости в уведомления |
| GET | `/digests/{type}/latest` | последний собранный дайджест |
| POST | `/summarize-news` | одноразовая AI-сводка по присланному списку статей (без сохранения) |
| GET | `/health`, `/health/live` | проверка живости и зависимостей (Postgres/Redis/Qdrant) |

В development доступен Swagger (`/docs`); в production Swagger и ReDoc
отключены намеренно (не раскрывать схему API наружу).

---

## 10. Тестирование и качество кода

- `pytest` — на момент последнего прогона 182 пройденных теста;
  покрывают формулу персонализации (`test_personalization_formula.py`),
  Interest Score (`test_personalization.py`), кластеризацию, story-linking,
  discovery-клиенты (с замоканными HTTP-ответами), авторизацию,
  source quality и др.
- `ruff check` / `ruff format --check` — линтинг и единый стиль кода перед
  коммитом.
- `python -m compileall` — синтаксическая проверка всего дерева перед push.
- Alembic-миграции проверяются `alembic upgrade head` на копии рабочей БД
  перед выкаткой; изменённая уже применённая ревизия не переписывается —
  только новая ревизия поверх.


## 11. Инфраструктура и деплой

`docker-compose.yml` поднимает весь стенд одной командой:

| Сервис | Роль | Порт наружу |
|---|---|---|
| `frontend` | Vue 3 SPA + Nginx reverse proxy, добавляет `X-API-Key` | `8080` |
| `api` | FastAPI, короткие HTTP-запросы | `8000` |
| `worker` | Celery, тяжёлые discovery/ML-задачи | нет (внутренний) |
| `postgres` | основная БД | нет (внутренняя сеть) |
| `redis` | broker, lock, кэш | нет |
| `qdrant` | векторный индекс | нет |
| `miniflux` | опциональный RSS-агрегатор как ещё один discovery-источник | нет |

API и worker используют **один и тот же образ**, но разные команды запуска.
PostgreSQL/Redis/Qdrant видны только во внутренней Docker-сети — наружу
выставлены исключительно `frontend` и `api`.

Перед стартом API **сам применяет** Alembic-миграции; если миграция падает,
API не поднимается вовсе — это защищает от работы поверх несовместимой
схемы БД. Резервное копирование — `pg_dump -Fc`, автоматизировано
`scripts/backup.sh` (ежедневный cron, retention по умолчанию 14 дней,
контроль целостности через `pg_restore --list` и SHA-256 checksum).

---

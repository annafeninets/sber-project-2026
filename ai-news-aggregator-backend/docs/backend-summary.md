# AI News Aggregator. Реализация бэкенда
---

Документ описывает бэкенд проекта «AI News Aggregator»: архитектуру, модель
данных, полный цикл обработки новости, ML/NLP-компоненты, фильтрацию и
контроль качества источников, персонализацию, авторизацию, API и
инфраструктуру.
---

## 1. Что делает система

Бэкенд собирает новости из нескольких источников (RSS, поисковые/news API),
**фильтрует** найденное (домены, кликбейт, шаблонный спам, релевантность
запросу), скачивает и извлекает текст статьи, определяет язык и переводит на
русский, устраняет дубликаты, строит векторные embeddings, группирует статьи
в единые события («сюжеты», Story) через кластеризацию, доразмечает эти
сюжеты темами и генерирует их краткое AI-summary, а затем отдаёт
персонализированную ленту через FastAPI: с учётом явных подписок
пользователя, его неявного поведения (лайки/дочитывания/закладки), свежести
и достоверности материала. Качество источников при этом не статично —
система сама копит статистику по каждому домену/типу источника и умеет
(опционально) автоматически временно исключать те, что систематически не
извлекаются.

---

## 2. Технологический стек

| Слой | Технология |
|---|---|
| HTTP API | FastAPI (Python), Uvicorn |
| Очередь фоновых задач | Celery + Redis (broker и cache); для одноразового поиска — FastAPI `BackgroundTasks` + Redis-backed `TaskStore` (см. §5.1.2) |
| Основная БД | PostgreSQL + SQLAlchemy (репозитории) + Alembic-миграции |
| Векторный индекс | Qdrant |
| Embeddings | `BAAI/bge-m3` (sentence-transformers) — используется и для кластеризации, и для relevance-фильтра, и для тегирования тем |
| Извлечение текста статьи | `trafilatura` |
| NER / ключевые слова | spaCy (`ru_core_news_sm`) + KeyBERT (на базе уже загруженной BGE-M3) |
| Перевод и AI-summary | OpenCode CLI (запускается как subprocess, модель задаётся `OPENCODE_MODEL`) |
| Кластеризация | scikit-learn `DBSCAN` по косинусному расстоянию embeddings + time gate |
| Фильтрация источников | собственные модули: `app/discovery/domains.py`, `app/discovery/clickbait.py`, relevance-фильтр на embeddings |
| Аутентификация | Argon2-хэш пароля (`pwdlib`), JWT access-токен, ротируемый refresh-токен в `HttpOnly`-cookie |
| Контейнеризация | Docker Compose: `api`, `worker`, `frontend` (Nginx + Vue 3 SPA), `postgres`, `redis`, `qdrant`, опционально `miniflux` |
| Тесты | pytest (**191** тестов на момент написания), `ruff` для линтинга/форматирования |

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
Redis (broker/cache/lock/task-status) ◄────► Celery worker (app/worker.py)
                                     │
                                     ▼
   app/discovery/clients/service.py: source.fetch() × N →
       denylist → clickbait → template-spam → relevance-filter →
   app/pipeline.py: download → extract → language detect →
       translation → dedup → save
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
| `app/discovery` | получение ссылок/метаданных из внешних источников **и их фильтрация** (denylist/clickbait/spam/relevance) | запись в БД |
| `app/ingestion` | скачивание, извлечение текста, язык, перевод, дедупликация, обогащение | HTTP-эндпоинты |
| `app/processing` | embeddings, кластеризация, NER, ключевые слова, story-linking, тегирование тем | пользовательские права |
| `app/storage` | клиенты хранилищ и репозитории (в т.ч. `source_quality_repository.py`) | бизнес-оркестрация |
| `app/pipeline.py` | порядок полного цикла сбора, `story_trust_score`, авто-действия по качеству источников | детали конкретного API-провайдера |
| `app/tasks.py` | Redis-backed `TaskStore` для `/discovery/search` | Celery-специфика |
| `app/worker.py` | Celery-задачи (`/topics/{id}/run`) | периодическое расписание (его нет) |
| `app/personalization.py` | формула ранжирования ленты | доступ к БД |
| `app/trigger_engine.py` | уведомления по подпискам-триггерам | NLP-сопоставление |
| `app/digest_generator.py` | сборка дайджестов без LLM | генерация текста |

Это разделение — сознательное архитектурное решение: **discovery полностью
изолирован** от ingestion/ML/БД/очереди/API (см. `docs/discovery-provider.md`).
Источник новостей обязан вернуть нормализованный список словарей и не имеет
права сам писать в PostgreSQL или Qdrant. Фильтрация тоже живёт в
`app/discovery` — это ещё одна причина, по которой источник остаётся тонким:
вся логика «отбросить/оставить» одна на всех источников, а не размазана по
клиентам каждого API.

### Модель безопасности — два независимых уровня

1. `X-API-Key` — подтверждает, что запрос прошёл через доверенный reverse
   proxy (Nginx добавляет его автоматически, браузер о нём не знает).
2. Bearer JWT — идентифицирует конкретного пользователя и используется для
   проверки владения ресурсом.

`X-API-Key` **не является** пользовательской авторизацией — это отдельный
периметр, который нельзя путать с аутентификацией пользователя.

---

## 4. Модель данных (PostgreSQL, SQLAlchemy 2.0 style)

### 4.1. Контент

**`articles`** — отдельная статья с одного источника.
`url` (уникален), `title`, `content`, `summary`, `language` /
`original_language`, `authors` (JSON), `published_date`, `source`,
`source_type`, `hash` (SHA256 содержимого, уникален), `embedding_id`,
`importance_score`, `summary_generated_by` (`extractive` / AI), `keywords`
(JSON-список), `entities` (JSON, NER), `search_vector` — **STORED generated
column** Postgres (`TSVECTOR`), пересчитывается СУБД автоматически при
`INSERT`/`UPDATE` `title`/`summary`/`content` и используется для
полнотекстового поиска; на SQLite (юнит-тесты) рендерится как обычный
`TEXT`.

**`stories`** — событие: объединение нескольких статей об одном и том же.
`cluster_id` (уникален), `centroid`/`centroid_embedding`, `article_count`,
`topic_id`.

**`story_updates`** — «батч» сюжета: статьи, добавленные к Story за один
конкретный прогон discovery, плюс summary, составленное **только** из них.
**Story — постоянна, StoryUpdate — то, что пользователь реально читает.**

**`story_update_reads`** — прочитанные `StoryUpdate` (без `DELETE`).

**`topic_articles`**, **`story_articles`**, **`story_update_articles`** —
связующие many-to-many таблицы.

### 4.2. Пользователи, темы, доступ

**`users`** — `email` (уникален), `password_hash` (Argon2 через `pwdlib`).

**`topics`** — discovery-запрос (`query`), системный или пользовательский
(`is_system`, `owner_id`), `UniqueConstraint(owner_id, query)`.

**`user_topics`** — подписка пользователя на топик (то, что видно в ленте).

**`user_triggers`** — «следить за: OpenAI / NVIDIA / Ukraine» — отдельная
от `user_topics` таблица. `UniqueConstraint(user_id, topic_id)`.

**`refresh_tokens`** — хранится **SHA256 хэш** refresh-токена.

**`user_reads`** — прочитанные статьи (с `DELETE`).

### 4.3. Персонализация и вовлечённость

**`user_actions`** — агрегированное состояние вовлечённости пользователя в
конкретную Story: `opened`, `read_time_seconds`, `scroll_depth` (максимум),
`progress_reported`, `liked`, `disliked`, `bookmarked`, `shared`,
`opened_source`.

**`canonical_topics`** — фиксированный справочник тем (не растёт сам).

**`story_topics`** — мульти-лейбл разметка Story.

**`notifications`** — `read_at` и отдельно `clicked_at`.

**`digests`** — `story_ids` хранит порядок id, не замороженный контент.

**`source_quality_samples`** — телеметрия по **каждой** попытке извлечь
текст статьи (домен, `source_type`, исход: `success`/`too_short`/`failed`,
длина текста, `language_unknown`). Это фактическая основа для §5.1.1 ниже —
не отдельная фича, а низлежащий журнал, на котором стоит вся автоматика
качества источников.

---

## 5. Полный цикл обработки одной новости

Единая точка входа — `app/pipeline.py::run_discovery_cycle`, вызывается из
трёх мест: CLI-фоновый прогон, `POST /discovery/search` (разовый поиск) и
ручной запуск темы `POST /topics/{id}/run` (через Celery worker).

```text
1. discovering   → DiscoveryService.discover(query, limit) —
                    источники + вся цепочка фильтров (§5.1.1)
2. extracting    → process_articles(): download + trafilatura extraction,
                    отбрасывает статьи короче MIN_ARTICLE_TEXT_LENGTH
3. (язык/перевод)→ language detection; если язык ≠ ru → перевод через OpenCode
4. dedup         → по URL (unique) и по SHA256 контента (unique)
5. save          → Article в PostgreSQL; русскоязычные статьи публикуются
                    в ленте СРАЗУ, не дожидаясь остального обогащения
6. matching      → привязка найденных статей к Topic (TopicArticle)
7. indexing      → BGE-M3 embedding одной пачкой (batch) на все новые статьи
8. clustering    → DBSCAN (cosine distance) + time gate группирует статьи в Story
9. story-linking → сравнение центроида нового кластера с недавними Story
10. topic-tagging→ classify_story_topics: Story размечается CanonicalTopic
11. triggers     → Trigger Engine создаёт Notification подписанным пользователям
12. importance   → _update_article_importance: coverage + allowlist-бонус (§6.2)
13. source-quality→ _check_source_quality: агрегированная статистика за окно,
                    при включённой автоматике — временный auto-denylist/demote
14. summarizing  → OpenCode: AI-summary для 1–2 крупнейших сюжетов за прогон
15. complete     → 100%, GET /jobs/{taskId} → success
```

Каждая фаза репортит прогресс через `progress_callback` — фронтенд опрашивает
`GET /jobs/{taskId}` и получает `phase`, `percent`, текст.

### 5.1. Discovery — источники и фильтрация

Единый контракт (`app/discovery/base.py`):

```python
class DiscoverySource(ABC):
    async def fetch(self, query: str | None = None, limit: int = 100) -> list[dict]: ...
    @property
    def source_type(self) -> SourceType: ...
```

Подключённые провайдеры (`app/discovery/clients/`): RSS (лента `lenta.ru`,
`rbc.ru`, BBC, NYT World), Miniflux, Tavily, Serper, You.com, SearchAPI,
Brave, TheNewsAPI, Currents, MediaCloud — 10 источников, оркеструются
`DiscoveryService.discover()` (`app/discovery/clients/service.py`).

`query=None` — «фоновый» режим: только источники-фиды (RSS/Miniflux/
MediaCloud с wildcard) отдают последние новости, поисковые движки себя
пропускают. `query="..."` — целевой поиск: поисковые движки реально ищут по
запросу.

Источники опрашиваются **параллельно** (`asyncio.gather`), с таймаутом
`SOURCE_TIMEOUT_SECONDS = 30` на каждый — упавший или зависший источник не
блокирует остальные и просто отдаёт пустой список.

#### 5.1.1. Конвейер фильтрации — до того, как статья дойдёт до скачивания

Это отдельный, последовательный набор фильтров внутри `discover()`,
**применяется к сырым результатам источников, до `trafilatura`-извлечения
полного текста** — соответственно, дёшев (работает по title/URL/description,
не по полному тексту страницы). Порядок фильтров в коде именно такой:

**1. Domain denylist/allowlist** (`app/discovery/domains.py` +
`settings.SOURCE_DOMAIN_DENYLIST/ALLOWLIST`, `,`-разделённый список доменов
в `.env`). `denylist` объединяется с динамическим авто-denylist из Redis
(см. пункт 5 ниже), если `SOURCE_QUALITY_AUTO_ACTION_ENABLED`. Домены из
`denylist` отбрасываются сразу при дедупликации по URL, ещё до остальных
фильтров — самый дешёвый и самый ранний отсев. `allowlist` здесь не
участвует напрямую (см. §6.2 — он даёт бонус к `importance_score` позже, а
не защищает статьи от остальных фильтров).

**2. Clickbait-заголовок** (`app/discovery/clickbait.py::is_clickbait_title`,
`CLICKBAIT_TITLE_FILTER_ENABLED`). Дешёвая regex-эвристика по заголовку —
работает **до** скачивания. Три независимых сигнала:
- избыточная пунктуация (`!!`, `??` — два и более подряд);
- набор характерных кликбейт-оборотов на русском и английском («вы не
  поверите», «шок:», «doctors hate this», «you won't believe» и т.п.,
  regex-список);
- капслок больше 70% букв в заголовке (`_caps_ratio`, считается только если
  в заголовке ≥ 8 буквенных символов — короткие заголовки капслоком не
  штрафуются, слишком шумный сигнал).

**3. Template-spam по домену** (`find_templated_domains`,
`TEMPLATE_SPAM_FILTER_ENABLED`). Отдельная проблема от кликбейта: домен,
который в одном прогоне приносит `TEMPLATE_SPAM_MIN_ARTICLES` (по умолчанию
4) и больше статей с почти одинаковой структурой заголовка — характерный
паттерн финансовых/спам-агрегаторов вроде «X to release earnings on
Tuesday» под разные компании. Сравнение — по overlap coefficient множеств
слов заголовков (пересечение, делённое на **меньшее** множество, не на
объединение как в Jaccard) — специально выбран overlap, а не Jaccard: два
шаблонных заголовка обычно отличаются 1–2 словами (название компании/дата),
и Jaccard через объединение излишне наказывает именно за эти различающиеся
слова, хотя весь остальной «скелет» заголовка идентичен. При среднем
overlap ≥ `TEMPLATE_SPAM_MIN_SIMILARITY` (0.55) домен целиком исключается
из этого прогона.

**4. Relevance-фильтр для generic-поиска** (`_filter_by_relevance`,
`RELEVANCE_FILTER_ENABLED`, применяется только если `query` задан). Отдельно
от трёх предыдущих: применяется **только** к статьям от
`GENERIC_SEARCH_SOURCE_TYPES` (SearchApi/Tavily/Serper/Brave/You.com) — эти
источники ищут по ключевым словам без гарантии тематической близости и были
основным источником «нерелевантных» статей в выдаче. Механика: embedding
`title + description` каждой такой статьи сравнивается косинусной близостью
с embedding самого `query`; ниже `RELEVANCE_MIN_SIMILARITY` (0.28) — статья
отбрасывается. Отдельная защита от ложного срабатывания: если `query`
короче ~10 символов, BGE-M3 не строит для него содержательный embedding
(нулевой вектор-заглушка) — в этом случае фильтр **пропускает всё**, чтобы
не отбросить весь generic-поиск из-за невозможности посчитать похожесть, а
не из-за реальной нерелевантности.

Статьи, отброшенные этим фильтром, **не** попадают в `source_quality_samples`
— «нерелевантно запросу» и «домен плохо извлекается» два независимых
сигнала: источник, который иногда приносит статьи не по теме, может при
этом прекрасно извлекать полный текст, и смешивание сигналов занизило бы
его `extraction_success_rate` за то, что не имеет отношения к качеству
извлечения.

**5. Автоматический (опциональный) auto-denylist/auto-demote по
накопленной статистике** — замыкает контур обратной связи: `_check_source_quality`
(`app/pipeline.py`, выполняется в конце каждого `run_discovery_cycle`, но
throttled Redis-локом на `SOURCE_QUALITY_CHECK_COOLDOWN_HOURS` = 24ч, чтобы
не пересчитывать одно и то же на каждом обычном прогоне) агрегирует
`source_quality_samples` за `SOURCE_QUALITY_LOOKBACK_DAYS` (14 дней), и для
доменов/`source_type`, у которых `extraction_success_rate` ниже
`SOURCE_QUALITY_MIN_SUCCESS_RATE` (30%) при достаточном числе сэмплов
(`SOURCE_QUALITY_MIN_SAMPLES` = 20 — меньше не доверяем проценту, 2 неудачи
из 2 не значат «источник плохой»), пишет `WARNING` в лог. Если
`SOURCE_QUALITY_AUTO_ACTION_ENABLED=true` (по умолчанию выключено —
осознанно консервативный дефолт), это не просто лог: плохие домены
временно уходят в Redis-хранимый `auto_denylisted_domains` (пересекается
со статическим `SOURCE_DOMAIN_DENYLIST` в discover()), а плохие
`source_type` — в `auto_demoted_source_types` (пересекается со статическим
`GENERIC_SEARCH_SOURCE_TYPES` при расчёте `importance_score`, см. §6.2).
Оба набора хранятся в Redis с TTL `SOURCE_QUALITY_AUTO_ACTION_TTL_HOURS`
(72ч) — **полной перезаписью** на каждом подтверждении, не накоплением:
действие держится ровно пока проблема продолжает подтверждаться на
очередной проверке и само истекает, если качество источника незаметно
восстановилось, а перепроверка почему-то не запускалась. Раньше это была
ручная процедура («прочитать WARNING в логе → вручную поправить `.env`»);
теперь можно включить полную автоматизацию одним флагом.

**6. Минимальная длина текста** (`MIN_ARTICLE_TEXT_LENGTH` = 150 символов,
`app/ingestion/pipeline.py::_download_and_extract_all`) — формально уже не
discovery-фильтр, а следующий этап (extracting), но логически завершает
цепочку отсева: статья, прошедшая все фильтры выше, всё равно скачивается и
проверяется на длину извлечённого текста — и после `trafilatura`, и после
RSS-фолбэка. Короткий/пустой текст почти всегда значит, что извлечение не
удалось (paywall, JS-рендеринг, антибот-страница). Именно на этом шаге
пишется `source_quality_samples` с исходом `too_short`/`failed`/`success` —
топливо для пункта 5.

Итоговый лог одного прогона по каждому источнику: `"Source X contributed N
unique articles (total fetched: M, skipped K denylisted)"` — сразу видно,
сколько источник принёс и сколько из этого отсеялось на уровне denylist.

#### 5.1.2. Два разных механизма фоновых задач

Важная архитектурная деталь, которую легко упустить: в проекте **два
независимых способа** уводить discovery в фон, для разных эндпоинтов:

| | `POST /topics/{id}/run` | `POST /discovery/search` |
|---|---|---|
| Исполнитель | Celery worker (отдельный контейнер) | FastAPI `BackgroundTasks` (тот же процесс API) |
| Блокировка от дублей | Redis-lock на `topic_id` (`TOPIC_JOB_LOCK_SECONDS`) | нет — каждый вызов создаёт новую задачу |
| Хранилище статуса | Celery result backend | `app/tasks.py::TaskStore` — свой минимальный стейт-машин (`pending → running → done/failed`) поверх `redis_client.set_task_status/get_task_status`, TTL `DISCOVERY_SEARCH_TASK_TTL_SECONDS` (1ч) |
| Зачем разделены | Периодически перезапускаемая, тяжёлая, привязанная к теме задача | Разовый, «попробовать сейчас» поиск без создания темы |

`TaskStore` специально сделан на Redis, а не на словаре в памяти процесса —
в комментарии к `app/tasks.py` явно объясняется, почему: раньше это был
словарь в памяти, который терялся при рестарте `uvicorn` и не работал бы
корректно с несколькими репликами API (воркер, принявший `POST`, мог
оказаться не тем воркером, который примет последующий `GET` на статус).

### 5.2. Ingestion — извлечение, язык, перевод, обогащение

`app/ingestion/pipeline.py::process_articles`:

- **download + extract**: `trafilatura`, с фолбэком на RSS-описание, если
  извлечение не удалось;
- **min length reject**: см. §5.1.1, пункт 6;
- **language detection + translation**: если язык не `ru` → OpenCode;
- **dedup**: по `url` и по `hash` (SHA256 нормализованного содержимого);
- **enrichment**: `keywords` (KeyBERT, до 8) и `entities` (spaCy NER, до 10)
  — батчами (`_enrich_articles_batch`), не по одной статье;
- **source quality telemetry**: каждая попытка извлечения записывается в
  `source_quality_samples` — включая отброшенные (`too_short`/`failed`), не
  только успешные: именно отброшенные статьи — главный сигнал для §5.1.1.

### 5.3. Processing — embeddings, кластеризация, связывание сюжетов

**Embeddings** (`app/processing/embeddings.py`) — `BAAI/bge-m3` (1024),
батчем на все новые статьи прогона → Qdrant (`news_articles`).

**Кластеризация** (`app/processing/clustering.py`) — `DBSCAN`, `eps=0.32`,
`min_samples=2`, precomputed cosine distance matrix + **time gate**: пары
статей с разрывом публикации больше `STORY_CLUSTER_MAX_TIME_GAP_HOURS`
получают расстояние `1000.0` (≫ eps), чтобы не объединить в один кластер
семантически похожие, но не связанные по времени статьи. Статья без пары
после time gate — `label=-1`, шум для DBSCAN, но всё равно становится
Story-«синглтоном».

**Story linking** (`app/processing/story_linker.py`) — сравнение центроида
нового кластера с центроидами недавних (`STORY_MATCH_LOOKBACK_DAYS`) Story
той же темы; порог `STORY_MATCH_SIMILARITY_THRESHOLD = 0.72`; `merge_centroid`
— взвешенное среднее с учётом прежнего размера кластера.

**Story topics** (`app/processing/story_topics.py`) — `canonical_topics`,
`STORY_TOPIC_MIN_SIMILARITY = 0.22`, до `STORY_TOPIC_MAX_LABELS = 3`.

### 5.4. AI-обработка текста: перевод и summary (OpenCode)

`app/opencode_runner.py` — subprocess, `OPENCODE_TIMEOUT_SECONDS = 180`, до
`OPENCODE_MAX_ATTEMPTS = 2`. Перевод (`app/translation.py`), summary статьи
(`app/article_summarization.py`), итоговый summary Story
(`app/pipeline.py::_summarize_stories`, ограничено `max_stories_to_summarize`/
`max_articles_per_story`). Промпт вынесен в
`.opencode/skills/news-event-summary/SKILL.md`.

Отдельный эндпоинт `POST /summarize-news` — принимает статьи напрямую (в т.ч.
«сырой» формат NewsAPI/TheNewsAPI/Tavily/Google-Bing) и возвращает готовую
сводку без сохранения в БД.

---

## 6. Персонализация ленты

### 6.1. Пользовательское поведение → Interest Score

**Откуда берётся сигнал.** Клиент отправляет вовлечённость через
`GET/POST /stories/{id}/actions` — таблица `user_actions`, одна строка на
пару `(user_id, story_id)`, а не событийный лог отдельных действий.
`POST` — **частичное** обновление (`UserActionUpdateRequest`, все поля
опциональны): присылаются только изменившиеся поля, а не весь объект
целиком. Реальные поля запроса: `opened`, `readTimeSeconds`, `scrollDepth`
(0..1), `liked`, `disliked`, `bookmarked`, `shared`, `openedSource`.
Комментарий в схеме прямо описывает типичный паттерн клиента: `readTimeSeconds`
и `scrollDepth` обычно отправляются **вместе**, одним вызовом, на unmount
страницы истории (пользователь ушёл со страницы — в этот момент и шлём,
сколько он провёл времени и как далеко проскроллил).

**Семантика на уровне репозитория** (`UserActionRepository`,
`app/storage/repositories/user_action_repository.py`) — каждый `record_*`/
`set_*`-метод трогает только свои поля, не перезаписывая остальную
вовлечённость целиком:

- `record_open` — просто `opened = True`.
- `record_progress(read_time_seconds, scroll_depth)` — **берёт максимум** с
  уже сохранённым значением, не последнее присланное: несколько отдельных
  заходов в одну и ту же историю копят степень вовлечённости, а не
  перезаписываются более коротким повторным заходом. `scroll_depth`
  дополнительно клэмпится к `1.0` на случай, если фронтенд пришлёт больше
  (округление/баг измерения на клиенте). Заодно неявно выставляет
  `opened = True` и `progress_reported = True` — второе отдельно от
  `opened`, чтобы отличить «прогресс ещё не присылали» от «подтверждённо
  почти не читал» (это и есть флаг, который использует сигнал «сразу
  закрыл» в §6.2 — без него нулевой `read_time_seconds`/`scroll_depth` по
  умолчанию неотличим от того, что пользователь их просто не прислал).
- `set_liked`/`set_disliked` — **взаимоисключающие**: `liked=True`
  форсирует `disliked=False` и наоборот, на уровне репозитория, а не только
  подразумевается на фронтенде — нельзя оказаться одновременно и лайкнувшим,
  и дизлайкнувшим одну историю, даже если два запроса пришли в неудачном
  порядке.
- `set_bookmarked`/`set_shared`/`set_opened_source` — независимые флаги,
  ничего не форсируют.

Каждый метод обновляет `updated_at` — именно от него считается затухание
Interest Score во времени (§6.2).

**Interest Score одного действия** (`app/personalization.py::compute_interest_score`)
— взвешенная сумма независимых сигналов: лайк (+5), дизлайк (-5), закладка
(+3), дочитал при `scroll_depth ≥ 0.85` (+2), сразу закрыл при
`progress_reported=True`, `read_time ≤ 3с` и `scroll_depth ≤ 0.15` (-2).
Сигналы складываются, а не взаимоисключают друг друга (кроме
liked/disliked) — можно одновременно лайкнуть, добавить в закладки и
дочитать один и тот же материал. Затухание — экспоненциальное, half-life
168ч (неделя), поверх уже сохранённой суммы, не переписывая сам
`UserAction`.

**Два разных агрегата поверх одних и тех же `user_actions` — их легко
перепутать:**

- **`get_topic_affinity(user_id)`** — только **для текущего пользователя**,
  входит прямиком в формулу персонализации (`interest` в §6.2). Для каждой
  `canonical_topic_id`, с которой пользователь взаимодействовал,
  усредняет `compute_interest_score` по всем его `UserAction` на Story,
  отмеченные этой темой (Story обычно размечена несколькими темами сразу —
  действие пользователя учитывается в среднем каждой из них). Не
  нормализовано на этом уровне — сырое среднее сырых очков, нормализация в
  `[-1, 1]` происходит уже внутри `compute_personalized_score`.
- **`get_popularity_stats(story_ids)`** — агрегат **по всем пользователям**
  сразу (не только текущему): сколько раз открывали и суммарный Interest
  Score. Идёт в ответ `/stories` отдельным полем `popularity`, **не**
  влияет на `personalizedScore` — это про то, «насколько история вообще
  зашла аудитории», а не про персональные предпочтения конкретного
  пользователя. Явно отделено и от `importanceScore` в докстринге
  репозитория: `importanceScore` — про редакционное покрытие источниками
  (§6.2), `popularity` — про реальное поведение читателей.

### 6.2. Итоговая формула ранжирования — compute_personalized_score

```
score = W_explicit·explicit + W_interest·interest + W_freshness·freshness + W_relevance·trust_score
```

- **explicit** — `UserTrigger` даёт полный вес `1.0`; простая подписка
  (`UserTopic`) без триггера — `PERSONALIZATION_EXPLICIT_SUBSCRIBED_SCORE`
  (0.6); при обоих сразу — максимум, не сумма.
- **interest** — максимум Interest Score по `canonical_topics` этой Story,
  нормализован в `[-1, 1]`.
- **freshness** — `0.5 ** (age_hours / PERSONALIZATION_FRESHNESS_HALF_LIFE_HOURS)`,
  half-life 18ч.
- **relevance** — `story_trust_score`, уже в `[0, 1]`.

**Как считается `trust_score` (`app/pipeline.py::story_trust_score`)** — этот
кусок раньше был описан только как «достоверность по числу и согласованности
источников», без механики. На деле это доля статей Story, подтверждённых
**не** общим веб-поиском: `source_type not in GENERIC_SEARCH_SOURCE_TYPES`
(SearchApi/Tavily/Serper/Brave/You.com — те же пять типов, что и в
relevance-фильтре §5.1.1, но здесь работают на **другом** этапе — не отсев,
а понижение веса уже принятой статьи). `1.0` — все статьи от независимых
редакционных источников/фидов, `0.0` — только generic-поиск. Статьи с
`source_type=None` (сохранены до появления этой колонки) исключаются из
расчёта, а не трактуются как «плохой» источник — иначе старые Story получили
бы заниженную достоверность без вины источника; если известных
`source_type` вообще нет — нейтральные `0.5`, не занижаем и не завышаем.

**`importance_score`** (`_update_article_importance`, отдельный сигнал —
влияет на порядок внутри `/news`, а не на `/stories`) считается похоже, но
не идентично: базовая формула из покрытия (число статей и число уникальных
источников в Story), с потолком `1.0`; если **все** известные `source_type`
Story — «пониженные» (`GENERIC_SEARCH_SOURCE_TYPES`, плюс динамический
`auto_demoted_source_types` из §5.1.1, если включена автоматика), итоговая
важность урезается до `0.35`, независимо от покрытия; и наоборот — если
хотя бы один домен статьи из Story входит в `SOURCE_DOMAIN_ALLOWLIST`,
даётся прямой бонус `+0.15` (с тем же потолком `1.0`), **независимо от того,
какой discovery-источник этот домен на самом деле нашёл** — то есть
allowlist-домен, случайно найденный через generic-поиск, всё равно получает
кредит доверия за сам факт, что это заведомо надёжный домен.

### 6.3. Trigger Engine — явные уведомления

Story получила новый `StoryUpdate` → `topic_id` совпадает с `UserTrigger`?
→ создаётся `Notification` (идемпотентно). `read_at`/`clicked_at` раздельно.

### 6.4. Digest Generator

Без LLM: топ Story по `importance_score` среди русскоязычных статей за окно
(`StoryRepository.list_top_recent`, до `DIGEST_STORY_LIMIT` = 10 штук),
`Digest.story_ids` хранит порядок id, не замороженный текст —
`DigestRepository.stories_for_digest` на отдаче клиенту достаёт актуальные
Story с их уже готовым summary из `StoryUpdate`, а не то, что было на
момент генерации.

Типов дайджеста — **пять**, не два, каждый со своим окном и (опционально)
привязкой к `canonical_topic` (`app/digest_generator.py::DIGEST_CONFIGS`):

| `digest_type` | Заголовок | `canonical_topic` фильтр | Окно (`lookback_hours`) |
|---|---|---|---|
| `morning` | Утренний дайджест | нет (вся лента) | `DIGEST_MORNING_LOOKBACK_HOURS` (12ч) |
| `evening` | Вечерний дайджест | нет | `DIGEST_EVENING_LOOKBACK_HOURS` (12ч) |
| `ai_weekly` | AI за неделю | `ai` | `DIGEST_WEEKLY_TOPIC_LOOKBACK_HOURS` (168ч) |
| `politics_daily` | Политика сегодня | `politics` | `DIGEST_DAILY_TOPIC_LOOKBACK_HOURS` (24ч) |
| `economy_daily` | Экономика за сутки | `economy` | `DIGEST_DAILY_TOPIC_LOOKBACK_HOURS` (24ч) |

Если для типа за окно не нашлось ни одной подходящей Story — дайджест **не
сохраняется** вообще (`generate_digest` возвращает `None`): пустой дайджест
никого не интересует и не должен затирать предыдущий валидный
(`GET /digests/{type}/latest` в этом случае продолжит отдавать последний
реально собранный). `lookback_hours` для каждого типа читается из
`settings` лениво, через `lambda`, а не один раз при импорте модуля — чтобы
тесты и окружение могли переопределить настройку без перезагрузки модуля.

`generate_all_scheduled_digests(digest_types)` прогоняет `generate_digest`
по списку типов разом — единая точка входа для cron-джобы планировщика
(§8.1) — и возвращает `{digest_type: число_попавших_story}` для логирования.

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

`POST /topics/{id}/run` → Celery worker, Redis-lock `TOPIC_JOB_LOCK_SECONDS`
(1800с). `acks_late`, `worker_prefetch_multiplier=1`. Для
`POST /discovery/search` — отдельный механизм, см. §5.1.2.

### 8.1. APScheduler — периодический автозапуск (опционально)

Предыдущая версия документа упоминала это одной строкой («опциональный
`AsyncIOScheduler`, сохранён из более раннего решения, включается явно») —
на деле это полноценный, готовый к использованию планировщик
(`app/scheduler.py`), просто **выключенный по умолчанию**
(`ENABLE_SCHEDULER = False`). Когда включён — заводит в приложении **три**
периодических задачи:

| Job ID | Триггер | Что делает |
|---|---|---|
| `run_all_active_topics` | `interval`, каждые `DISCOVERY_SCHEDULE_HOURS` (6ч) | `run_all_active_topics()` — прогоняет `run_discovery_cycle` по **всем** активным (`only_active=True`) темам в базе подряд, `limit_per_topic=50` |
| `generate_morning_digests` | `cron`, час `DIGEST_MORNING_HOUR` (8:00), только если `DIGEST_GENERATION_ENABLED` | `generate_all_scheduled_digests(["morning", "politics_daily", "economy_daily", "ai_weekly"])` — четыре дайджеста одним утренним прогоном |
| `generate_evening_digest` | `cron`, час `DIGEST_EVENING_HOUR` (20:00), только если `DIGEST_GENERATION_ENABLED` | `generate_all_scheduled_digests(["evening"])` |

Технические детали реализации:

- **`AsyncIOScheduler`, не `BackgroundScheduler`** — намеренный выбор,
  объяснённый прямо в докстринге модуля: FastAPI/uvicorn уже крутит
  собственный event loop, и `AsyncIOScheduler` планирует корутины прямо в
  нём, без отдельных потоков — `run_all_active_topics`/
  `generate_all_scheduled_digests` можно передавать как есть, без обёрток
  `asyncio.run()` (для синхронной `generate_all_scheduled_digests`
  используется `asyncio.to_thread`, чтобы не блокировать event loop
  синхронными вызовами БД внутри).
- **`max_instances=1, coalesce=True`** на каждой задаче — если предыдущий
  прогон ещё не закончился (например, `run_all_active_topics` растянулся
  на несколько часов из-за большого числа тем) к моменту следующего тика,
  новый запуск не встаёт в очередь параллельно, а пропускается/схлопывается
  с уже идущим — не плодит параллельные, конкурирующие за Redis-lock
  прогоны одной и той же темы.
- **Жизненный цикл — через FastAPI `lifespan`**: `start_scheduler()`
  вызывается при старте приложения, `stop_scheduler()` (`shutdown(wait=False)`)
  — при остановке (`app/api/main.py::lifespan`). `start_scheduler()`
  безопасен к повторному вызову (`if scheduler.running: return`).

**Соотношение с Celery.** Планировщик не выполняет тяжёлую работу сам —
`run_all_active_topics()` вызывает тот же `run_discovery_cycle`, что и
ручной запуск через API, но **внутри процесса API** (через event loop
`AsyncIOScheduler`), а не через Celery worker. Это осознанный компромисс
PoC-уровня: для продакшена с несколькими репликами API это означало бы, что
задачу заведёт **каждая** реплика одновременно (никакой координации между
инстансами `AsyncIOScheduler` нет) — поэтому в текущей конфигурации
планировщик остаётся выключенным (`ENABLE_SCHEDULER=false`), а периодичность
обеспечивается вручную (оператором) или внешним cron/Celery Beat при
единственной реплике API.

**Замечание к точности документации.** В `app/pipeline.py::run_all_active_topics`
докстринг гласит: «Встроенного расписания у проекта нет; функция вызывается
только вручную» — это **устарело** относительно `app/scheduler.py`: при
`ENABLE_SCHEDULER=true` эта же функция вызывается автоматически по
интервалу. Не баг (планировщик по умолчанию выключен, поведение по
умолчанию докстрингу не противоречит), но стоит поправить комментарий при
следующей правке — сейчас код и комментарий описывают разные вещи в
зависимости от одного флага.

---

## 9. API — сводная таблица эндпоинтов

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout[-all]` | сессии |
| GET/PUT | `/auth/me`, `/auth/password` | профиль |
| GET/POST/DELETE | `/topics`, `/topics/{id}` | темы |
| POST/DELETE | `/topics/{id}/subscribe` | подписка на топик в ленте |
| POST | `/topics/{id}/run` | ручной запуск сбора (Celery, 202 + taskId) |
| GET | `/topics/{id}/sources` | источники, привязанные к теме |
| GET | `/jobs/{taskId}` | статус Celery-задачи |
| POST/GET | `/discovery/search[/{taskId}]` | разовый поиск (BackgroundTasks + Redis TaskStore, 202 + taskId) |
| GET | `/news[/{id}]`, POST/DELETE `/news/{id}/read` | лента статей, фильтры, статус прочтения |
| GET | `/articles[/{id}]` | «сырой» доступ к русскоязычным статьям |
| GET | `/stories[/{id}]`, POST `/stories/{id}/read` | персонализированная лента событий |
| GET/POST | `/stories/{id}/actions` | вовлечённость (Interest Score) |
| GET | `/search` | семантический поиск через Qdrant |
| POST/GET/DELETE | `/triggers[/{id}]` | «следить за темой» |
| GET | `/notifications`, POST `/notifications/{id}/read`/`/click` | уведомления |
| GET | `/notifications/stats` | статистика вовлечённости Trigger Engine |
| GET | `/digests/{type}/latest` | готовый дайджест |
| POST | `/summarize-news` | одноразовая AI-сводка без сохранения |
| GET | `/health`, `/health/live` | живость и зависимости |

В development доступен Swagger (`/docs`); в production отключён.

---

## 10. Тестирование и качество кода

- `pytest` — **191** тест-функция в 29 файлах на момент написания (было 182
  на предыдущей ревизии документа); новые файлы с момента прошлой версии —
  `test_article_enrichment.py` (батч NER/KeyBERT), `test_personalization_api.py`
  (эндпоинты триггеров/уведомлений/статистики), обновлены
  `test_pipeline.py` (батч-репеир embeddings), `test_story_update_persist.py`
  (batched `get_linked_article_ids`/`add_articles_to_story`).
- `ruff check` / `ruff format --check`, `python -m compileall`.
- Alembic: `alembic upgrade head` проверяется на копии БД перед выкаткой.

## 11. Инфраструктура и деплой

`docker-compose.yml`: `frontend` (8080), `api` (8000), `worker`,
`postgres`, `redis`, `qdrant`, опционально `miniflux`. API и worker — один
образ, разные команды запуска. Alembic-миграции применяются перед стартом
API. Бэкап — `pg_dump -Fc` через `scripts/backup.sh`.

---
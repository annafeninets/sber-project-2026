const FIXED_TOPICS = [
  { id: 't-tech', name: 'Технологии', slug: 'tehnologii', kind: 'fixed', subscribed: true },
  { id: 't-sport', name: 'Спорт', slug: 'sport', kind: 'fixed', subscribed: false },
  { id: 't-politics', name: 'Политика', slug: 'politika', kind: 'fixed', subscribed: true },
  { id: 't-science', name: 'Наука', slug: 'nauka', kind: 'fixed', subscribed: false },
  { id: 't-culture', name: 'Культура', slug: 'kultura', kind: 'fixed', subscribed: false },
]

let userTopics = [
  { id: 'u-1', name: 'Космос', slug: 'kosmos', kind: 'user', subscribed: true, ownerId: 'me' },
]

const NEWS_POOL = [
  {
    id: 'n-1', topicId: 't-tech', topic: { id: 't-tech', name: 'Технологии', slug: 'tehnologii' },
    title: 'Vue 3.5 представлен с улучшенной реактивностью',
    summary: 'Новая версия Vue приносит оптимизации производительности и улучшенный DX.',
    coverUrl: 'https://picsum.photos/seed/vue/800/400',
    publishedAt: '2026-07-14T09:30:00Z',
    source: 'Habr',
    read: false,
    body: [
      'Команда Vue анонсировала релиз версии 3.5, в которой реализована оптимизированная система реактивности на основе сигналов.',
      'Производительность обновления DOM выросла до 40% в сложных списках. Также добавлены новые хелперы для Composition API.',
      'Поддержка TypeScript улучшена: теперь типы для defineProps и defineEmits выводятся автоматически без ручных аннотаций.',
    ],
  },
  {
    id: 'n-2', topicId: 't-tech', topic: { id: 't-tech', name: 'Технологии', slug: 'tehnologii' },
    title: 'Vite обходит Webpack в бенчмарках сборки',
    summary: 'ESbuild-based bundler показывает двукратный прирост скорости.',
    coverUrl: 'https://picsum.photos/seed/vite/800/400',
    publishedAt: '2026-07-13T14:00:00Z',
    source: 'Dev.to',
    read: false,
    body: [
      'Vite, использующий esbuild для разработки и Rollup для продакшена, обходит Webpack в бенчмарках холодного старта.',
      'Разработчики отмечают время старта dev-сервера менее 1 секунды даже на крупных проектах.',
    ],
  },
  {
    id: 'n-3', topicId: 't-tech', topic: { id: 't-tech', name: 'Технологии', slug: 'tehnologii' },
    title: 'Naive UI выпустил версию 2.40 с новыми компонентами',
    summary: 'Добавлены NTreeSelect, NScrollbar improvements и тёмная тема по умолчанию.',
    coverUrl: null,
    publishedAt: '2026-07-12T08:15:00Z',
    source: 'GitHub',
    read: false,
    body: [
      'Naive UI 2.40 приносит новый компонент NTreeSelect для иерархического выбора.',
      'Улучшена производительность NDataTable при виртуальном скролле.',
    ],
  },
  {
    id: 'n-4', topicId: 't-politics', topic: { id: 't-politics', name: 'Политика', slug: 'politika' },
    title: 'Парламент принял закон о цифровой подписи',
    summary: 'Новый закон упрощает документооборот между бизнесом и государством.',
    coverUrl: 'https://picsum.photos/seed/politics/800/400',
    publishedAt: '2026-07-14T11:00:00Z',
    source: 'ТАСС',
    read: false,
    body: [
      'Государственная дума приняла в третьем чтении закон о расширении использования усиленной квалифицированной электронной подписи.',
      'Документооборот между бизнесом и госорганами будет полностью цифровым к концу 2026 года.',
    ],
  },
  {
    id: 'n-5', topicId: 't-politics', topic: { id: 't-politics', name: 'Политика', slug: 'politika' },
    title: 'Выборы в регионы назначены на сентябрь',
    summary: 'ЦИК утвердил график избирательных кампаний.',
    coverUrl: 'https://picsum.photos/seed/elections/800/400',
    publishedAt: '2026-07-13T16:30:00Z',
    source: 'РИА Новости',
    read: false,
    body: [
      'Центральная избирательная комиссия назначила единый день голосования на 13 сентября 2026 года.',
    ],
  },
  {
    id: 'n-6', topicId: 'u-1', topic: { id: 'u-1', name: 'Космос', slug: 'kosmos' },
    title: 'SpaceX успешно запустила Starship',
    summary: 'Очередной испытательный полёт прошёл без критических инцидентов.',
    coverUrl: 'https://picsum.photos/seed/spacex/800/400',
    publishedAt: '2026-07-14T07:45:00Z',
    source: 'N+1',
    read: false,
    body: [
      'SpaceX провела очередной испытательный полёт Starship. Ракета успешно отделилась от Super Heavy и совершила мягкую посадку.',
      'Это шестой испытательный запуск в 2026 году. Компания планирует начать орбитальные миссии к концу года.',
    ],
  },
  {
    id: 'n-7', topicId: 'u-1', topic: { id: 'u-1', name: 'Космос', slug: 'kosmos' },
    title: 'Телескоп Джеймс Уэбб открыл новую экзопланету',
    summary: 'Планета размером с Землю находится в обитаемой зоне красного карлика.',
    coverUrl: 'https://picsum.photos/seed/jwst/800/400',
    publishedAt: '2026-07-12T20:00:00Z',
    source: 'NASA',
    read: false,
    body: [
      'Космический телескоп Джеймс Уэбб зафиксировал наличие атмосферы у экзопланеты TOI-700d.',
      'Спектральный анализ показал следы водяного пара и углекислого газа, что делает планету кандидатом на наличие жидкой воды.',
    ],
  },
]

const delay = (ms) => new Promise((r) => setTimeout(r, ms))
const rand = (min, max) => Math.floor(Math.random() * (max - min + 1)) + min

function findNews(id) {
  return NEWS_POOL.find((x) => x.id === id)
}

function handleRequest(config) {
  const base = (config.baseURL || '').replace(/^\//, '').replace(/\/$/, '')
  const url = (config.url || '').replace(/^\//, '')
  const full = base ? `${base}/${url}` : url
  const method = (config.method || 'get').toLowerCase()
  const match = full.match(/^api\/(.*)$/)
  if (!match) return null
  const path = match[1]

  const ok = (data, status = 200) => ({
    data,
    status,
    statusText: status === 204 ? 'No Content' : 'OK',
    headers: {},
    config,
    request: {},
  })
  const err = (data, status) => ({
    response: { data, status, statusText: 'Error', headers: {}, config, request: {} },
    config,
    request: {},
    message: 'Request failed',
    isAxiosError: true,
  })

  // AUTH
  if (path === 'auth/login' && method === 'post') {
    return ok({ accessToken: 'mock-token-' + Date.now() })
  }
  if (path === 'auth/register' && method === 'post') {
    const body = typeof config.data === 'string' ? JSON.parse(config.data) : config.data || {}
    return ok({ id: 'mock-user-' + rand(100, 999), email: body.email }, 201)
  }
  if (path === 'auth/refresh' && method === 'post') {
    return ok({ accessToken: 'mock-token-' + Date.now() })
  }
  if (path === 'auth/logout' && method === 'post') {
    return ok(null, 204)
  }
  if (path === 'auth/me' && method === 'get') {
    return ok({ id: 'mock-user', email: 'demo@news.local', displayName: 'Demo User' })
  }

  // TOPICS
  if (path === 'topics' && method === 'get') {
    return ok([...FIXED_TOPICS, ...userTopics])
  }
  if (path === 'topics' && method === 'post') {
    const body = typeof config.data === 'string' ? JSON.parse(config.data) : config.data || {}
    const t = {
      id: 'u-' + rand(100, 999),
      name: body.name,
      slug: body.name.toLowerCase().replace(/\s+/g, '-'),
      kind: 'user',
      subscribed: true,
      ownerId: 'me',
    }
    userTopics.push(t)
    return ok(t, 201)
  }
  let m = path.match(/^topics\/(.+)$/)
  if (m) {
    const id = m[1]
    if (id.endsWith('/subscribe')) {
      const tid = id.replace('/subscribe', '')
      const topic = [...FIXED_TOPICS, ...userTopics].find((t) => t.id === tid)
      if (topic) topic.subscribed = method !== 'delete'
      return ok({ subscribed: method !== 'delete' })
    }
    if (method === 'delete') {
      userTopics = userTopics.filter((t) => t.id !== id)
      return ok(null, 204)
    }
  }

  // NEWS
  if (path === 'news' && method === 'get') {
    const params = config.params || {}
    const topic = params.topic
    const page = parseInt(params.page || '1', 10)
    const pageSize = parseInt(params.pageSize || '20', 10)
    const items = NEWS_POOL.filter((n) => n.topicId === topic)
    const start = (page - 1) * pageSize
    const slice = items.slice(start, start + pageSize)
    const hasMore = start + pageSize < items.length
    return ok({
      items: slice.map((n) => ({
        id: n.id, topicId: n.topicId, topic: n.topic,
        title: n.title, summary: n.summary, coverUrl: n.coverUrl,
        publishedAt: n.publishedAt, source: n.source, read: n.read,
      })),
      page, pageSize, total: items.length, hasMore,
    })
  }
  m = path.match(/^news\/(.+)$/)
  if (m) {
    const id = m[1]
    if (id.endsWith('/read')) {
      const nid = id.replace('/read', '')
      const n = findNews(nid)
      if (n) n.read = method !== 'delete'
      return ok({ read: method !== 'delete' })
    }
    if (method === 'get') {
      const n = findNews(id)
      if (n) return ok(n)
      return err({ error: { code: 'not_found', message: 'Новость не найдена' } }, 404)
    }
  }

  return err({ error: { code: 'mock_no_route', message: 'Mock: no route for ' + path } }, 404)
}

export function installMock(http) {
  http.defaults.adapter = async (config) => {
    await delay(rand(150, 400))
    const result = handleRequest(config)
    if (!result) {
      throw err({ error: { code: 'mock_error', message: 'Mock: unhandled request' } }, 500)
    }
    if (result.response) {
      const e = new Error('Mock request failed: ' + result.response.status)
      e.response = result.response
      e.config = config
      e.isAxiosError = true
      throw e
    }
    return result
  }
}

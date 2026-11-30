import { chat, isOffline, tool } from './api'
import type { ChatReply, Fields, Row } from './demo'
import './style.css'

const tabs = [
  ['chat', '问答', '✦'],
  ['schedule', '课表', '▤'],
  ['classrooms', '空教室', '▦'],
  ['booking', '研讨间', '◷'],
  ['lost', '失物广场', '⌕'],
]

const text = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

const localDate = new Date()
localDate.setMinutes(localDate.getMinutes() - localDate.getTimezoneOffset())
const today = localDate.toISOString().slice(0, 10)

const dayOptions = ['一', '二', '三', '四', '五', '六', '日']
  .map((day, index) => `<option value="${index + 1}">星期${day}</option>`).join('')

const timeFields = `<label>日期<input type="date" name="date" value="${today}" required></label>
  <label>开始时间<input type="time" name="start" value="09:00" required></label>
  <label>结束时间<input type="time" name="end" value="10:00" required></label>`

const app = document.querySelector<HTMLDivElement>('#app')!
app.innerHTML = `
  <header class="site-header"><div class="header-inner">
    <div class="identity"><span class="mark" aria-hidden="true">✦</span><div><strong>星云大学</strong><span>Nebula University</span></div></div>
    <span class="mode"><i></i>${isOffline ? '离线演示' : '后端已配置'}</span>
  </div></header>
  <main>
    <section class="hero"><div><h1>校园助手</h1><p>查规章、看课表、找教室，办理日常校务。</p></div>
      <label>学号<input id="student" value="demo-001" maxlength="64" aria-describedby="student-note"><small id="student-note">演示学号 demo-001</small></label>
    </section>
    <nav aria-label="校园服务">${tabs.map(([id, name, symbol]) =>
      `<button type="button" data-tab="${id}" aria-controls="${id}"><span aria-hidden="true">${symbol}</span>${name}</button>`,
    ).join('')}</nav>
    <section class="panel" id="chat">
      <h2>校园问答</h2>
      <div class="prompts" aria-label="示例问题">
        <button type="button" data-prompt="图书馆可以借几本书？">图书借阅</button>
        <button type="button" data-prompt="补选和退选有什么规定？">选课规定</button>
        <button type="button" data-prompt="星期一的课表是什么？">星期一课表</button>
      </div>
      <div id="conversation" role="log" aria-live="polite"></div>
      <form id="ask" class="chat-form">
        <label class="visually-hidden" for="message">校园问题</label>
        <input id="message" name="message" autocomplete="off" required maxlength="1000" placeholder="例如：如何办理缓考？">
        <button>发送</button>
      </form>
      <div id="ask-status" role="status"></div>
    </section>
    <section class="panel" id="schedule" hidden>
      <h2>课表与考试安排</h2>
      <form id="schedule-form" class="fields">
        <label>星期<select name="weekday"><option value="">全部</option>${dayOptions}</select></label>
        <label>类型<select name="kind"><option value="">全部</option><option value="course">课程</option><option value="exam">考试</option></select></label>
        <button>查询安排</button>
      </form>
      <div id="schedule-results" role="status"></div>
    </section>
    <section class="panel" id="classrooms" hidden>
      <h2>空闲教室</h2>
      <form id="classroom-form" class="fields">
        <label>教学楼<input name="building" placeholder="全部教学楼"></label>
        <label>最少座位数<input type="number" min="1" max="500" name="capacity" placeholder="不限"></label>
        ${timeFields}<button>查询教室</button>
      </form>
      <div id="classroom-results" role="status"></div>
    </section>
    <section class="panel" id="booking" hidden>
      <h2>图书馆研讨间</h2>
      <form id="booking-form" class="fields">
        <label>研讨间<select name="room_id" id="room-list" required><option value="">加载中</option></select></label>
        ${timeFields}<button>提交预约</button>
      </form>
      <div id="booking-action" role="status"></div>
      <div class="subheading"><h3>我的预约</h3><button type="button" class="secondary" id="refresh-booking">刷新</button></div>
      <div id="booking-results" role="status"></div>
    </section>
    <section class="panel" id="lost" hidden>
      <h2>失物广场</h2>
      <form id="lost-search" class="fields">
        <label>关键词<input name="query" placeholder="搜索物品或地点"></label>
        <label>状态<select name="status">
          <option value="">全部</option><option value="open">待认领</option><option value="claimed">待核销</option><option value="resolved">已核销</option>
        </select></label>
        <button>搜索失物</button>
      </form>
      <details><summary>发布失物或招领信息</summary>
        <form id="lost-post" class="fields">
          <label>类别<select name="kind"><option value="lost">寻物</option><option value="found">招领</option></select></label>
          <label>物品名称<input name="title" maxlength="80" required></label>
          <label>地点<input name="location" maxlength="100" required></label>
          <label class="wide">物品描述<textarea name="description" rows="3" maxlength="500" required></textarea></label>
          <button>发布</button>
        </form>
      </details>
      <div id="lost-action" role="status"></div>
      <div id="lost-results" role="status"></div>
    </section>
  </main>
  <footer>星云大学 · Nebula University</footer>
`

const find = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T
const student = () => find<HTMLInputElement>('student').value.trim() || 'demo-001'
const values = (form: HTMLFormElement): Fields => Object.fromEntries(
  Array.from(new FormData(form), ([name, value]) => {
    const input = String(value).trim()
    return [name, !input ? undefined : ['weekday', 'capacity'].includes(name) ? Number(input) : input]
  }),
)

function status(id: string, message: string, error = false) {
  find(id).replaceChildren()
  const paragraph = document.createElement('p')
  paragraph.className = error ? 'notice error' : 'notice'
  paragraph.textContent = message
  find(id).append(paragraph)
}

function form(id: string, output: string, submit: (form: HTMLFormElement) => Promise<void>) {
  const element = find<HTMLFormElement>(id)
  element.addEventListener('submit', async (event) => {
    event.preventDefault()
    const button = element.querySelector<HTMLButtonElement>('button')!
    if (button.disabled) return
    button.disabled = true
    find(output).replaceChildren()
    try {
      await submit(element)
    } catch (error) {
      status(output, error instanceof Error ? error.message : '请稍后重试。', true)
    } finally {
      button.disabled = false
    }
  })
}

const stateLabels: Record<string, string> = { booked: '已预约', confirmed: '已预约', active: '已预约', cancelled: '已取消', open: '待认领', claimed: '待核销', resolved: '已核销' }
const booked = (row: Row) => ['booked', 'confirmed', 'active'].includes(String(row.status))
const rowId = (row: Row) => row.id ?? row.item_id ?? row.booking_id

function action(label: string, name: string, row: Row) {
  return `<button type="button" class="secondary" data-act="${name}" data-id="${text(rowId(row))}" data-version="${text(row.version)}">${label}</button>`
}

function rowCard(name: string, row: Row, actions = false) {
  let title: unknown
  let detail: unknown[]
  let buttons = ''
  if (name === 'query_course_schedule') {
    title = row.title ?? row.course ?? row.course_name ?? row.name
    const kind = row.kind === 'exam' ? '考试' : '课程'
    const weekday = dayOptionsText[Number(row.weekday) - 1] ?? row.weekday
    detail = [kind, weekday, row.date, row.start, row.end, row.location ?? row.classroom]
  } else if (name === 'find_empty_classrooms') {
    title = row.name ?? row.room ?? row.room_id ?? row.id
    detail = [row.building, row.capacity !== undefined ? `${row.capacity} 座` : undefined, row.start, row.end]
  } else if (name === 'book_study_room') {
    title = row.room_name ?? row.room_id
    detail = [row.date, row.start, row.end, stateLabels[String(row.status)] ?? row.status]
    if (actions && booked(row)) buttons = action('取消预约', 'cancel', row)
  } else {
    title = row.title
    detail = [row.kind === 'found' ? '招领' : '寻物', row.location, stateLabels[String(row.status)] ?? row.status, row.description]
    const author = row.student_id ?? row.poster_id ?? row.owner_id
    if (actions && row.status === 'open' && row.kind === 'found' && author !== student()) buttons = action('认领', 'claim', row)
    if (actions && row.status === 'claimed' && author === student()) buttons = action('核销', 'resolve', row)
  }
  return `<article class="result"><strong>${text(title)}</strong><p>${detail.filter(Boolean).map(text).join(' · ')}</p>${buttons}</article>`
}

const dayOptionsText = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']

function cards(name: string, rows: Row[] = [], actions = false) {
  return rows.length ? `<div class="results">${rows.map((row) => rowCard(name, row, actions)).join('')}</div>` : '<p class="notice">暂无符合条件的记录。</p>'
}

function renderReply(question: string, reply: ChatReply) {
  const citations = reply.citations.map((citation) =>
    `<article class="citation"><strong>${text(citation.title)} · ${text(citation.article)}</strong><p>${text(citation.text)}</p></article>`,
  ).join('')
  const rows = reply.tool && reply.data?.items?.length ? cards(reply.tool, reply.data.items) : ''
  find('conversation').insertAdjacentHTML('beforeend',
    `<div class="exchange"><p class="question">${text(question)}</p><div class="answer"><p>${text(reply.answer)}</p>${citations}${rows}</div></div>`,
  )
}

form('ask', 'ask-status', async (element) => {
  const message = values(element).message
  if (typeof message !== 'string') throw Error('请输入问题。')
  renderReply(message, await chat(message, student()))
  element.reset()
  find<HTMLInputElement>('message').focus()
})

find('chat').addEventListener('click', (event) => {
  const target = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-prompt]')
  if (!target) return
  find<HTMLInputElement>('message').value = target.dataset.prompt!
  find<HTMLFormElement>('ask').requestSubmit()
})

form('schedule-form', 'schedule-results', async (element) => {
  const name = 'query_course_schedule'
  const result = await tool(name, { ...values(element), student_id: student() })
  find('schedule-results').innerHTML = cards(name, result.items)
})

form('classroom-form', 'classroom-results', async (element) => {
  const name = 'find_empty_classrooms'
  const result = await tool(name, values(element))
  find('classroom-results').innerHTML = cards(name, result.items)
})

async function bookings() {
  const name = 'book_study_room'
  try {
    const result = await tool(name, { action: 'list', student_id: student() })
    const list = find<HTMLSelectElement>('room-list')
    const previous = list.value
    list.replaceChildren()
    for (const room of result.rooms ?? []) {
      list.add(new Option(`${room.name ?? room.id} · ${room.capacity} 人`, String(room.id ?? room.room_id)))
    }
    if (!list.options.length) list.add(new Option('暂无研讨间', ''))
    if (Array.from(list.options).some((option) => option.value === previous)) list.value = previous
    find('booking-results').innerHTML = cards(name, result.items, true)
  } catch (error) {
    status('booking-results', error instanceof Error ? error.message : '预约加载失败。', true)
  }
}

form('booking-form', 'booking-action', async (element) => {
  await tool('book_study_room', { ...values(element), action: 'book', student_id: student() })
  status('booking-action', '已提交预约。')
  await bookings()
})

find('refresh-booking').addEventListener('click', bookings)

async function searchLost() {
  const name = 'search_lost_and_found'
  const result = await tool(name, values(find<HTMLFormElement>('lost-search')))
  find('lost-results').innerHTML = cards(name, result.items, true)
}

form('lost-search', 'lost-results', searchLost)
form('lost-post', 'lost-action', async (element) => {
  const result = await tool('post_lost_item', { ...values(element), action: 'post', student_id: student() })
  status('lost-action', '已发布失物信息。')
  const matches = result.items ?? result.matches
  if (matches?.length) {
    find('lost-action').insertAdjacentHTML('beforeend', '<h3>可能匹配的物品</h3>' + cards('search_lost_and_found', matches))
  }
  element.reset()
  await searchLost()
})

function handleAction(container: string, output: string, callback: (dataset: DOMStringMap) => Promise<void>) {
  find(container).addEventListener('click', async (event) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>('button[data-act]')
    if (!button) return
    button.disabled = true
    try {
      await callback(button.dataset)
    } catch (error) {
      status(output, error instanceof Error ? error.message : '请稍后重试。', true)
    } finally {
      button.disabled = false
    }
  })
}

handleAction('booking-results', 'booking-action', async ({ act, id, version }) => {
  await tool('book_study_room', { action: act, booking_id: Number(id), version: Number(version), student_id: student() })
  status('booking-action', '已取消预约。')
  await bookings()
})

handleAction('lost-results', 'lost-action', async ({ act, id, version }) => {
  await tool('post_lost_item', { action: act, item_id: Number(id), version: Number(version), student_id: student() })
  status('lost-action', act === 'claim' ? '已提交认领。' : '已核销。')
  await searchLost()
})

async function show(section: string) {
  for (const [id] of tabs) {
    find(id).hidden = section !== id
    document.querySelector(`[data-tab="${id}"]`)!.setAttribute('aria-pressed', String(section === id))
  }
  if (section === 'booking') await bookings()
  if (section === 'lost') {
    try {
      await searchLost()
    } catch (error) {
      status('lost-results', error instanceof Error ? error.message : '失物信息加载失败。', true)
    }
  }
}

document.querySelectorAll<HTMLButtonElement>('[data-tab]').forEach((button) => {
  button.addEventListener('click', () => void show(button.dataset.tab!))
})

find('student').addEventListener('change', () => {
  find('schedule-results').replaceChildren()
  const active = document.querySelector<HTMLButtonElement>('[data-tab][aria-pressed="true"]')
  if (active?.dataset.tab) void show(active.dataset.tab)
})
void show('chat')

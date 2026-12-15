import { favoriteCampusEvent, listCampusEvents, unfavoriteCampusEvent } from './api'
import type { CampusEvent } from './api'
import './campus_events.css'

const escapeHtml = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

function dateOffset(days: number): string {
  const date = new Date()
  date.setDate(date.getDate() + days)
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function formatDate(value: string): string {
  const [year, month, day] = value.split('-').map(Number)
  return new Date(year, month - 1, day, 12).toLocaleDateString('zh-CN', {
    year: 'numeric', month: 'long', day: 'numeric', weekday: 'long',
  })
}

export function mountCampusEvents(
  root: HTMLElement,
  student: () => string,
): { refresh: () => Promise<void> } {
  root.innerHTML = `<div class="campus-events">
    <div class="campus-events-heading"><div><h2>校园活动</h2><p>按日期浏览近期活动，并为感兴趣的活动收藏。</p></div>
      <button type="button" class="secondary" id="campus-events-refresh">刷新</button>
    </div>
    <form id="campus-events-filter" class="campus-events-filter">
      <label>开始日期<input type="date" name="from_date" required></label>
      <label>结束日期<input type="date" name="to_date" required></label>
      <button type="submit">筛选活动</button>
    </form>
    <p id="campus-events-feedback" class="campus-events-feedback" role="status" aria-live="polite"></p>
    <div id="campus-events-list" class="campus-events-list" aria-live="polite"></div>
  </div>`

  const filter = root.querySelector<HTMLFormElement>('#campus-events-filter')!
  const list = root.querySelector<HTMLElement>('#campus-events-list')!
  const feedback = root.querySelector<HTMLElement>('#campus-events-feedback')!
  const fromDate = filter.elements.namedItem('from_date') as HTMLInputElement
  const toDate = filter.elements.namedItem('to_date') as HTMLInputElement
  fromDate.value = dateOffset(0)
  toDate.value = dateOffset(30)

  let events: CampusEvent[] = []
  let owner = ''
  let refreshSequence = 0

  const setFeedback = (message: string, error = false) => {
    feedback.textContent = message
    feedback.classList.toggle('error', error)
  }

  const render = () => {
    list.innerHTML = events.length ? events.map((event) => `<article class="campus-event-card">
      <div class="campus-event-card-heading"><div><h3>${escapeHtml(event.title)}</h3><p>${escapeHtml(formatDate(event.date))} · ${escapeHtml(event.start_time)}–${escapeHtml(event.end_time)}</p></div>
        <button type="button" class="secondary campus-event-favorite" data-campus-event-favorite="${event.id}"
          aria-pressed="${event.is_favorite}" aria-label="${event.is_favorite ? '取消收藏' : '收藏'}：${escapeHtml(event.title)}">
          ${event.is_favorite ? '★ 已收藏' : '☆ 收藏'}
        </button>
      </div>
      <p class="campus-event-description">${escapeHtml(event.description)}</p>
      <p class="campus-event-location"><strong>地点：</strong>${escapeHtml(event.location)}</p>
      ${event.registration_info ? `<p class="campus-event-registration"><strong>报名：</strong>${escapeHtml(event.registration_info)}</p>` : ''}
    </article>`).join('') : '<p class="campus-events-empty">所选日期范围内暂无校园活动。</p>'
  }

  const refresh = async () => {
    const currentOwner = student()
    const sequence = ++refreshSequence
    owner = currentOwner
    setFeedback('正在加载校园活动…')
    try {
      const response = await listCampusEvents(currentOwner, fromDate.value, toDate.value)
      if (sequence !== refreshSequence || student() !== currentOwner || owner !== currentOwner) return
      events = response.items
      render()
      setFeedback(`共找到 ${events.length} 场活动。`)
    } catch (error) {
      if (sequence !== refreshSequence) return
      events = []
      render()
      setFeedback(error instanceof Error ? error.message : '校园活动加载失败。', true)
    }
  }

  filter.addEventListener('submit', (event) => {
    event.preventDefault()
    if (fromDate.value > toDate.value) {
      setFeedback('开始日期不能晚于结束日期。', true)
      return
    }
    void refresh()
  })
  root.querySelector<HTMLButtonElement>('#campus-events-refresh')!.addEventListener('click', () => void refresh())
  list.addEventListener('click', async (event) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-campus-event-favorite]')
    if (!button || button.disabled) return
    const eventId = Number(button.dataset.campusEventFavorite)
    const current = events.find((item) => item.id === eventId)
    if (!current) return
    button.disabled = true
    setFeedback(current.is_favorite ? '正在取消收藏…' : '正在收藏…')
    try {
      const response = current.is_favorite
        ? await unfavoriteCampusEvent(eventId, student())
        : await favoriteCampusEvent(eventId, student())
      if (student() !== owner) return
      events = events.map((item) => item.id === eventId ? response.item : item)
      render()
      setFeedback(response.item.is_favorite ? '已加入收藏。' : '已取消收藏。')
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : '收藏操作失败。', true)
      button.disabled = false
    }
  })

  return { refresh }
}

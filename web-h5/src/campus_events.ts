import {
  exportCampusEventFavorites, favoriteCampusEvent, listCampusEvents, unfavoriteCampusEvent,
} from './api'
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

function eventSchedule(event: CampusEvent): string {
  if (event.time_undetermined || !event.start_time || !event.end_time) {
    return `${formatDate(event.date)} · 时间待定（导出时作为全天占位，不表示活动全天持续）`
  }
  return `${formatDate(event.date)} · ${event.start_time}–${event.end_time}`
}

function compareEvents(first: CampusEvent, second: CampusEvent): number {
  return first.date.localeCompare(second.date)
    || first.start_time.localeCompare(second.start_time)
    || first.id - second.id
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
    <section class="campus-events-favorites" aria-labelledby="campus-events-favorites-heading">
      <div class="campus-events-favorites-heading">
        <div><h3 id="campus-events-favorites-heading">我的收藏</h3>
          <p>显示当前学号收藏的全部活动，不受上方日期范围限制。</p></div>
        <button type="button" id="campus-events-export" disabled>下载日历文件</button>
      </div>
      <div class="campus-events-selection">
        <label><input type="checkbox" id="campus-events-select-all" disabled>全选我的收藏</label>
        <span id="campus-events-selection-count">已选择 0 场活动</span>
      </div>
      <p id="campus-events-export-feedback" class="campus-events-feedback" role="status" aria-live="polite"></p>
      <div id="campus-events-favorites-list" class="campus-events-list" aria-live="polite"></div>
    </section>
  </div>`

  const filter = root.querySelector<HTMLFormElement>('#campus-events-filter')!
  const list = root.querySelector<HTMLElement>('#campus-events-list')!
  const favoritesList = root.querySelector<HTMLElement>('#campus-events-favorites-list')!
  const feedback = root.querySelector<HTMLElement>('#campus-events-feedback')!
  const exportFeedback = root.querySelector<HTMLElement>('#campus-events-export-feedback')!
  const selectAll = root.querySelector<HTMLInputElement>('#campus-events-select-all')!
  const exportButton = root.querySelector<HTMLButtonElement>('#campus-events-export')!
  const selectionCount = root.querySelector<HTMLElement>('#campus-events-selection-count')!
  const fromDate = filter.elements.namedItem('from_date') as HTMLInputElement
  const toDate = filter.elements.namedItem('to_date') as HTMLInputElement
  fromDate.value = dateOffset(0)
  toDate.value = dateOffset(30)

  let events: CampusEvent[] = []
  let favorites: CampusEvent[] = []
  let selectedFavoriteIds = new Set<number>()
  let pendingFavoriteIds = new Set<number>()
  let owner = ''
  let refreshSequence = 0
  let exportSequence = 0
  let exporting = false

  const setFeedback = (message: string, error = false) => {
    feedback.textContent = message
    feedback.classList.toggle('error', error)
  }

  const setExportFeedback = (message: string, error = false) => {
    exportFeedback.textContent = message
    exportFeedback.classList.toggle('error', error)
  }

  const eventCard = (event: CampusEvent, selectable: boolean) => `<article class="campus-event-card">
    <div class="campus-event-card-heading${selectable ? ' campus-event-favorite-heading' : ''}">
      ${selectable ? `<label class="campus-event-selection"><input type="checkbox" data-campus-event-select="${event.id}"
        aria-label="选择导出：${escapeHtml(event.title)}" ${selectedFavoriteIds.has(event.id) ? 'checked' : ''} ${exporting ? 'disabled' : ''}></label>` : ''}
      <div><h3>${escapeHtml(event.title)}</h3><p>${escapeHtml(eventSchedule(event))}</p></div>
      <button type="button" class="secondary campus-event-favorite" data-campus-event-favorite="${event.id}"
        aria-pressed="${event.is_favorite}" aria-label="${event.is_favorite ? '取消收藏' : '收藏'}：${escapeHtml(event.title)}"
        ${pendingFavoriteIds.has(event.id) ? 'disabled' : ''}>
        ${event.is_favorite ? '★ 已收藏' : '☆ 收藏'}
      </button>
    </div>
    <p class="campus-event-description">${escapeHtml(event.description)}</p>
    <p class="campus-event-location"><strong>地点：</strong>${escapeHtml(event.location)}</p>
    ${event.registration_info ? `<p class="campus-event-registration"><strong>报名：</strong>${escapeHtml(event.registration_info)}</p>` : ''}
  </article>`

  const renderEvents = () => {
    list.innerHTML = events.length
      ? events.map((event) => eventCard(event, false)).join('')
      : '<p class="campus-events-empty">所选日期范围内暂无校园活动。</p>'
  }

  const renderFavorites = () => {
    const favoriteIds = new Set(favorites.map((event) => event.id))
    selectedFavoriteIds = new Set([...selectedFavoriteIds].filter((id) => favoriteIds.has(id)))
    const selectedCount = selectedFavoriteIds.size
    selectAll.disabled = favorites.length === 0 || exporting
    selectAll.checked = favorites.length > 0 && selectedCount === favorites.length
    selectAll.indeterminate = selectedCount > 0 && selectedCount < favorites.length
    selectionCount.textContent = `已选择 ${selectedCount} 场活动`
    exportButton.disabled = selectedCount === 0 || exporting
    favoritesList.innerHTML = favorites.length
      ? favorites.map((event) => eventCard(event, true)).join('')
      : '<p class="campus-events-empty">暂无收藏活动。可在近期活动中选择感兴趣的活动进行收藏。</p>'
  }

  const render = () => {
    renderEvents()
    renderFavorites()
  }

  const refresh = async () => {
    const currentOwner = student()
    const sequence = ++refreshSequence
    if (owner !== currentOwner) {
      owner = currentOwner
      events = []
      favorites = []
      selectedFavoriteIds.clear()
      pendingFavoriteIds.clear()
      exporting = false
      exportSequence++
      setExportFeedback('')
      render()
    }
    setFeedback('正在加载校园活动…')
    setExportFeedback('正在加载收藏活动…')
    try {
      const [eventResponse, favoriteResponse] = await Promise.all([
        listCampusEvents(currentOwner, fromDate.value, toDate.value),
        listCampusEvents(currentOwner),
      ])
      if (sequence !== refreshSequence || student() !== currentOwner || owner !== currentOwner) return
      events = eventResponse.items
      favorites = favoriteResponse.items.filter((event) => event.is_favorite).sort(compareEvents)
      render()
      setFeedback(`共找到 ${events.length} 场活动。`)
      setExportFeedback('')
    } catch (error) {
      if (sequence !== refreshSequence) return
      events = []
      favorites = []
      selectedFavoriteIds.clear()
      render()
      const message = error instanceof Error ? error.message : '校园活动加载失败。'
      setFeedback(message, true)
      setExportFeedback(message, true)
    }
  }

  const toggleFavorite = async (eventId: number) => {
    if (pendingFavoriteIds.has(eventId)) return
    const currentOwner = owner
    if (student() !== currentOwner) {
      await refresh()
      return
    }
    const current = [...events, ...favorites].find((item) => item.id === eventId)
    if (!current) return

    pendingFavoriteIds.add(eventId)
    render()
    setFeedback(current.is_favorite ? '正在取消收藏…' : '正在收藏…')
    try {
      const response = current.is_favorite
        ? await unfavoriteCampusEvent(eventId, currentOwner)
        : await favoriteCampusEvent(eventId, currentOwner)
      if (student() !== currentOwner || owner !== currentOwner) return

      events = events.map((item) => item.id === eventId ? response.item : item)
      favorites = favorites.filter((item) => item.id !== eventId)
      if (response.item.is_favorite) {
        favorites = [...favorites, response.item].sort(compareEvents)
      } else {
        selectedFavoriteIds.delete(eventId)
      }
      render()
      setFeedback(response.item.is_favorite ? '已加入收藏。' : '已取消收藏。')
    } catch (error) {
      if (student() === currentOwner && owner === currentOwner) {
        setFeedback(error instanceof Error ? error.message : '收藏操作失败。', true)
      }
    } finally {
      if (owner === currentOwner) {
        pendingFavoriteIds.delete(eventId)
        render()
      }
    }
  }

  const handleFavoriteClick = (event: Event) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-campus-event-favorite]')
    if (!button || button.disabled) return
    void toggleFavorite(Number(button.dataset.campusEventFavorite))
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
  list.addEventListener('click', handleFavoriteClick)
  favoritesList.addEventListener('click', handleFavoriteClick)
  favoritesList.addEventListener('change', (event) => {
    const input = (event.target as HTMLElement).closest<HTMLInputElement>('[data-campus-event-select]')
    if (!input) return
    const eventId = Number(input.dataset.campusEventSelect)
    if (input.checked) selectedFavoriteIds.add(eventId)
    else selectedFavoriteIds.delete(eventId)
    renderFavorites()
  })
  selectAll.addEventListener('change', () => {
    selectedFavoriteIds = selectAll.checked
      ? new Set(favorites.map((event) => event.id))
      : new Set()
    renderFavorites()
  })
  exportButton.addEventListener('click', async () => {
    if (exportButton.disabled || !selectedFavoriteIds.size) return
    const currentOwner = owner
    if (student() !== currentOwner) {
      await refresh()
      return
    }
    const eventIds = [...selectedFavoriteIds]
    const sequence = ++exportSequence
    exporting = true
    renderFavorites()
    setExportFeedback('正在生成日历文件…')
    try {
      const result = await exportCampusEventFavorites(eventIds, currentOwner)
      if (sequence !== exportSequence || student() !== currentOwner || owner !== currentOwner) return
      const url = URL.createObjectURL(result.calendar)
      const link = document.createElement('a')
      link.href = url
      link.download = 'campus-event-favorites.ics'
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      setExportFeedback(`日历文件已下载，实际包含 ${result.count} 场活动。`)
    } catch (error) {
      if (sequence !== exportSequence || student() !== currentOwner || owner !== currentOwner) return
      setExportFeedback(error instanceof Error ? error.message : '日历导出失败。', true)
    } finally {
      if (sequence === exportSequence) {
        exporting = false
        renderFavorites()
      }
    }
  })

  return { refresh }
}

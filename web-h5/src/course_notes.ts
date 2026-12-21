import { createCourseNote, deleteCourseNote, getCourseNote, listCourseNotes, tool, updateCourseNote } from './api'
import type { CourseNote, CourseNoteInput } from './api'
import './course_notes.css'

const escapeHtml = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

function today(): string {
  const now = new Date()
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset())
  return now.toISOString().slice(0, 10)
}

function containsKeyword(value: string, keyword: string): boolean {
  return Boolean(keyword) && value.toLocaleLowerCase().includes(keyword.toLocaleLowerCase())
}

function highlightText(value: string, keyword: string, targetMatches = false): string {
  if (!keyword) return escapeHtml(value)
  const searchableValue = value.toLocaleLowerCase()
  const searchableKeyword = keyword.toLocaleLowerCase()
  let cursor = 0
  let result = ''
  let match = searchableValue.indexOf(searchableKeyword, cursor)
  while (match >= 0) {
    result += escapeHtml(value.slice(cursor, match))
      + `<mark${targetMatches ? ' class="course-note-match" data-note-match tabindex="-1"' : ''}>`
      + escapeHtml(value.slice(match, match + keyword.length)) + '</mark>'
    cursor = match + keyword.length
    match = searchableValue.indexOf(searchableKeyword, cursor)
  }
  return result + escapeHtml(value.slice(cursor))
}

function noteExcerpt(content: string, keyword: string, maxLength = 180): { start: string; text: string; end: string } {
  if (content.length <= maxLength) return { start: '', text: content, end: '' }
  const match = keyword ? content.toLocaleLowerCase().indexOf(keyword.toLocaleLowerCase()) : -1
  const startAt = match > 0 ? Math.max(0, match - Math.floor((maxLength - keyword.length) / 2)) : 0
  const endAt = Math.min(content.length, Math.max(startAt + maxLength, match + keyword.length))
  return {
    start: startAt ? '…' : '',
    text: content.slice(startAt, endAt),
    end: endAt < content.length ? '…' : '',
  }
}

export function mountCourseNotes(
  root: HTMLElement,
  student: () => string,
  openCourse: (course: string) => void = () => undefined,
): { refresh: (preferredCourse?: string) => Promise<void> } {
  let courses: string[] = []
  let notes: CourseNote[] = []
  let selectedNote: CourseNote | null = null
  let owner = ''
  let view: 'list' | 'detail' | 'form' = 'list'
  let refreshSequence = 0
  let editing = false
  let appliedKeyword = ''

  root.innerHTML = `<div class="course-notes">
    <header class="course-notes-heading"><div><h2>课程笔记</h2><p>按课程和日期整理课堂重点，保存后可随时搜索回看。</p></div>
      <button type="button" id="course-notes-create">新建笔记</button></header>
    <form id="course-notes-search" class="course-notes-search">
      <label>课程<select id="course-notes-course" name="course"><option value="">全部课程</option></select></label>
      <label>标题或正文关键词<input id="course-notes-keyword" name="keyword" maxlength="100" placeholder="搜索当前课程的标题或正文"></label>
      <button type="submit" class="secondary">搜索</button>
      <button type="button" id="course-notes-clear" class="secondary">清除关键词</button>
    </form>
    <p id="course-notes-feedback" class="course-notes-feedback" role="status" aria-live="polite"></p>
    <p id="course-notes-summary" class="course-notes-summary" role="status" aria-live="polite"></p>
    <section id="course-notes-list" class="course-notes-results" aria-live="polite"></section>
    <section id="course-notes-detail" class="course-notes-detail" aria-live="polite" hidden></section>
    <form id="course-notes-form" class="course-notes-form" hidden>
      <h3 id="course-notes-form-heading">新建笔记</h3>
      <label>课程<select name="course" required><option value="">选择课程</option></select></label>
      <label>标题<input name="title" maxlength="120" required></label>
      <label>日期<input name="date" type="date" required value="${today()}"></label>
      <label>正文<textarea name="content" rows="10" maxlength="20000" required placeholder="记录课堂重点、疑问或待办"></textarea></label>
      <div class="course-notes-form-actions"><button type="submit">保存笔记</button><button type="button" id="course-notes-cancel" class="secondary">取消</button></div>
    </form>
  </div>`

  const courseFilter = root.querySelector<HTMLSelectElement>('#course-notes-course')!
  const searchForm = root.querySelector<HTMLFormElement>('#course-notes-search')!
  const results = root.querySelector<HTMLElement>('#course-notes-list')!
  const detail = root.querySelector<HTMLElement>('#course-notes-detail')!
  const form = root.querySelector<HTMLFormElement>('#course-notes-form')!
  const keywordField = root.querySelector<HTMLInputElement>('#course-notes-keyword')!
  const summary = root.querySelector<HTMLElement>('#course-notes-summary')!
  const formCourse = form.elements.namedItem('course') as HTMLSelectElement
  const feedback = (message: string, error = false) => {
    const target = root.querySelector<HTMLElement>('#course-notes-feedback')!
    target.textContent = message
    target.classList.toggle('error', error)
  }

  const showList = () => {
    view = 'list'
    selectedNote = null
    results.hidden = false
    detail.hidden = true
    form.hidden = true
  }

  const renderResults = () => {
    const keyword = appliedKeyword
    const visible = notes.filter((note) => !keyword || containsKeyword(`${note.title}\n${note.content}`, keyword))
    const filters = [courseFilter.value, keyword ? `关键词“${keyword}”` : ''].filter(Boolean)
    summary.textContent = `${filters.length ? `${filters.join(' · ')} · ` : ''}${keyword ? '找到' : '共'} ${visible.length} 条笔记`
    results.innerHTML = visible.length
      ? visible.map((note) => {
        const excerptSource = keyword && !containsKeyword(note.content, keyword) ? note.title : note.content
        const excerpt = noteExcerpt(excerptSource, keyword)
        return `<article class="course-note-card" data-course-note="${escapeHtml(note.id)}" tabindex="-1">
          <div class="course-note-card-heading"><div><h3>${highlightText(note.title, keyword)}</h3><p>${escapeHtml(note.course)} · ${escapeHtml(note.date)}</p></div>
            <button type="button" class="secondary" data-note-open="${escapeHtml(note.id)}">查看笔记</button></div>
          <p class="course-note-preview" data-course-note-snippet>${escapeHtml(excerpt.start)}${highlightText(excerpt.text, keyword)}${escapeHtml(excerpt.end)}</p>
          <button type="button" class="course-note-course-link" data-note-course="${escapeHtml(note.course)}">返回课程表</button>
        </article>`
      }).join('')
      : `<p class="course-notes-empty">${keyword ? '没有找到符合条件的笔记，试试清除关键词或切换课程。' : '当前筛选下还没有笔记。'}</p>`
  }

  const renderDetail = (note: CourseNote, positionAtMatch = false) => {
    selectedNote = note
    view = 'detail'
    results.hidden = true
    detail.hidden = false
    form.hidden = true
    const contentHasMatch = containsKeyword(note.content, appliedKeyword)
    const titleHasMatch = containsKeyword(note.title, appliedKeyword)
    detail.innerHTML = `<article class="course-note-reading" data-note-detail="${escapeHtml(note.id)}">
      <div class="course-note-reading-heading"><div><p>${escapeHtml(note.course)} · ${escapeHtml(note.date)}</p><h3>${highlightText(note.title, appliedKeyword, positionAtMatch && !contentHasMatch && titleHasMatch)}</h3></div>
        <button type="button" class="secondary" data-note-course="${escapeHtml(note.course)}">返回课程表</button></div>
      <p class="course-note-content">${highlightText(note.content, appliedKeyword, positionAtMatch && contentHasMatch)}</p>
      <div class="course-note-actions"><button type="button" data-note-edit="${escapeHtml(note.id)}">编辑</button>
        <button type="button" class="secondary" data-note-delete="${escapeHtml(note.id)}">删除笔记</button>
        <button type="button" class="secondary" data-note-back>返回搜索结果</button></div>
    </article>`
    if (positionAtMatch) {
      requestAnimationFrame(() => {
        const match = detail.querySelector<HTMLElement>('[data-note-match]')
        match?.focus({ preventScroll: true })
        match?.scrollIntoView({ behavior: 'auto', block: 'center' })
      })
    }
  }

  const openForm = (note: CourseNote | null) => {
    view = 'form'
    editing = Boolean(note)
    selectedNote = note
    results.hidden = true
    detail.hidden = true
    form.hidden = false
    root.querySelector<HTMLElement>('#course-notes-form-heading')!.textContent = editing ? '编辑笔记' : '新建笔记'
    for (const [name, value] of Object.entries({
      course: note?.course ?? courseFilter.value,
      title: note?.title ?? '',
      date: note?.date ?? today(),
      content: note?.content ?? '',
    })) {
      const field = form.elements.namedItem(name) as HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
      field.value = value
    }
  }

  const loadCourses = async (studentId: string): Promise<string[]> => {
    const response = await tool('query_course_schedule', { student_id: studentId, kind: 'course' })
    return [...new Set((response.items ?? [])
      .map((row) => String(row.title ?? row.course ?? row.course_name ?? row.name ?? '').trim())
      .filter(Boolean))].sort((first, second) => first.localeCompare(second, 'zh-CN'))
  }

  const refresh = async (preferredCourse = '') => {
    const currentOwner = student()
    owner = currentOwner
    const sequence = ++refreshSequence
    const requestedCourse = preferredCourse.trim() || courseFilter.value
    const requestedKeyword = keywordField.value.trim()
    feedback('正在加载课程笔记…')
    try {
      const [courseItems, noteItems] = await Promise.all([
        loadCourses(currentOwner),
        listCourseNotes(currentOwner, requestedCourse, requestedKeyword),
      ])
      if (sequence !== refreshSequence || student() !== currentOwner || owner !== currentOwner) return
      const preferred = preferredCourse.trim()
      courses = [...new Set([...courseItems, ...(preferred ? [preferred] : [])])]
        .sort((first, second) => first.localeCompare(second, 'zh-CN'))
      courseFilter.replaceChildren(new Option('全部课程', ''))
      formCourse.replaceChildren(new Option('选择课程', ''))
      for (const course of courses) {
        courseFilter.add(new Option(course, course))
        formCourse.add(new Option(course, course))
      }
      if (requestedCourse && courses.includes(requestedCourse)) courseFilter.value = requestedCourse
      appliedKeyword = requestedKeyword
      notes = noteItems.items
      feedback('')
      if (view === 'detail' && selectedNote && notes.some(({ id }) => String(id) === String(selectedNote?.id))) {
        const current = notes.find(({ id }) => String(id) === String(selectedNote?.id))!
        renderDetail(current)
      } else if (view === 'form') {
        renderResults()
      } else {
        showList()
        renderResults()
      }
    } catch (error) {
      if (sequence !== refreshSequence) return
      feedback(error instanceof Error ? error.message : '课程笔记加载失败。', true)
      if (view === 'list') results.replaceChildren()
    }
  }

  root.querySelector<HTMLButtonElement>('#course-notes-create')!.addEventListener('click', () => {
    if (!courseFilter.value) {
      feedback('请先选择一门课程，再新建笔记。', true)
      courseFilter.focus()
      return
    }
    feedback('')
    openForm(null)
  })
  searchForm.addEventListener('submit', async (event) => {
    event.preventDefault()
    showList()
    await refresh()
  })
  root.querySelector<HTMLButtonElement>('#course-notes-clear')!.addEventListener('click', async () => {
    keywordField.value = ''
    showList()
    await refresh()
    keywordField.focus()
  })
  courseFilter.addEventListener('change', () => {
    if (view === 'list') void refresh()
  })
  root.querySelector<HTMLButtonElement>('#course-notes-cancel')!.addEventListener('click', () => {
    showList()
    renderResults()
    feedback('')
  })

  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    const values = new FormData(form)
    const fields: CourseNoteInput = {
      student_id: student(),
      course: String(values.get('course') ?? '').trim(),
      title: String(values.get('title') ?? '').trim(),
      date: String(values.get('date') ?? ''),
      content: String(values.get('content') ?? '').trim(),
    }
    const saveButton = form.querySelector<HTMLButtonElement>('button[type="submit"]')!
    saveButton.disabled = true
    feedback('正在保存笔记…')
    try {
      const response = editing && selectedNote
        ? await updateCourseNote(selectedNote.id, fields)
        : await createCourseNote(fields)
      selectedNote = response.item
      const preferredCourse = response.item.course
      courseFilter.value = preferredCourse
      await refresh(preferredCourse)
      renderDetail(response.item)
      feedback(editing ? '笔记已更新。' : '笔记已保存。')
    } catch (error) {
      feedback(error instanceof Error ? error.message : '笔记无法保存。', true)
    } finally {
      saveButton.disabled = false
    }
  })

  root.addEventListener('click', async (event) => {
    const target = event.target
    if (!(target instanceof HTMLElement)) return
    const openButton = target.closest<HTMLButtonElement>('[data-note-open]')
    if (openButton) {
      const id = openButton.dataset.noteOpen
      if (!id) return
      openButton.disabled = true
      try {
        const response = await getCourseNote(id, student())
        renderDetail(response.item, true)
        feedback('')
      } catch (error) {
        feedback(error instanceof Error ? error.message : '笔记无法打开。', true)
      } finally {
        openButton.disabled = false
      }
      return
    }
    const editButton = target.closest<HTMLButtonElement>('[data-note-edit]')
    if (editButton) {
      const note = selectedNote
      if (!note) return
      openForm(note)
      feedback('')
      return
    }
    const deleteButton = target.closest<HTMLButtonElement>('[data-note-delete]')
    if (deleteButton) {
      const id = deleteButton.dataset.noteDelete
      if (!id || !window.confirm('确定删除这条课程笔记吗？')) return
      deleteButton.disabled = true
      try {
        await deleteCourseNote(id, student())
        selectedNote = null
        await refresh()
        feedback('笔记已删除。')
      } catch (error) {
        feedback(error instanceof Error ? error.message : '笔记无法删除。', true)
        deleteButton.disabled = false
      }
      return
    }
    if (target.closest('[data-note-back]')) {
      const noteId = selectedNote?.id
      showList()
      renderResults()
      feedback('')
      const result = [...results.querySelectorAll<HTMLElement>('[data-course-note]')]
        .find((item) => item.dataset.courseNote === String(noteId))
      result?.focus({ preventScroll: true })
      result?.scrollIntoView({ behavior: 'auto', block: 'center' })
      return
    }
    const courseButton = target.closest<HTMLButtonElement>('[data-note-course]')
    if (courseButton) {
      const course = courseButton.dataset.noteCourse
      if (course) openCourse(course)
    }
  })

  void refresh()
  return { refresh }
}

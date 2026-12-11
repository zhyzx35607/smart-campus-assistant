import { tool } from './api'
import { deleteCourseFile, listCourseFiles, openCourseFile, saveCourseFile } from './course_file_store'
import type { CourseFileKind, CourseFileRecord } from './course_file_store'
import './course_files.css'

const escapeHtml = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

export function mountCourseFiles(
  root: HTMLElement,
  student: () => string,
): { refresh: (preferredCourse?: string) => Promise<void> } {
  let courses: string[] = []
  let files: CourseFileRecord[] = []
  let owner = ''
  let refreshSequence = 0
  root.innerHTML = `<div class="course-files">
    <h2>课程资料</h2>
    <p class="course-files-intro">按课程保存讲义、作业附件和复习资料。文件保存在本浏览器中，换设备时需重新添加。</p>
    <label class="course-files-course">课程<select id="course-files-course"><option value="">加载课程中</option></select></label>
    <form id="course-files-form" class="fields course-files-form">
      <label>本地文件<input type="file" name="file" required></label>
      <label>资料类型<select name="kind"><option>讲义</option><option>作业附件</option><option>复习资料</option><option>其他</option></select></label>
      <label class="wide">简短备注（可选）<input name="note" maxlength="160" placeholder="例如：第三章课堂讲义"></label>
      <button type="submit">添加资料</button>
    </form>
    <p class="course-files-feedback" id="course-files-feedback" role="status" aria-live="polite"></p>
    <section id="course-files-list" class="course-files-list" aria-live="polite"></section>
  </div>`

  const courseSelect = root.querySelector<HTMLSelectElement>('#course-files-course')!
  const form = root.querySelector<HTMLFormElement>('#course-files-form')!
  const list = root.querySelector<HTMLElement>('#course-files-list')!
  const feedback = (message: string, error = false) => {
    const target = root.querySelector<HTMLElement>('#course-files-feedback')!
    target.textContent = message
    target.classList.toggle('error', error)
  }

  const render = () => {
    const selected = courseSelect.value
    const visible = files.filter((file) => file.course === selected)
    list.innerHTML = selected
      ? visible.length
        ? visible.map((file) => `<article class="course-file-card" data-course-file="${escapeHtml(file.id)}">
            <div class="course-file-heading"><strong>${escapeHtml(file.name)}</strong><span>${escapeHtml(file.kind)}</span></div>
            <p>${escapeHtml(file.note || '暂无备注')}</p>
            <small>${formatSize(file.size)} · 添加于 ${escapeHtml(new Date(file.addedAt).toLocaleDateString('zh-CN'))}</small>
            <div class="course-file-actions"><button type="button" class="secondary" data-course-file-open="${escapeHtml(file.id)}">打开文件</button><button type="button" class="secondary" data-course-file-delete="${escapeHtml(file.id)}">删除</button></div>
          </article>`).join('')
        : '<p class="course-files-empty">这门课程还没有资料。</p>'
      : '<p class="course-files-empty">请先选择一门课程。</p>'
    form.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled = !selected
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
    feedback('正在加载课程资料…')
    try {
      const [courseItems, fileItems] = await Promise.all([
        loadCourses(currentOwner),
        listCourseFiles(currentOwner),
      ])
      if (sequence !== refreshSequence || student() !== currentOwner || owner !== currentOwner) return
      const selected = courseSelect.value
      const preferred = preferredCourse.trim()
      courses = [...new Set([...courseItems, ...(preferred ? [preferred] : [])])]
        .sort((first, second) => first.localeCompare(second, 'zh-CN'))
      files = fileItems
      courseSelect.replaceChildren(new Option('选择课程', ''))
      for (const course of courses) courseSelect.add(new Option(course, course))
      if (preferred && courses.includes(preferred)) courseSelect.value = preferred
      else if (courses.includes(selected)) courseSelect.value = selected
      else if (courses.length) courseSelect.value = courses[0]
      feedback(courses.length ? '' : '当前学号没有可用课程。')
      render()
    } catch (error) {
      if (sequence !== refreshSequence) return
      feedback(error instanceof Error ? error.message : '课程资料加载失败。', true)
      list.replaceChildren()
    }
  }

  courseSelect.addEventListener('change', render)
  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    const selectedCourse = courseSelect.value
    const values = new FormData(form)
    const file = values.get('file')
    if (!selectedCourse || !(file instanceof File) || !file.name) {
      feedback('请选择课程和本地文件。', true)
      return
    }
    const button = form.querySelector<HTMLButtonElement>('button[type="submit"]')!
    button.disabled = true
    try {
      await saveCourseFile(student(), selectedCourse, file, String(values.get('kind')) as CourseFileKind, String(values.get('note') ?? ''))
      form.reset()
      await refresh()
      courseSelect.value = selectedCourse
      render()
      feedback('资料已添加。')
    } catch (error) {
      feedback(error instanceof Error ? error.message : '资料无法保存。', true)
    } finally {
      button.disabled = !courseSelect.value
    }
  })

  root.addEventListener('click', async (event) => {
    const target = event.target
    if (!(target instanceof HTMLElement)) return
    const openButton = target.closest<HTMLButtonElement>('[data-course-file-open]')
    if (openButton) {
      const file = files.find((item) => item.id === openButton.dataset.courseFileOpen)
      if (file) openCourseFile(file)
      return
    }
    const deleteButton = target.closest<HTMLButtonElement>('[data-course-file-delete]')
    if (!deleteButton) return
    const id = deleteButton.dataset.courseFileDelete
    if (!id) return
    deleteButton.disabled = true
    try {
      await deleteCourseFile(student(), id)
      files = files.filter((file) => file.id !== id)
      render()
      feedback('资料已删除。')
    } catch (error) {
      feedback(error instanceof Error ? error.message : '资料无法删除。', true)
      deleteButton.disabled = false
    }
  })

  void refresh()
  return { refresh }
}

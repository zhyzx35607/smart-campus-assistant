import { tool } from './api'
import { createCourseFilesArchive, deleteCourseFile, listCourseFiles, openCourseFile, saveCourseFile } from './course_file_store'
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
  let selectedFileIds = new Set<string>()
  let archiveGenerating = false
  let archiveStatusMessage = ''
  let archiveStatusError = false
  let owner = ''
  let refreshSequence = 0
  root.innerHTML = `<div class="course-files">
    <h2>课程资料</h2>
    <p class="course-files-intro">按课程保存讲义、作业附件和复习资料。文件保存在本浏览器中，换设备时需重新添加。</p>
    <section id="course-files-course-selection" class="course-files-selection" aria-labelledby="course-files-selection-title">
      <div class="course-files-selection-heading">
        <div>
          <h3 id="course-files-selection-title">批量下载课程资料</h3>
          <p>选择一个或多个课程，将资料打包为 ZIP 文件下载。</p>
        </div>
        <div class="course-files-selection-actions">
          <button type="button" class="secondary" data-course-files-select-all>全选</button>
          <button type="button" class="secondary" data-course-files-clear>清空</button>
        </div>
      </div>
      <div class="course-files-selection-options" role="group" aria-labelledby="course-files-selection-title"></div>
      <div class="course-files-download-row">
        <button type="button" id="course-files-download-archive" disabled>下载课程资料归档</button>
        <p id="course-files-selection-summary" class="course-files-selection-summary" role="status" aria-live="polite"></p>
      </div>
    </section>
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
  const selectionOptions = root.querySelector<HTMLElement>('.course-files-selection-options')!
  const selectAllButton = root.querySelector<HTMLButtonElement>('[data-course-files-select-all]')!
  const clearSelectionButton = root.querySelector<HTMLButtonElement>('[data-course-files-clear]')!
  const archiveButton = root.querySelector<HTMLButtonElement>('#course-files-download-archive')!
  const archiveSummary = root.querySelector<HTMLElement>('#course-files-selection-summary')!
  const feedback = (message: string, error = false) => {
    const target = root.querySelector<HTMLElement>('#course-files-feedback')!
    target.textContent = message
    target.classList.toggle('error', error)
  }

  const clearArchiveStatus = () => {
    archiveStatusMessage = ''
    archiveStatusError = false
  }

  const renderSelection = () => {
    const availableFileIds = new Set(files.map((file) => file.id))
    for (const fileId of selectedFileIds) {
      if (!availableFileIds.has(fileId)) selectedFileIds.delete(fileId)
    }
    selectionOptions.innerHTML = courses.length
      ? courses.map((course) => {
        const courseFiles = files.filter((file) => file.course === course)
        const selectedCount = courseFiles.filter((file) => selectedFileIds.has(file.id)).length
        return `<label class="course-files-selection-option">
          <input type="checkbox" data-course-selection="${escapeHtml(course)}" value="${escapeHtml(course)}"${courseFiles.length && selectedCount === courseFiles.length ? ' checked' : ''}${courseFiles.length ? '' : ' disabled'}>
          <span><strong>${escapeHtml(course)}</strong><small>${selectedCount}/${courseFiles.length} 份资料已选</small></span>
        </label>`
      }).join('')
      : '<p class="course-files-empty">暂无可选课程。</p>'
    for (const checkbox of selectionOptions.querySelectorAll<HTMLInputElement>('[data-course-selection]')) {
      const course = checkbox.dataset.courseSelection
      if (!course) continue
      const courseFiles = files.filter((file) => file.course === course)
      const selectedCount = courseFiles.filter((file) => selectedFileIds.has(file.id)).length
      checkbox.indeterminate = selectedCount > 0 && selectedCount < courseFiles.length
    }
    const selectedFiles = files.filter((file) => selectedFileIds.has(file.id))
    selectAllButton.disabled = !files.length || selectedFileIds.size === files.length || archiveGenerating
    clearSelectionButton.disabled = !selectedFileIds.size || archiveGenerating
    archiveButton.disabled = !selectedFiles.length || archiveGenerating
    if (archiveGenerating) {
      archiveSummary.textContent = '正在生成课程资料归档…'
    } else if (archiveStatusMessage) {
      archiveSummary.textContent = archiveStatusMessage
    } else if (!files.length) {
      archiveSummary.textContent = '暂无可下载资料。'
    } else if (!selectedFileIds.size) {
      archiveSummary.textContent = '请选择至少一份资料。'
    } else if (!selectedFiles.length) {
      archiveSummary.textContent = '所选资料无法下载。'
    } else {
      const selectedCourses = new Set(selectedFiles.map((file) => file.course))
      archiveSummary.textContent = `已选择 ${selectedFiles.length} 份资料，来自 ${selectedCourses.size} 门课程。`
    }
    archiveSummary.classList.toggle('error', archiveStatusError && !archiveGenerating)
  }

  const render = () => {
    const selected = courseSelect.value
    const visible = files.filter((file) => file.course === selected)
    list.innerHTML = selected
      ? visible.length
        ? visible.map((file) => `<article class="course-file-card${selectedFileIds.has(file.id) ? ' selected' : ''}" data-course-file="${escapeHtml(file.id)}">
            <div class="course-file-heading">
              <label class="course-file-select"><input type="checkbox" data-course-file-select data-course-file-id="${escapeHtml(file.id)}" aria-label="选择 ${escapeHtml(file.name)} 下载"${selectedFileIds.has(file.id) ? ' checked' : ''}><span>选择下载</span></label>
              <strong>${escapeHtml(file.name)}</strong><span>${escapeHtml(file.kind)}</span>
            </div>
            <p>${escapeHtml(file.note || '暂无备注')}</p>
            <small>${formatSize(file.size)} · 添加于 ${escapeHtml(new Date(file.addedAt).toLocaleDateString('zh-CN'))}</small>
            <div class="course-file-actions"><button type="button" class="secondary" data-course-file-open="${escapeHtml(file.id)}">打开文件</button><button type="button" class="secondary" data-course-file-delete="${escapeHtml(file.id)}">删除</button></div>
          </article>`).join('')
        : '<p class="course-files-empty">这门课程还没有资料。</p>'
      : '<p class="course-files-empty">请先选择一门课程。</p>'
    form.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled = !selected
    renderSelection()
  }

  const loadCourses = async (studentId: string): Promise<string[]> => {
    const response = await tool('query_course_schedule', { student_id: studentId, kind: 'course' })
    return [...new Set((response.items ?? [])
      .map((row) => String(row.title ?? row.course ?? row.course_name ?? row.name ?? '').trim())
      .filter(Boolean))].sort((first, second) => first.localeCompare(second, 'zh-CN'))
  }

  const refresh = async (preferredCourse = '') => {
    const currentOwner = student()
    if (owner && owner !== currentOwner) selectedFileIds.clear()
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
        .concat(fileItems.map((file) => file.course))
        .filter((course, index, values) => course && values.indexOf(course) === index)
        .sort((first, second) => first.localeCompare(second, 'zh-CN'))
      files = fileItems
      const availableFileIds = new Set(files.map((file) => file.id))
      selectedFileIds = new Set([...selectedFileIds].filter((fileId) => availableFileIds.has(fileId)))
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
  root.addEventListener('change', (event) => {
    const target = event.target
    if (!(target instanceof HTMLInputElement)) return
    if (target.matches('[data-course-file-select]')) {
      const fileId = target.dataset.courseFileId
      if (!fileId) return
      if (target.checked) selectedFileIds.add(fileId)
      else selectedFileIds.delete(fileId)
      target.closest<HTMLElement>('[data-course-file]')?.classList.toggle('selected', target.checked)
      clearArchiveStatus()
      renderSelection()
      return
    }
    if (!target.matches('[data-course-selection]')) return
    const course = target.dataset.courseSelection
    if (!course) return
    const courseFileIds = files.filter((file) => file.course === course).map((file) => file.id)
    if (target.checked) {
      for (const fileId of courseFileIds) selectedFileIds.add(fileId)
    } else {
      for (const fileId of courseFileIds) selectedFileIds.delete(fileId)
    }
    clearArchiveStatus()
    render()
  })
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

  const downloadArchive = async () => {
    if (archiveGenerating) return
    const selectedFiles = files.filter((file) => selectedFileIds.has(file.id))
    if (!selectedFiles.length) {
      archiveStatusMessage = '所选课程没有可下载的资料。'
      archiveStatusError = true
      renderSelection()
      return
    }
    archiveGenerating = true
    clearArchiveStatus()
    archiveButton.textContent = '正在生成…'
    renderSelection()
    try {
      const archive = await createCourseFilesArchive(selectedFiles)
      const url = URL.createObjectURL(archive)
      const link = document.createElement('a')
      link.href = url
      link.download = '课程资料归档.zip'
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
      const selectedCourses = new Set(selectedFiles.map((file) => file.course))
      archiveStatusMessage = `归档已生成：${selectedCourses.size} 门课程、${selectedFiles.length} 份资料。`
    } catch (error) {
      archiveStatusMessage = error instanceof Error ? error.message : '课程资料归档生成失败。'
      archiveStatusError = true
    } finally {
      archiveGenerating = false
      archiveButton.textContent = '下载课程资料归档'
      renderSelection()
    }
  }

  root.addEventListener('click', async (event) => {
    const target = event.target
    if (!(target instanceof HTMLElement)) return
    const selectAll = target.closest<HTMLButtonElement>('[data-course-files-select-all]')
    if (selectAll) {
      selectedFileIds = new Set(files.map((file) => file.id))
      clearArchiveStatus()
      render()
      return
    }
    const clearSelection = target.closest<HTMLButtonElement>('[data-course-files-clear]')
    if (clearSelection) {
      selectedFileIds.clear()
      clearArchiveStatus()
      render()
      return
    }
    const downloadButton = target.closest<HTMLButtonElement>('#course-files-download-archive')
    if (downloadButton) {
      await downloadArchive()
      return
    }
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
      selectedFileIds.delete(id)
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

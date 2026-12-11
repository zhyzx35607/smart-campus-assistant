export type CourseFileKind = '讲义' | '作业附件' | '复习资料' | '其他'

export interface CourseFileRecord {
  id: string
  studentId: string
  course: string
  name: string
  kind: CourseFileKind
  note: string
  mimeType: string
  size: number
  addedAt: string
  content: Blob
}

interface CourseFileLinks {
  key: string
  studentId: string
  courseworkId: string
  course: string
  fileIds: string[]
}

const databaseName = 'nebula-course-files-v1'
let databaseRequest: Promise<IDBDatabase> | undefined

function database(): Promise<IDBDatabase> {
  if (!databaseRequest) {
    databaseRequest = new Promise((resolve, reject) => {
      const request = indexedDB.open(databaseName, 1)
      request.onupgradeneeded = () => {
        const db = request.result
        db.createObjectStore('files', { keyPath: 'id' })
        db.createObjectStore('links', { keyPath: 'key' })
      }
      request.onsuccess = () => resolve(request.result)
      request.onerror = () => reject(request.error ?? new Error('课程资料存储无法打开。'))
    })
  }
  return databaseRequest
}

function makeId(): string {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`
}

export async function listCourseFiles(studentId: string, course?: string): Promise<CourseFileRecord[]> {
  const db = await database()
  const transaction = db.transaction('files', 'readonly')
  const records = await new Promise<CourseFileRecord[]>((resolve, reject) => {
    const request = transaction.objectStore('files').getAll()
    request.onsuccess = () => resolve(request.result as CourseFileRecord[])
    request.onerror = () => reject(request.error)
  })
  return records
    .filter((record) => record.studentId === studentId && (!course || record.course === course))
    .sort((first, second) => second.addedAt.localeCompare(first.addedAt))
}

export async function saveCourseFile(
  studentId: string, course: string, file: File, kind: CourseFileKind, note: string,
): Promise<CourseFileRecord> {
  const record: CourseFileRecord = {
    id: makeId(), studentId, course, name: file.name, kind, note: note.trim(),
    mimeType: file.type, size: file.size, addedAt: new Date().toISOString(), content: file,
  }
  const db = await database()
  await new Promise<void>((resolve, reject) => {
    const transaction = db.transaction('files', 'readwrite')
    transaction.objectStore('files').put(record)
    transaction.oncomplete = () => resolve()
    transaction.onerror = () => reject(transaction.error ?? new Error('课程资料保存失败。'))
    transaction.onabort = () => reject(transaction.error ?? new Error('课程资料保存失败。'))
  })
  return record
}

export async function deleteCourseFile(studentId: string, id: string): Promise<void> {
  const db = await database()
  await new Promise<void>((resolve, reject) => {
    const transaction = db.transaction(['files', 'links'], 'readwrite')
    transaction.objectStore('files').delete(id)
    const links = transaction.objectStore('links')
    const request = links.getAll()
    request.onsuccess = () => {
      for (const value of request.result as CourseFileLinks[]) {
        if (value.studentId === studentId && value.fileIds.includes(id)) {
          links.put({ ...value, fileIds: value.fileIds.filter((fileId) => fileId !== id) })
        }
      }
    }
    transaction.oncomplete = () => resolve()
    transaction.onerror = () => reject(transaction.error ?? new Error('课程资料删除失败。'))
    transaction.onabort = () => reject(transaction.error ?? new Error('课程资料删除失败。'))
  })
}

function linkKey(studentId: string, courseworkId: string): string {
  return `${studentId}\u0000${courseworkId}`
}

export async function linkCourseFiles(
  studentId: string, courseworkId: string, course: string, fileIds: string[],
): Promise<void> {
  const available = await listCourseFiles(studentId, course)
  const validIds = [...new Set(fileIds)].filter((id) => available.some((file) => file.id === id))
  const db = await database()
  await new Promise<void>((resolve, reject) => {
    const transaction = db.transaction('links', 'readwrite')
    const store = transaction.objectStore('links')
    if (validIds.length) {
      store.put({ key: linkKey(studentId, courseworkId), studentId, courseworkId, course, fileIds: validIds } satisfies CourseFileLinks)
    } else {
      store.delete(linkKey(studentId, courseworkId))
    }
    transaction.oncomplete = () => resolve()
    transaction.onerror = () => reject(transaction.error ?? new Error('作业资料关联失败。'))
    transaction.onabort = () => reject(transaction.error ?? new Error('作业资料关联失败。'))
  })
}

export async function linkedCourseFiles(studentId: string, courseworkId: string): Promise<string[]> {
  const db = await database()
  return new Promise((resolve, reject) => {
    const transaction = db.transaction('links', 'readonly')
    const request = transaction.objectStore('links').get(linkKey(studentId, courseworkId))
    request.onsuccess = () => resolve((request.result as CourseFileLinks | undefined)?.fileIds ?? [])
    request.onerror = () => reject(request.error)
  })
}

export function openCourseFile(record: CourseFileRecord): void {
  const url = URL.createObjectURL(record.content)
  const link = document.createElement('a')
  link.href = url
  link.target = '_blank'
  link.rel = 'noopener'
  link.download = record.name
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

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

interface CourseFileLinkRecord {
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
      for (const value of request.result as CourseFileLinkRecord[]) {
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
      store.put({ key: linkKey(studentId, courseworkId), studentId, courseworkId, course, fileIds: validIds } satisfies CourseFileLinkRecord)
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
    request.onsuccess = () => resolve((request.result as CourseFileLinkRecord | undefined)?.fileIds ?? [])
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

const zipSignature = {
  localFile: 0x04034b50,
  centralDirectory: 0x02014b50,
  endOfCentralDirectory: 0x06054b50,
} as const

const crc32Table = (() => {
  const table = new Uint32Array(256)
  for (let index = 0; index < table.length; index += 1) {
    let value = index
    for (let bit = 0; bit < 8; bit += 1) value = (value & 1) ? 0xedb88320 ^ (value >>> 1) : value >>> 1
    table[index] = value >>> 0
  }
  return table
})()

function crc32(bytes: Uint8Array): number {
  let value = 0xffffffff
  for (const byte of bytes) value = crc32Table[(value ^ byte) & 0xff] ^ (value >>> 8)
  return (value ^ 0xffffffff) >>> 0
}

function dosDateTime(value: string): { date: number; time: number } {
  const parsed = new Date(value)
  const date = Number.isNaN(parsed.getTime()) ? new Date() : parsed
  const year = Math.min(2107, Math.max(1980, date.getFullYear()))
  return {
    date: ((year - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate(),
    time: (date.getHours() << 11) | (date.getMinutes() << 5) | Math.floor(date.getSeconds() / 2),
  }
}

function archiveSegment(value: string, fallback: string): string {
  const segment = value
    .replace(/[\u0000-\u001f\u007f]/g, '')
    .replace(/[\\/]/g, '_')
    .trim()
  return segment && segment !== '.' && segment !== '..' ? segment : fallback
}

function archiveFileName(value: string): string {
  const segment = archiveSegment(value, '未命名资料')
  const extensionIndex = segment.lastIndexOf('.')
  return extensionIndex > 0
    ? `${segment.slice(0, extensionIndex)}${segment.slice(extensionIndex)}`
    : segment
}

function uniqueArchivePath(course: string, name: string, used: Set<string>, suffixes: Map<string, number>): string {
  const base = `${archiveSegment(course, '未分类课程')}/${archiveFileName(name)}`
  const slash = base.lastIndexOf('/')
  const directory = base.slice(0, slash + 1)
  const fileName = base.slice(slash + 1)
  const extensionIndex = fileName.lastIndexOf('.')
  const stem = extensionIndex > 0 ? fileName.slice(0, extensionIndex) : fileName
  const extension = extensionIndex > 0 ? fileName.slice(extensionIndex) : ''
  let suffix = suffixes.get(base) ?? 1
  let candidate = base
  while (used.has(candidate)) {
    candidate = `${directory}${stem} (${suffix})${extension}`
    suffix += 1
  }
  suffixes.set(base, suffix)
  used.add(candidate)
  return candidate
}

function writeUint16(target: Uint8Array, offset: number, value: number): void {
  new DataView(target.buffer, target.byteOffset, target.byteLength).setUint16(offset, value, true)
}

function writeUint32(target: Uint8Array, offset: number, value: number): void {
  new DataView(target.buffer, target.byteOffset, target.byteLength).setUint32(offset, value >>> 0, true)
}

interface ZipEntry {
  name: Uint8Array
  content: Uint8Array
  crc: number
  date: number
  time: number
  offset: number
}

export async function createCourseFilesArchive(files: CourseFileRecord[]): Promise<Blob> {
  if (files.length > 0xffff) throw new Error('课程资料数量超过归档格式限制。')
  const encoder = new TextEncoder()
  const usedPaths = new Set<string>()
  const pathSuffixes = new Map<string, number>()
  const entries: ZipEntry[] = []
  let localOffset = 0

  const sortedFiles = [...files].sort((first, second) => {
    const courseOrder = first.course.localeCompare(second.course, 'zh-CN')
    if (courseOrder) return courseOrder
    const nameOrder = first.name.localeCompare(second.name, 'zh-CN')
    if (nameOrder) return nameOrder
    return first.id.localeCompare(second.id)
  })

  for (const file of sortedFiles) {
    const content = new Uint8Array(await file.content.arrayBuffer())
    const path = uniqueArchivePath(file.course, file.name, usedPaths, pathSuffixes)
    const name = encoder.encode(path)
    if (name.length > 0xffff) throw new Error(`资料名称过长，无法归档：${file.name}`)
    if (content.length > 0xffffffff || localOffset > 0xffffffff) throw new Error('课程资料大小超过归档格式限制。')
    const timestamp = dosDateTime(file.addedAt)
    const entry: ZipEntry = { name, content, crc: crc32(content), date: timestamp.date, time: timestamp.time, offset: localOffset }
    entries.push(entry)
    localOffset += 30 + name.length + content.length
  }

  if (localOffset > 0xffffffff) throw new Error('课程资料总大小超过归档格式限制。')
  const centralOffset = localOffset
  const centralSize = entries.reduce((size, entry) => size + 46 + entry.name.length, 0)
  if (centralSize > 0xffffffff || centralOffset + centralSize > 0xffffffff) throw new Error('课程资料总大小超过归档格式限制。')

  const chunks: Uint8Array[] = []
  for (const entry of entries) {
    const header = new Uint8Array(30 + entry.name.length)
    writeUint32(header, 0, zipSignature.localFile)
    writeUint16(header, 4, 20)
    writeUint16(header, 6, 0x0800)
    writeUint16(header, 8, 0)
    writeUint16(header, 10, entry.time)
    writeUint16(header, 12, entry.date)
    writeUint32(header, 14, entry.crc)
    writeUint32(header, 18, entry.content.length)
    writeUint32(header, 22, entry.content.length)
    writeUint16(header, 26, entry.name.length)
    writeUint16(header, 28, 0)
    header.set(entry.name, 30)
    chunks.push(header, entry.content)
  }

  for (const entry of entries) {
    const header = new Uint8Array(46 + entry.name.length)
    writeUint32(header, 0, zipSignature.centralDirectory)
    writeUint16(header, 4, 20)
    writeUint16(header, 6, 20)
    writeUint16(header, 8, 0x0800)
    writeUint16(header, 10, 0)
    writeUint16(header, 12, entry.time)
    writeUint16(header, 14, entry.date)
    writeUint32(header, 16, entry.crc)
    writeUint32(header, 20, entry.content.length)
    writeUint32(header, 24, entry.content.length)
    writeUint16(header, 28, entry.name.length)
    writeUint16(header, 30, 0)
    writeUint16(header, 32, 0)
    writeUint16(header, 34, 0)
    writeUint16(header, 36, 0)
    writeUint32(header, 38, 0)
    writeUint32(header, 42, entry.offset)
    header.set(entry.name, 46)
    chunks.push(header)
  }

  const end = new Uint8Array(22)
  writeUint32(end, 0, zipSignature.endOfCentralDirectory)
  writeUint16(end, 4, 0)
  writeUint16(end, 6, 0)
  writeUint16(end, 8, entries.length)
  writeUint16(end, 10, entries.length)
  writeUint32(end, 12, centralSize)
  writeUint32(end, 16, centralOffset)
  writeUint16(end, 20, 0)
  chunks.push(end)
  const blobParts = chunks.map((chunk) => {
    const buffer = new ArrayBuffer(chunk.byteLength)
    new Uint8Array(buffer).set(chunk)
    return buffer
  })
  return new Blob(blobParts, { type: 'application/zip' })
}

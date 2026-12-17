export interface Citation {
  title: string
  article: string
  text: string
}

export interface ChatReply {
  answer: string
  citations: Citation[]
  tool?: string | null
  data?: ToolReply | null
}

export type Fields = Record<string, string | number | undefined>
export type Row = Record<string, string | number | undefined>
export interface ToolReply {
  items?: Row[]
  item?: Row
  rooms?: Row[]
  matches?: Row[]
  download_url?: string
  filename?: string
  date?: string
  start?: string
  end?: string
  conflicts?: Row[]
  answer?: string
  citations?: Citation[]
}

const regulations = [
  ['图书馆借阅办法', '第四条', '本科生可借阅十册普通图书，借期三十天。图书无人预约时可续借一次。', '借书 借阅 续借 图书馆'],
  ['图书馆空间管理办法', '第六条', '图书馆研讨间须由预约人签到，超过预约起始时间十五分钟未签到视为放弃。', '研讨间规则 研讨室规则 签到'],
  ['本科生选课管理办法', '第七条', '学生可于开课后两周内通过教务系统补选或退选，结果以个人课表为准。', '选课 补选 退选'],
  ['学生奖学金评审办法', '第五条', '学业奖学金每学年评审一次，申请人应在学院公告规定时限内提交申请材料。', '奖学金 评审 奖学金申请'],
  ['学生资助管理办法', '第九条', '临时困难补助由学生提交申请，经学院审核后由学生服务中心办理。', '困难补助 助学金 资助'],
  ['学生宿舍管理办法', '第十二条', '住宿设施发生故障时，可在校园服务平台提交报修工单，并查询受理进度。', '宿舍 报修 维修'],
  ['本科考试管理办法', '第八条', '因疾病等原因无法参加考试的学生，应在考试前提交缓考申请及证明材料。', '缓考 考试规定'],
  ['本科生学籍管理办法', '第十条', '休学申请由学生通过教务系统提交，经学院审核后报教务部门审批。', '休学 学籍'],
  ['学生服务中心办事指南', '第三条', '学生可在自助终端打印在读证明，需人工办理时可到学生服务中心。', '在读证明 学生证明'],
  ['校园卡管理办法', '第六条', '校园卡遗失后可在校园服务平台挂失，补卡前找回时可申请解除挂失。', '校园卡 挂失 补卡'],
  ['校园网使用指南', '第四条', '校园网账号由学校统一身份认证系统管理，可通过自助服务页重置密码。', '校园网 网络 密码'],
  ['校园体育场地管理办法', '第六条', '室内体育场地可提前三天预约，使用人须在预约时段凭学生凭证入场。', '体育馆 体育场地 球场'],
]

export function policy(query: string): ChatReply {
  const citations = regulations
    .filter(([, , , keywords]) => keywords.split(' ').some((keyword) => query.includes(keyword)))
    .map(([title, article, text]) => ({ title, article, text }))
  return {
    answer: citations.length ? citations.map((citation) => citation.text).join('\n') : '现有校园规章资料中没有足够依据回答这项问题。',
    citations,
  }
}

const schedules = [
  { id: 1, student_id: 'demo-001', weekday: 1, kind: 'course', title: '数据素养', classroom_id: 'orbit-101', start: '09:00', end: '10:30', location: '星轨教学楼 101' },
  { id: 2, student_id: 'demo-001', weekday: 2, kind: 'course', title: '数字叙事', classroom_id: 'light-302', start: '13:00', end: '14:30', location: '晨光教学楼 302' },
  { id: 3, student_id: 'demo-001', weekday: 3, kind: 'course', title: '星图设计', classroom_id: 'orbit-204', start: '14:00', end: '15:30', location: '星轨教学楼 204' },
  { id: 4, student_id: 'demo-001', weekday: 5, kind: 'course', title: '协作写作', classroom_id: 'light-201', start: '10:00', end: '11:30', location: '晨光教学楼 201' },
  { id: 5, student_id: 'demo-001', weekday: 5, kind: 'exam', title: '数据素养期末考', classroom_id: 'light-302', start: '10:00', end: '11:30', location: '晨光教学楼 302' },
  { id: 6, student_id: 'demo-002', weekday: 2, kind: 'course', title: '校园生态', classroom_id: 'light-201', start: '13:30', end: '15:00', location: '晨光教学楼 201' },
]

const classrooms = [
  { id: 'orbit-101', name: '101', building: '星轨教学楼', capacity: 28, campus: '星轨校区', room_type: '普通教室' },
  { id: 'orbit-204', name: '204', building: '星轨教学楼', capacity: 48, campus: '星轨校区', room_type: '阶梯教室' },
  { id: 'light-201', name: '201', building: '晨光教学楼', capacity: 60, campus: '晨光校区', room_type: '普通教室' },
  { id: 'light-302', name: '302', building: '晨光教学楼', capacity: 36, campus: '晨光校区', room_type: '阶梯教室' },
]

const rooms = [
  { id: 'R101', name: '图书馆 R101', capacity: 4 },
  { id: 'R102', name: '图书馆 R102', capacity: 8 },
]

const seedItems = [
  { id: 1, title: '蓝色保温杯', description: '杯身有一枚星形贴纸。', area: '图书馆', location: '星图图书馆二楼阅览区', category: '水杯', occurred_at: localDateTime(3), created_at: localDateTime(3), contact_preference: 'public_location', contact_detail: '星图图书馆服务台代为联系', kind: 'found', status: 'open', student_id: 'demo-002', version: 1 },
  { id: 2, title: '灰色笔袋', description: '内有两支黑色签字笔。', area: '教学楼', location: '星轨教学楼 204 教室', category: '文具', occurred_at: localDateTime(1), created_at: localDateTime(1), contact_preference: 'campus_security', contact_detail: '请通过校园保卫处联系', kind: 'lost', status: 'open', student_id: 'demo-002', version: 1 },
]

function localDateTime(daysAgo = 0) {
  const date = new Date()
  date.setDate(date.getDate() - daysAgo)
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset())
  return date.toISOString().slice(0, 16)
}

const weekNumber = (date: string) => new Date(date + 'T12:00:00Z').getUTCDay() || 7
export const overlaps = (firstStart: string, firstEnd: string, secondStart: string, secondEnd: string) =>
  firstStart < secondEnd && secondStart < firstEnd

function occursOn(schedule: { weekday?: number; date?: string }, date: string): boolean {
  return schedule.date ? schedule.date === date : schedule.weekday === weekNumber(date)
}

function required(value?: string | number): string {
  if (value === undefined || !String(value).trim()) throw Error('请填写必填字段。')
  return String(value).trim()
}

function dateRange(fields: Fields) {
  const date = required(fields.date)
  const start = required(fields.start)
  const end = required(fields.end)
  const time = /^(?:[01]\d|2[0-3]):[0-5]\d$/
  const parsed = new Date(date + 'T12:00:00Z')
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || Number.isNaN(+parsed) || parsed.toISOString().slice(0, 10) !== date || !time.test(start) || !time.test(end) || start >= end) {
    throw Error('请填写有效日期，且结束时间晚于开始时间。')
  }
  return { date, start, end }
}

export interface DemoState {
  bookings: Row[]
  lostItems: Row[]
  lostClaims: Row[]
  studySessions: DemoStudySession[]
}

export interface DemoStudySession {
  id: number
  student_id: string
  course: string
  starts_at: string
  location: string
  capacity: number
  note: string
  member_ids: string[]
  status: 'open' | 'full'
}

export interface DemoStudySessionView extends DemoStudySession {
  participant_count: number
  joined_by_me: boolean
}

export function initialState(): DemoState {
  return { bookings: [], lostItems: seedItems.map((item) => ({ ...item })), lostClaims: [], studySessions: [] }
}

function studySessionView(session: DemoStudySession, student_id: string): DemoStudySessionView {
  const member_ids = Array.isArray(session.member_ids) ? session.member_ids : []
  const capacity = session.capacity
  const status = member_ids.length >= capacity ? 'full' : 'open'
  return {
    ...session,
    member_ids,
    participant_count: member_ids.length,
    joined_by_me: member_ids.includes(student_id),
    status,
  }
}

export function demoListStudySessions(student_id: string, query: string, state: DemoState) {
  const normalized = query.trim().toLocaleLowerCase()
  const items = state.studySessions
    .filter((session) => Date.parse(session.starts_at) > Date.now())
    .filter((session) => !normalized || [session.course, session.location, session.note]
      .some((value) => String(value ?? '').toLocaleLowerCase().includes(normalized)))
    .sort((left, right) => String(left.starts_at).localeCompare(String(right.starts_at)))
    .map((session) => studySessionView(session, student_id))
  return { items }
}

export function demoCreateStudySession(fields: Fields, state: DemoState) {
  const student_id = required(fields.student_id)
  const course = required(fields.course)
  const starts_at = required(fields.starts_at)
  const location = required(fields.location)
  const capacity = Number(fields.capacity)
  if (Number.isNaN(Date.parse(starts_at)) || Date.parse(starts_at) <= Date.now()) throw Error('请选择未来的自习时间。')
  if (!Number.isInteger(capacity) || capacity < 2 || capacity > 30) throw Error('人数上限须为 2 到 30 人。')
  const item: DemoStudySession = {
    id: 1 + Math.max(0, ...state.studySessions.map((session) => session.id)), student_id, course, starts_at, location,
    capacity, note: String(fields.note ?? '').trim(), member_ids: [student_id], status: 'open',
  }
  state.studySessions.push(item)
  return { item: studySessionView(item, student_id) }
}

export function demoJoinStudySession(id: number, student_id: string, state: DemoState) {
  const session = state.studySessions.find((item) => Number(item.id) === id)
  if (!session) throw Error('自习小组不存在。')
  if (Date.parse(session.starts_at) <= Date.now()) throw Error('自习小组已开始，无法加入。')
  const view = studySessionView(session, student_id)
  const member_ids = view.member_ids
  if (member_ids.includes(student_id)) throw Error('你已加入该小组。')
  if (view.status !== 'open') throw Error('该小组人数已满。')
  member_ids.push(student_id)
  session.member_ids = member_ids
  return { item: studySessionView(session, student_id) }
}

export function demoLeaveStudySession(id: number, student_id: string, state: DemoState) {
  const session = state.studySessions.find((item) => Number(item.id) === id)
  if (!session) throw Error('自习小组不存在。')
  const member_ids = Array.isArray(session.member_ids) ? session.member_ids : []
  if (!member_ids.includes(student_id)) throw Error('你尚未加入该小组。')
  session.member_ids = member_ids.filter((member) => member !== student_id)
  return { item: studySessionView(session, student_id) }
}

function ensureLostClaims(state: DemoState) {
  state.lostClaims ??= []
  return state.lostClaims
}

function lostStatus(item: Row, claims: Row[]) {
  if (item.status === 'resolved') return 'resolved'
  if (item.status === 'claimed') {
    const claim = claims.find((entry) => Number(entry.item_id) === Number(item.id) && ['pending', 'approved', 'completed'].includes(String(entry.status)))
    return claim?.status === 'approved' || claim?.status === 'completed' ? 'handoff' : 'pending_review'
  }
  const created = Date.parse(String(item.created_at ?? ''))
  if (item.status === 'open' && Number.isFinite(created) && Date.now() - created > 30 * 24 * 60 * 60 * 1000) return 'expired'
  return item.status === 'expired' ? 'expired' : 'open'
}

function lostItemView(item: Row, studentId: string, state: DemoState) {
  const claims = ensureLostClaims(state)
  const owner = item.student_id === studentId
  const activeClaim = claims.find((claim) => Number(claim.item_id) === Number(item.id) && ['pending', 'approved', 'completed'].includes(String(claim.status)))
  const myClaim = activeClaim?.claimant_id === studentId ? {
    id: activeClaim.id,
    question: activeClaim.question,
    status: activeClaim.status,
    ...(activeClaim.status === 'approved' || activeClaim.status === 'completed' ? { contact_detail: activeClaim.contact_detail } : {}),
  } : null
  const claimRequests = owner ? claims.filter((claim) => Number(claim.item_id) === Number(item.id)).map((claim) => ({
    id: claim.id,
    claimant_id: claim.claimant_id,
    question: claim.question,
    status: claim.status,
  })) : []
  const approved = activeClaim && ['approved', 'completed'].includes(String(activeClaim.status))
  const { contact_detail: _privateContact, student_id: _ownerId, ...publicFields } = item
  return {
    ...publicFields,
    area: item.area ?? '校园其他区域',
    category: item.category ?? '其他',
    occurred_at: item.occurred_at ?? item.created_at,
    contact_preference: item.contact_preference ?? 'in_app',
    status: lostStatus(item, claims),
    is_owner: owner,
    my_claim: myClaim,
    claim_requests: claimRequests,
    contact_exchange: approved ? {
      owner: item.contact_detail ?? '通过校园服务台联系',
      claimant: activeClaim.contact_detail ?? '通过校园服务台联系',
    } : null,
  }
}

export function demoListLostFoundItems(fields: Fields, state: DemoState) {
  const query = String(fields.query ?? '').trim().toLocaleLowerCase()
  const studentId = String(fields.student_id ?? '')
  const items = state.lostItems.filter((item) => {
    const status = lostStatus(item, ensureLostClaims(state))
    const date = String(item.occurred_at ?? item.created_at ?? '').slice(0, 10)
    return (!fields.status || status === fields.status) &&
      (!fields.area || item.area === fields.area) &&
      (!fields.from_date || date >= String(fields.from_date)) &&
      (!fields.to_date || date <= String(fields.to_date)) &&
      [item.title, item.description, item.area, item.location, item.category].join(' ').toLocaleLowerCase().includes(query)
  }).map((item) => lostItemView(item, studentId, state))
  return { items }
}

export function demoCreateLostFoundItem(fields: Fields, state: DemoState) {
  const student_id = required(fields.student_id)
  const title = required(fields.title)
  const description = required(fields.description)
  const kind = required(fields.kind)
  if (kind !== 'lost' && kind !== 'found') throw Error('请选择寻物或招领。')
  const occurred_at = required(fields.occurred_at)
  if (Number.isNaN(Date.parse(occurred_at))) throw Error('请选择有效的物品时间。')
  const item: Row = {
    id: nextId(state.lostItems), student_id, kind, title, description,
    category: required(fields.category), area: required(fields.area), location: required(fields.location),
    occurred_at, created_at: new Date().toISOString(), photo_data: fields.photo_data,
    contact_preference: required(fields.contact_preference), contact_detail: fields.contact_detail,
    status: 'open', version: 1,
  }
  state.lostItems.unshift(item)
  return { item: lostItemView(item, student_id, state) }
}

export function demoCreateLostFoundClaim(itemId: number, fields: Fields, state: DemoState) {
  const student_id = required(fields.student_id)
  const item = state.lostItems.find((candidate) => Number(candidate.id) === itemId)
  if (!item) throw Error('没有找到这条物品登记。')
  if (item.student_id === student_id) throw Error('不能申请认领自己发布的登记。')
  if (lostStatus(item, ensureLostClaims(state)) !== 'open') throw Error('该登记当前不接受认领。')
  const question = required(fields.question)
  const claims = ensureLostClaims(state)
  const claim = {
    id: nextId(claims), item_id: itemId, claimant_id: student_id, question,
    contact_detail: fields.contact_detail, status: 'pending',
  }
  claims.push(claim)
  item.status = 'claimed'
  item.version = Number(item.version ?? 1) + 1
  return { claim: { ...claim, contact_detail: undefined }, item: lostItemView(item, student_id, state) }
}

export function demoDecideLostFoundClaim(claimId: number, fields: Fields, state: DemoState) {
  const student_id = required(fields.student_id)
  const decision = required(fields.decision)
  if (decision !== 'approve' && decision !== 'reject') throw Error('请选择批准或拒绝。')
  const claim = ensureLostClaims(state).find((entry) => Number(entry.id) === claimId)
  if (!claim) throw Error('没有找到这条认领申请。')
  const item = state.lostItems.find((candidate) => Number(candidate.id) === Number(claim.item_id))
  if (!item || item.student_id !== student_id) throw Error('只有发布者可以审核认领申请。')
  if (claim.status !== 'pending') throw Error('这条申请已经处理。')
  claim.status = decision === 'approve' ? 'approved' : 'rejected'
  item.status = decision === 'approve' ? 'claimed' : 'open'
  item.version = Number(item.version ?? 1) + 1
  return {
    claim: { ...claim, ...(decision === 'approve' ? {} : { contact_detail: undefined }) },
    item: lostItemView(item, student_id, state),
  }
}

export function demoCompleteLostFoundHandoff(itemId: number, fields: Fields, state: DemoState) {
  const student_id = required(fields.student_id)
  const item = state.lostItems.find((candidate) => Number(candidate.id) === itemId)
  if (!item) throw Error('没有找到这条物品登记。')
  const claim = ensureLostClaims(state).find((entry) => Number(entry.item_id) === itemId && entry.status === 'approved')
  if (!claim || (item.student_id !== student_id && claim.claimant_id !== student_id)) throw Error('只有双方可以确认交接。')
  item.status = 'resolved'
  claim.status = 'completed'
  item.version = Number(item.version ?? 1) + 1
  return { item: lostItemView(item, student_id, state) }
}

function findForUpdate(items: Row[], id?: string | number, version?: string | number) {
  const item = items.find((candidate) => candidate.id === Number(id))
  if (!item) throw Error('记录不存在。')
  if (item.version !== Number(version)) throw Error('记录已更新，请重新加载。')
  return item
}

function nextId(items: Row[]) {
  return 1 + Math.max(0, ...items.map((item) => Number(item.id)))
}

function manageBooking(fields: Fields, state: DemoState): ToolReply {
  if (fields.action === 'list') {
    return { rooms, items: state.bookings.filter((item) => item.student_id === fields.student_id) }
  }
  const student_id = required(fields.student_id)
  if (fields.action === 'book') {
    const room_id = required(fields.room_id).toUpperCase()
    const { date, start, end } = dateRange(fields)
    if (!rooms.some((room) => room.id === room_id)) throw Error('研讨间不存在。')
    if (state.bookings.some((item) => item.room_id === room_id && item.date === date && item.status === 'booked' && overlaps(start, end, String(item.start), String(item.end)))) {
      throw Error('该研讨间在所选时段已被预约。')
    }
    const item = { id: nextId(state.bookings), student_id, room_id, date, start, end, status: 'booked', version: 1 }
    state.bookings.push(item)
    return { item }
  }
  if (fields.action === 'cancel') {
    const item = findForUpdate(state.bookings, fields.booking_id, fields.version)
    if (item.student_id !== student_id || item.status !== 'booked') throw Error('无法取消该预约。')
    item.status = 'cancelled'
    item.version = Number(item.version) + 1
    return { item }
  }
  throw Error('未知预约操作。')
}

function manageLostItem(fields: Fields, state: DemoState): ToolReply {
  const student_id = required(fields.student_id)
  if (fields.action === 'post') {
    const title = required(fields.title)
    const description = required(fields.description)
    const location = required(fields.location)
    const kind = required(fields.kind)
    if (kind !== 'lost' && kind !== 'found') throw Error('请选择有效的发布类别。')
    const item = { id: nextId(state.lostItems), student_id, title, description, location, kind, status: 'open', version: 1 }
    const items = state.lostItems.filter((entry) =>
      entry.kind !== kind && entry.status === 'open' && (String(entry.title).includes(title) || title.includes(String(entry.title)) || entry.location === location),
    )
    state.lostItems.unshift(item)
    return { item, items }
  }
  const item = findForUpdate(state.lostItems, fields.item_id, fields.version)
  if (fields.action === 'claim' && item.status === 'open' && item.student_id !== student_id && item.kind === 'found') {
    item.status = 'claimed'
    item.claimant_id = student_id
  } else if (fields.action === 'resolve' && item.status === 'claimed' && item.student_id === student_id) {
    item.status = 'resolved'
  } else {
    throw Error('当前发布状态不支持这项操作。')
  }
  item.version = Number(item.version) + 1
  return { item }
}

export function demoTool(name: string, fields: Fields, state: DemoState): ToolReply {
  switch (name) {
    case 'query_course_schedule':
      return { items: schedules.filter((item) => item.student_id === fields.student_id &&
        (!fields.weekday || Number(fields.weekday) === item.weekday) && (!fields.kind || item.kind === fields.kind)) }
    case 'find_empty_classrooms': {
      const { date, start, end } = dateRange(fields)
      const ownCourses = schedules.filter((course) => course.student_id === fields.student_id &&
        course.kind === 'course' && occursOn(course, date))
      const conflicts = ownCourses.filter((course) => overlaps(start, end, course.start, course.end))
      if (conflicts.length) {
        return {
          date, start, end,
          conflicts: conflicts.map(({ title, location, start: courseStart, end: courseEnd }) => ({
            title, date, start: courseStart, end: courseEnd, location,
          })),
          items: [],
        }
      }
      const selectedCampus = String(fields.campus || '').trim().toLocaleLowerCase()
      const selectedType = String(fields.room_type || '').trim().toLocaleLowerCase()
      const selectedBuilding = String(fields.building || '').trim().toLocaleLowerCase()
      const minimumCapacity = fields.min_capacity === undefined || fields.min_capacity === ''
        ? undefined
        : Number(fields.min_capacity)
      const items = classrooms.filter((room) => (!selectedCampus || room.campus.toLocaleLowerCase() === selectedCampus) &&
        (!selectedType || room.room_type.toLocaleLowerCase() === selectedType) &&
        (!selectedBuilding || room.building.toLocaleLowerCase() === selectedBuilding) &&
        (minimumCapacity === undefined || room.capacity >= minimumCapacity) &&
        !schedules.some((schedule) => schedule.classroom_id === room.id && occursOn(schedule, date) &&
          overlaps(start, end, schedule.start, schedule.end)),
      ).map((room) => ({
        ...room, location: `${room.building} ${room.name}`, available_date: date,
        available_from: start, available_until: end,
      }))
      return { date, start, end, conflicts: [], items }
    }
    case 'book_study_room':
      return manageBooking(fields, state)
    case 'search_lost_and_found': {
      const query = String(fields.query || '').trim().toLowerCase()
      return { items: state.lostItems.filter((item) => (!fields.status || item.status === fields.status) &&
        [item.title, item.description, item.location].join(' ').toLowerCase().includes(query)) }
    }
    case 'post_lost_item':
      return manageLostItem(fields, state)
    case 'search_campus_policy':
      return policy(required(fields.query))
    default:
      throw Error('不支持该校园工具。')
  }
}

export function demoChat(message: string, studentId: string, state: DemoState): ChatReply {
  if (/预约|取消预约/.test(message) && /研讨/.test(message)) {
    return { answer: '可在「研讨间」填写日期与时段，提交或取消预约。', citations: [] }
  }
  if (/空教室|自习室/.test(message)) {
    return { answer: '可在「空教室」按教学楼、时段和容量查询。', citations: [] }
  }
  if (/失物|招领|丢了/.test(message)) {
    const tool = 'search_lost_and_found'
    return { answer: '这里是当前可认领的失物记录。也可以在「失物广场」按关键词查找或发布。', citations: [], tool, data: demoTool(tool, { status: 'open' }, state) }
  }
  if (/课表|考试安排/.test(message)) {
    const tool = 'query_course_schedule'
    const weekdays: Record<string, number> = { 一: 1, 二: 2, 三: 3, 四: 4, 五: 5, 六: 6, 日: 7, 天: 7 }
    const weekday = message.match(/(?:周|星期)([一二三四五六日天])/u)?.[1]
    const data = demoTool(tool, { student_id: studentId, weekday: weekday ? weekdays[weekday] : undefined, kind: message.includes('考试安排') ? 'exam' : undefined }, state)
    return { answer: data.items?.length ? '已找到符合条件的安排。' : '没有符合条件的安排。', citations: [], tool, data }
  }
  return policy(message)
}

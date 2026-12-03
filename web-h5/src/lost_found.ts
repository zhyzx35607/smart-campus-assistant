import {
  completeLostFoundHandoff, createLostFoundClaim, createLostFoundItem,
  decideLostFoundClaim, listLostFoundItems,
} from './api'
import type { LostFoundItem } from './api'
import type { Fields } from './demo'

const escape = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

const statuses: Record<string, string> = {
  open: '待认领', pending_review: '待审核', handoff: '待交接', resolved: '已完成', expired: '已过期',
}

const preferences: Record<string, string> = {
  in_app: '通过校园助手联系', public_location: '在校内公共地点交接', campus_security: '通过校园保卫处联系',
}

const areas = ['图书馆', '教学楼', '宿舍区', '食堂', '体育场馆', '校园其他区域']
const areaOptions = (selected = '') => areas.map((area) =>
  `<option value="${escape(area)}" ${area === selected ? 'selected' : ''}>${escape(area)}</option>`,
).join('')

const localDateTime = () => {
  const date = new Date()
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset())
  return date.toISOString().slice(0, 16)
}

function formFields(form: HTMLFormElement): Fields {
  return Object.fromEntries(Array.from(new FormData(form), ([name, value]) => {
    const text = String(value).trim()
    return [name, text || undefined]
  }))
}

function photoData(file: File): Promise<string> {
  const allowed = ['image/jpeg', 'image/png', 'image/webp']
  if (!allowed.includes(file.type)) return Promise.reject(Error('请选择 JPG、PNG 或 WebP 图片。'))
  if (file.size > 12 * 1024 * 1024) return Promise.reject(Error('图片不能超过 12 MB。'))

  if (typeof createImageBitmap === 'function') {
    return createImageBitmap(file).then((bitmap) => new Promise<string>((resolve, reject) => {
      const scale = Math.min(1, 1000 / Math.max(bitmap.width, bitmap.height))
      const canvas = document.createElement('canvas')
      canvas.width = Math.max(1, Math.round(bitmap.width * scale))
      canvas.height = Math.max(1, Math.round(bitmap.height * scale))
      const context = canvas.getContext('2d')
      if (!context) {
        bitmap.close()
        reject(Error('无法读取这张图片。'))
        return
      }
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
      bitmap.close()
      canvas.toBlob((blob) => {
        if (!blob) {
          reject(Error('无法处理这张图片。'))
          return
        }
        if (blob.size > 2 * 1024 * 1024) {
          reject(Error('压缩后的图片仍超过 2 MB，请选择较小的图片。'))
          return
        }
        const reader = new FileReader()
        reader.onload = () => resolve(String(reader.result))
        reader.onerror = () => reject(Error('无法读取这张图片。'))
        reader.readAsDataURL(blob)
      }, 'image/jpeg', .78)
    }))
  }

  if (file.size > 2 * 1024 * 1024) return Promise.reject(Error('图片不能超过 2 MB。'))
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(Error('无法读取这张图片。'))
    reader.readAsDataURL(file)
  })
}

function dateLabel(value: unknown) {
  if (!value) return '时间未填写'
  const date = new Date(String(value))
  return Number.isNaN(date.getTime()) ? String(value) : new Intl.DateTimeFormat('zh-CN', {
    month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit',
  }).format(date)
}

function renderClaimRequest(claim: NonNullable<LostFoundItem['claim_requests']>[number], ownerView: boolean) {
  const review = claim.status === 'pending' && ownerView
    ? `<div class="lf-actions"><button type="button" data-review="approve" data-claim-id="${escape(claim.id)}">批准认领</button><button type="button" class="secondary" data-review="reject" data-claim-id="${escape(claim.id)}">拒绝</button></div>`
    : ''
  return `<section class="lf-claim-request"><strong>认领申请 · ${escape(claim.status === 'pending' ? '待审核' : claim.status === 'approved' ? '已批准' : '已拒绝')}</strong>
    <p>${escape(claim.question)}</p>${claim.claimant_id ? `<small>申请人 ${escape(claim.claimant_id)}</small>` : ''}${review}</section>`
}

function renderContactExchange(item: LostFoundItem) {
  if (!item.contact_exchange) return ''
  return `<section class="lf-contact" aria-label="已批准后开放的联系信息"><strong>联系信息已开放</strong>
    <p>发布者 · ${escape(item.contact_exchange.owner || preferences[item.contact_preference] || '通过校园助手联系')}</p>
    <p>认领者 · ${escape(item.contact_exchange.claimant || '通过校园助手联系')}</p>
    <small>请在校内公共地点完成交接。</small></section>`
}

function renderItem(item: LostFoundItem) {
  const kind = item.kind === 'found' ? '招领' : '寻物'
  const status = statuses[item.status] ?? item.status
  const photo = typeof item.photo_data === 'string' && /^data:image\/(?:jpeg|png|webp);base64,/i.test(item.photo_data)
    ? `<img class="lf-photo" src="${escape(item.photo_data)}" alt="${escape(item.title)} 的物品照片">` : ''
  const requests = (item.claim_requests ?? []).map((claim) => renderClaimRequest(claim, item.is_owner)).join('')
  const ownClaim = item.my_claim ? renderClaimRequest(item.my_claim, false) : ''
  const claimForm = item.status === 'open' && !item.is_owner
    ? `<details class="lf-claim-form"><summary>申请认领</summary><form data-claim-item="${escape(item.id)}" class="fields">
      <label class="wide">请描述一项只有物主知道的细节<textarea name="question" rows="2" maxlength="500" required></textarea></label>
      <label class="wide">交接联系信息（批准后才会向双方开放）<input name="contact_detail" maxlength="120" placeholder="可留空，由校内服务台联系"></label>
      <button>提交认领申请</button></form></details>`
    : ''
  const complete = item.status === 'handoff'
    ? `<button type="button" data-complete-handoff="${escape(item.id)}">确认交接完成</button>` : ''

  return `<article class="lf-card">
    ${photo}<div class="lf-card-body"><div class="lf-card-title"><div><span class="lf-kind">${kind} · ${escape(item.category)}</span><h3>${escape(item.title)}</h3></div><span class="lf-status" data-status="${escape(item.status)}">${escape(status)}</span></div>
    <p class="lf-description">${escape(item.description)}</p>
    <dl class="lf-details"><div><dt>区域</dt><dd>${escape(item.area)}</dd></div><div><dt>大致地点</dt><dd>${escape(item.location)}</dd></div><div><dt>发现/遗失时间</dt><dd>${escape(dateLabel(item.occurred_at))}</dd></div><div><dt>联系偏好</dt><dd>${escape(preferences[item.contact_preference] ?? item.contact_preference)}</dd></div></dl>
    ${item.is_owner ? requests : ownClaim}${renderContactExchange(item)}${claimForm}${complete ? `<div class="lf-actions">${complete}</div>` : ''}</div>
  </article>`
}

export function mountLostFound(root: HTMLElement, getStudent: () => string) {
  root.innerHTML = `<div class="lf-toolbar"><p>先提交物品线索，再通过认领问题核对身份。联系方式仅在发布者批准后开放。</p><button type="button" class="secondary" data-refresh-lost>刷新</button></div>
    <form id="lf-search" class="fields lf-search">
      <label>关键词<input name="query" placeholder="物品、描述或地点"></label>
      <label>校园区域<select name="area"><option value="">全部区域</option>${areaOptions()}</select></label>
      <label>从日期<input type="date" name="from_date"></label><label>至日期<input type="date" name="to_date"></label>
      <label>状态<select name="status"><option value="">全部</option><option value="open">待认领</option><option value="pending_review">待审核</option><option value="handoff">待交接</option><option value="resolved">已完成</option><option value="expired">已过期</option></select></label>
      <button>搜索物品</button>
    </form>
    <div class="lf-report-toggle"><h3>发布物品信息</h3><button type="button" class="secondary" data-toggle-report aria-expanded="false">填写报告</button></div>
    <form id="lf-report" class="fields lf-report" hidden>
      <label>登记类型<select name="kind"><option value="lost">寻物</option><option value="found">招领</option></select></label>
      <label>类别<select name="category"><option>电子设备</option><option>证件卡片</option><option>钥匙</option><option>书籍</option><option>文具</option><option>水杯</option><option>衣物</option><option>其他</option></select></label>
      <label>物品名称<input name="title" maxlength="80" required></label>
      <label>校园区域<select name="area" required>${areaOptions()}</select></label>
      <label>大致地点<input name="location" maxlength="100" placeholder="例如：图书馆二楼靠窗区域" required></label>
      <label>发现/遗失时间<input name="occurred_at" type="datetime-local" value="${localDateTime()}" required></label>
      <label>物品照片<input name="photo" type="file" accept="image/jpeg,image/png,image/webp"></label>
      <label>联系偏好<select name="contact_preference"><option value="in_app">通过校园助手联系</option><option value="public_location">在校内公共地点交接</option><option value="campus_security">通过校园保卫处联系</option></select></label>
      <label class="wide">物品描述<textarea name="description" rows="3" maxlength="500" placeholder="颜色、特征或其他有助核对的信息" required></textarea></label>
      <label class="wide">交接联系信息（批准认领后才会开放）<input name="contact_detail" maxlength="120" placeholder="可留空，由校内服务台联系"></label>
      <button>发布信息</button>
    </form>
    <div id="lf-message" role="status" aria-live="polite"></div><div id="lf-results" class="lf-results" aria-live="polite"></div>`

  const message = root.querySelector<HTMLElement>('#lf-message')!
  const results = root.querySelector<HTMLElement>('#lf-results')!
  const announce = (text: string, error = false) => {
    message.innerHTML = `<p class="notice${error ? ' error' : ''}">${escape(text)}</p>`
  }
  const refresh = async () => {
    const filters = formFields(root.querySelector<HTMLFormElement>('#lf-search')!)
    const { items } = await listLostFoundItems(getStudent(), filters)
    results.innerHTML = items.length ? items.map(renderItem).join('') : '<p class="notice">没有找到符合条件的登记。</p>'
  }

  root.querySelector<HTMLButtonElement>('[data-toggle-report]')!.addEventListener('click', (event) => {
    const button = event.currentTarget as HTMLButtonElement
    const report = root.querySelector<HTMLFormElement>('#lf-report')!
    report.hidden = !report.hidden
    button.setAttribute('aria-expanded', String(!report.hidden))
    if (!report.hidden) report.querySelector<HTMLInputElement>('[name="title"]')?.focus()
  })

  root.addEventListener('submit', async (event) => {
    const form = (event.target as HTMLElement).closest<HTMLFormElement>('form')
    if (!form) return
    event.preventDefault()
    const button = form.querySelector<HTMLButtonElement>('button[type="submit"], button:not([type])')
    if (button?.disabled) return
    if (button) button.disabled = true
    try {
      if (form.id === 'lf-search') {
        await refresh()
      } else if (form.id === 'lf-report') {
        const fields = formFields(form)
        const file = (new FormData(form).get('photo'))
        if (file instanceof File && file.size) fields.photo_data = await photoData(file)
        fields.occurred_at = new Date(String(fields.occurred_at)).toISOString()
        fields.student_id = getStudent()
        await createLostFoundItem(fields)
        form.reset()
        form.querySelector<HTMLInputElement>('[name="occurred_at"]')!.value = localDateTime()
        form.hidden = true
        root.querySelector<HTMLButtonElement>('[data-toggle-report]')!.setAttribute('aria-expanded', 'false')
        announce('已发布。状态可在物品卡片中查看。')
        await refresh()
      } else if (form.dataset.claimItem) {
        const fields = formFields(form)
        fields.student_id = getStudent()
        await createLostFoundClaim(Number(form.dataset.claimItem), fields)
        announce('认领申请已发送，等待发布者审核。')
        await refresh()
      }
    } catch (error) {
      announce(error instanceof Error ? error.message : '操作未完成，请稍后重试。', true)
    } finally {
      if (button) button.disabled = false
    }
  })

  root.addEventListener('click', async (event) => {
    const target = (event.target as HTMLElement).closest<HTMLButtonElement>('button')
    if (!target) return
    try {
      if (target.hasAttribute('data-refresh-lost')) {
        await refresh()
      } else if (target.dataset.review) {
        target.disabled = true
        await decideLostFoundClaim(Number(target.dataset.claimId), { student_id: getStudent(), decision: target.dataset.review })
        announce(target.dataset.review === 'approve' ? '认领已批准。联系信息已向双方开放。' : '已拒绝这条认领申请。')
        await refresh()
      } else if (target.dataset.completeHandoff) {
        target.disabled = true
        await completeLostFoundHandoff(Number(target.dataset.completeHandoff), { student_id: getStudent(), action: 'complete' })
        announce('交接已完成。')
        await refresh()
      }
    } catch (error) {
      announce(error instanceof Error ? error.message : '操作未完成，请稍后重试。', true)
    } finally {
      target.disabled = false
    }
  })

  return { refresh }
}

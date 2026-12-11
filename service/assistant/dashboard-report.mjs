import { readFileSync } from 'node:fs'
import { escapeHtml as h, renderChart } from './report-charts.mjs'
import { ApiError as HttpError } from './api-error.mjs'
import { serviceRegion } from './region.mjs'

const styles = readFileSync(new URL('./dashboard-report.css', import.meta.url), 'utf8')
const services = { settlement: '정주환경 추천', population: '인구소멸 위험 진단', commerce: '상권 활력 분석' }
const bad = () => {
  throw new HttpError(400, 'INVALID_REPORT', '보고서 내용을 확인할 수 없습니다.')
}
function list(value, max) {
  if (value === undefined) return []
  if (!Array.isArray(value) || value.length > max) bad()
  return value
}
function string(value, max = 3000) {
  if (value === undefined || value === null) return ''
  if (typeof value !== 'string' && !(typeof value === 'number' && Number.isFinite(value))) bad()
  if (String(value).length > max) bad()
  return String(value)
}
function pairs(items) {
  return list(items, 48).map((p) => ({ label: string(p?.label, 160), value: string(p?.value) }))
}
function printPairs(items, kind) {
  if (!items.length) return ''
  return `<dl class="${kind}">${items
    .map((p) => `<div><dt>${h(p.label)}</dt><dd>${h(p.value)}</dd></div>`)
    .join('')}</dl>`
}
function notes(items) {
  const values = list(items, 100).map((v) => string(v))
  return values.length ? `<ul class="notes">${values.map((v) => '<li>' + h(v) + '</li>').join('')}</ul>` : ''
}
function table(value) {
  if (!value || typeof value !== 'object') bad()
  const headers = list(value.headers, 24).map((v) => string(v, 200))
  if (!headers.length) bad()
  const rows = list(value.rows, 4096).map((row) => {
    if (!Array.isArray(row) || row.length !== headers.length) bad()
    return row.map((c) => string(c))
  })
  const from =
    Number.isInteger(value.heatmapFrom) && value.heatmapFrom >= 0 ? value.heatmapFrom : headers.length
  const nums = rows
    .flatMap((r) => r.slice(from))
    .map((v) => (v.trim() ? Number(v) : NaN))
    .filter(Number.isFinite)
  const low = nums.reduce((a, b) => Math.min(a, b), Infinity),
    high = nums.reduce((a, b) => Math.max(a, b), -Infinity)
  const title = string(value.title, 300)
  return `<div class="table-block">${title ? '<h3>' + h(title) + '</h3>' : ''}<table class="${
    headers.length > 6 ? 'wide' : ''
  }"><thead><tr>${headers.map((v) => '<th scope="col">' + h(v) + '</th>').join('')}</tr></thead><tbody>${rows
    .map(
      (r) =>
        '<tr>' +
        r
          .map((v, i) => {
            const n = v.trim() ? Number(v) : NaN
            const shade =
              i >= from && Number.isFinite(n)
                ? ' style="background-color:hsl(207 50% ' +
                  (97 - 30 * (high === low ? 0.5 : (n - low) / (high - low))).toFixed(1) +
                  '%)"'
                : ''
            return '<td' + shade + '>' + h(v) + '</td>'
          })
          .join('') +
        '</tr>'
    )
    .join('')}</tbody></table></div>`
}
function chart(value) {
  if (!value || typeof value !== 'object') bad()
  const labels = list(value.labels, 2048).map((v) => string(v, 150))
  const series = list(value.series, 16).map((s) => {
    if (!s || typeof s !== 'object') bad()
    const values = list(s.values, 2048)
    if (
      values.length !== labels.length ||
      values.some((n) => n !== null && (typeof n !== 'number' || !Number.isFinite(n) || Math.abs(n) > 1e18))
    )
      bad()
    return { name: string(s.name, 200), values }
  })
  return renderChart({
    title: string(value.title, 300),
    unit: string(value.unit, 80),
    type: value.type,
    labels,
    series,
  })
}
function mapBlock(map) {
  if (!map) return ''
  const image = string(map.image, 1500000)
  if (!/^data:image\/png;base64,iVBORw0KGgo[A-Za-z0-9+/]*={0,2}$/.test(image)) bad()
  const legends = list(map.legend, 32)
    .map((v) => {
      if (!v || typeof v !== 'object') bad()
      const color = /^#[0-9a-f]{3,8}$/i.test(v.color) ? v.color : '#737c89'
      return '<span><i style="background:' + color + '"></i>' + h(string(v.label, 200)) + '</span>'
    })
    .join('')
  return `<figure><figcaption>${h(string(map.title))}</figcaption><img class="map" alt="${h(
    string(map.title)
  )}" src="${image}"><div class="legend">${legends}</div></figure>`
}

export function reportService(service) {
  if (!Object.hasOwn(services, service)) throw new HttpError(404, 'REPORT_NOT_FOUND')
  return service
}
export function renderReport(service, data, { name, issuedAt = new Date() }) {
  const label = services[reportService(service)]
  if (!data || typeof data !== 'object') bad()
  const title = string(data.title, 200),
    subtitle = string(data.subtitle, 350),
    sections = list(data.sections, 32)
  if (!title.trim() || !sections.length || sections.some((s) => !s || typeof s !== 'object')) bad()
  const conditions = pairs(data.conditions)
  const date = new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(issuedAt)
  const head = '<header>' + h(serviceRegion.shortName) + ' 스마트시티 데이터포털<span>' + h(label) + '</span></header>'
  const toc = sections
    .map((s, i) => '<li><b>' + String(i + 1).padStart(2, '0') + '</b>' + h(string(s.title, 300)) + '</li>')
    .join('')
  const body = sections
    .map(
      (s, i) =>
        `<section class="sheet">${head}<h2><span>${String(i + 1).padStart(2, '0')}</span>${h(
          string(s.title, 300)
        )}</h2>${s.description ? '<p>' + h(string(s.description)) + '</p>' : ''}${printPairs(
          pairs(s.metrics),
          'metrics'
        )}${mapBlock(s.map)}${list(s.charts, 18).map(chart).join('')}${list(s.tables, 24)
          .map(table)
          .join('')}${notes(s.notes)}${i === sections.length - 1 ? notes(data.notes) : ''}</section>`
    )
    .join('')
  return `<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${h(
    title
  )}</title><style>${styles}</style></head><body class="${service}"><main><section class="sheet cover">${head}<div class="cover-title"><div>${h(serviceRegion.name)}</div><h1>${h(
    title
  )}</h1>${subtitle ? '<p>' + h(subtitle) + '</p>' : ''}</div>${printPairs(
    conditions,
    'conditions'
  )}<footer>출력자 ${h(name)}<br>출력일시 ${h(
    date
  )}</footer></section><section class="sheet">${head}<h2>목차</h2><ol class="toc">${toc}</ol></section>${body}</main></body></html>`
}

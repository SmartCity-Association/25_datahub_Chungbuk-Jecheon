import { serviceRegion } from './region.mjs'
import { access } from 'node:fs/promises'
import { constants } from 'node:fs'
import PDFDocument from 'pdfkit'

const DEFAULT_FONT_PATH = '/usr/share/fonts/truetype/nanum/NanumGothic.ttf'
const asText = value => value == null ? '' : String(value)

/** Render only the captured screen data; user questions are sent separately. */
export async function createScreenPdf(snapshot) {
  if (!snapshot || typeof snapshot !== 'object' || !Array.isArray(snapshot.sections)) {
    throw new TypeError('Screen document requires a snapshot with sections')
  }
  const fontPath = process.env.ASSISTANT_SCREEN_FONT_PATH || DEFAULT_FONT_PATH
  await access(fontPath, constants.R_OK)
  const document = new PDFDocument({
    size: 'A4', margins: { top: 48, right: 48, bottom: 48, left: 48 },
    font: fontPath, fontSize: 11,
    info: { Title: asText(snapshot.title) || '현재 화면 자료', Subject: '화면에 표시된 지표와 조건', Creator: serviceRegion.shortName + ' 스마트 포털' },
  })
  const completed = new Promise((resolve, reject) => {
    const chunks = []
    document.on('data', chunk => chunks.push(chunk))
    document.once('end', () => resolve(Buffer.concat(chunks)))
    document.once('error', reject)
  })
  // No height/ellipsis options: PDFKit wraps the full text and adds pages.
  const paragraph = (text, size = 11, color = '#24364b') => {
    document.fontSize(size).fillColor(color).text(asText(text), { lineGap: 3, paragraphGap: 6 })
  }
  try {
    paragraph(asText(snapshot.title) || '현재 화면 자료', 20, '#123854')
    if (snapshot.contextLabel) paragraph(`화면 조건: ${asText(snapshot.contextLabel)}`)
    paragraph(snapshot.dataMode === 'datamart' ? '자료: 고객사 제공 데이터마트 분석 결과' : '자료 성격: 현재 화면에 표시된 시연 데이터입니다. 실제 통계와 구분해 해석해야 합니다.', 10, '#526174')
    if (snapshot.dataNote) paragraph(`자료 안내: ${asText(snapshot.dataNote)}`, 10, '#526174')

    snapshot.sections.forEach((section, index) => {
      if (document.y > document.page.height - document.page.margins.bottom - 70) document.addPage()
      document.moveDown(0.5)
      paragraph(`${index + 1}. ${asText(section.label) || '화면 지표'}`, 14, '#123854')
      if (section.scope) paragraph(`지역 및 범위: ${asText(section.scope)}`)
      if (section.period) paragraph(`기준 기간: ${asText(section.period)}`)
      if (section.note) paragraph(`비고: ${asText(section.note)}`)
      for (const item of section.items || []) {
        const unit = item.unit == null || item.unit === '' ? '' : ` ${asText(item.unit)}`
        paragraph(`${asText(item.label)}: ${asText(item.value)}${unit}`)
      }
    })
    document.end()
  } catch (error) {
    document.destroy(error)
  }
  return completed
}

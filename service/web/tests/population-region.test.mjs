import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const { region } = await import('../src/utils/region.mjs')
const { normalizePopulation, welfareDongCode, fetchPopulation } = await import('../src/utils/populationDatamart.mjs')
const { addGridPage, featureExtent, hasWelfareGrid, scopeViewport } = await import('../src/utils/populationWelfareMap.mjs')
const { populationReport } = await import('../src/views/visual/public/population/populationReport.mjs')

const geometry = JSON.parse(await readFile(new URL(`../public/geojson/${region.key}_dong.geojson`, import.meta.url)))
const feature = geometry.features[0]
const code = welfareDongCode(feature)
const foreign = '1111051000'

test('소멸 읍면동 선택과 복지 격자가 같은 지역 경계를 사용한다', () => {
  const district = feature.properties.sggnm
  const dong = feature.properties.adm_nm.split(' ').at(-1)
  const row = { sigun_nm: district, emd_nm: dong, extsh_risk_scr: 43.125 }
  const data = normalizePopulation({ dongs: [row] }, geometry.features)
  assert.equal(data.dongs[0].code, feature.properties.adm_cd)
  assert.equal(data.dongs[0].score, 43.125)
  assert.equal(code, feature.properties.adm_cd2)
  assert.equal(welfareDongCode({ properties: { adm_cd2: foreign } }), '')
  const viewport = scopeViewport(featureExtent(geometry.features), 900, 650)
  assert.ok(viewport.lng > 127 && viewport.lng < 129 && viewport.lat > 36 && viewport.lat < 38)
  const rows = [[viewport.lng, viewport.lat, code, 0.4, 6], [viewport.lng, viewport.lat, foreign, 2, 5]]
  const comparison = new Map(), current = new Map()
  assert.equal(addGridPage(comparison, rows, 2024), 1)
  assert.equal(addGridPage(current, rows, 2025), 1)
  assert.equal([...comparison.values()][0].cells[0].band, 0)
  assert.equal([...current.values()][0].cells[0].band, 4)
  assert.equal(hasWelfareGrid(2026), false)
  assert.equal(addGridPage(new Map(), rows, 2026), 0)
})

test('보고서가 선택 지역·조회연도·조회값을 그대로 사용한다', () => {
  const report = populationReport({
    year: 2025, sigun: '', dong: '', tab: 'factors', mode: 'risk',
    panel: { scopeLabel: region.name, listTitle: '지역별 비교', kpi: [], rows: [], dist: [] },
    codes: [code], demographics: [
      { crtr_ym: '202412', mois_dong_cd: code, total_population: 3 },
      { crtr_ym: '202512', mois_dong_cd: code, total_population: 500, women_20_39: 45, eldrly_ppltn_cnt: 100 },
      { crtr_ym: '202512', mois_dong_cd: foreign, total_population: 5000 },
    ], siguns: [], welfareRows: [],
  })
  assert.ok(report.title.startsWith(region.name))
  assert.equal(report.conditions[0].value, region.name + ' 전체')
  assert.equal(report.sections[0].tables[0].rows.find(([name]) => name === '고령인구 비율')[1], '20.00%')
})

test('첫 연도 조회와 자료 미적재 응답을 구분한다', async () => {
  let lastUrl
  globalThis.fetch = async (url) => {
    lastUrl = url
    return { ok: false, status: 404 }
  }
  await assert.rejects(fetchPopulation('', { year: null }), new RegExp(region.name))
  assert.equal(lastUrl, '/api/datamart/population.json')
  await assert.rejects(fetchPopulation('/welfare-detail', { dong: code, year: 2025 }), { status: 404 })
  assert.equal(lastUrl, '/api/datamart/population/welfare-detail.json?dong=' + code + '&year=2025')
})

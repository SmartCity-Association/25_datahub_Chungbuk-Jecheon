import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const { region, isRegionalDong, districtName } = await import('../src/utils/region.mjs')
const { commerceBoundaryCode, normalizeCommerceBundle } = await import('../src/utils/commerceDatamart.mjs')
const { JECHON_TARGETS } = await import('../src/views/visual/public/commerce/components/tourismTargets.mjs')
const { tourismTargetData, tourismComparison } = await import('../src/utils/commerceTourism.mjs')
const boundaries = async level => JSON.parse(await readFile(new URL('../public/geojson/' + region.key + '_' + level + '.geojson', import.meta.url))).features
const districts = await boundaries('sigun')
const dongs = await boundaries('dong')
const period = '202501'

test('정주 범위와 지도 경계가 동일한 지역을 사용한다', () => {
  assert.deepEqual(new Set(districts.map(f => f.properties.sggnm)), new Set(region.districts))
  assert.deepEqual(new Set(dongs.map(f => districtName(f.properties.sggnm))), new Set(region.districts))
  for (const f of dongs) {
    assert.equal(f.properties.sidonm, region.name)
    assert.ok(isRegionalDong(commerceBoundaryCode(f)))
  }
})

test('상권 집계가 같은 지역의 동 코드를 허용하고 타 지역을 거부한다', () => {
  const props = dongs.find(f => f.properties.sggnm.startsWith('청주시')).properties
  const row = { crtr_ym: period, mois_dong_cd: props.adm_cd2, sigun_cd: '43110' }
  const payload = { meta: { source: 'postgresql', period }, regions: [row], industries: [] }
  assert.equal(normalizeCommerceBundle(payload).regions.length, 1)
  const foreign = '1111051000'
  assert.throws(() => normalizeCommerceBundle({ ...payload, regions: [{ ...row, mois_dong_cd: foreign }] }))
})

test('관광지 선택이 지역별 목록 및 해당 행정동의 관측값을 사용한다', () => {
  assert.equal(JECHON_TARGETS.length, 10)
  assert.ok(JECHON_TARGETS.every(target => target.region.startsWith('제천시')))
  const target = JECHON_TARGETS[0]
  const summary = [{ poi_nm: target.name, poi_clsf_nm: '관광지', vstr_crcd_use_amt_wknd_rt: 20, dlylvng_ppltn_wknd_rt: 40 }]
  assert.equal(tourismTargetData({ summary }, target).metrics.weekendVisitorSalesShare, 20)
  assert.equal(tourismComparison({ summary }, [target])[0].x, 20)
})

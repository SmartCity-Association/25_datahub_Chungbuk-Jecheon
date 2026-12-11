import test from 'node:test'
import assert from 'node:assert/strict'
import { once } from 'node:events'
import { renderReport } from './dashboard-report.mjs'
import http from 'node:http'
import { createAssistantServer } from './index.mjs'
const report = {
  title: '정주환경 추천 분석 보고서',
  conditions: [{ label: '지역', value: '청주시' }],
  sections: [
    {
      title: '순위와 부문지수',
      metrics: [{ label: '오창읍', value: '71.25' }],
      tables: [{ headers: ['지역', '부문지수'], rows: [['오창읍', '71.25']], heatmapFrom: 1 }],
      charts: [
        {
          title: '부문지수',
          type: 'radar',
          labels: ['인구', '주거', '환경'],
          series: [{ name: '오창읍', values: [50, null, 60] }],
        },
      ],
    },
  ],
}

test('print layout keeps scores, missing series and untrusted labels as text', () => {
  const html = renderReport('settlement', { ...report, subtitle: '<이름&지역>' }, { name: '관리자' })
  assert.match(html, /71\.25/)
  assert.match(html, /&lt;이름&amp;지역&gt;/)
  assert.doesNotMatch(html, /NaN|undefined/)
  assert.match(html, /size:\s*A4 portrait/)
  assert.match(html, /viewBox="0 0 620 254"/)
  assert.throws(
    () =>
      renderReport(
        'population',
        { title: 't', sections: [{ map: { image: 'https://other.test' } }] },
        { name: 'x' }
      ),
    /보고서/
  )
})

test('regional reports use the portal session, selected values and no LLM connection', async (t) => {
  const cookie = 'PORTAL_SESSION=synthetic-session-123'
  const permissions = new Set(['settlement', 'commerce'])
  const identity = http.createServer((req, res) => {
    assert.equal(req.headers.cookie, cookie)
    const service = req.url.split('/').at(-1)
    if (!permissions.has(service) || (req.method === 'POST' && req.headers['x-csrf-token'] !== 'test-token'))
      return res.writeHead(403).end()
    res.setHeader('Content-Type', 'application/json')
    res.end(JSON.stringify({ name: '출력 담당' }))
  }).listen(0, '127.0.0.1')
  await once(identity, 'listening')
  t.after(() => new Promise(done => identity.close(done)))
  const portal = createAssistantServer({ identityUrl: 'http://127.0.0.1:' + identity.address().port }).listen(0, '127.0.0.1')
  await once(portal, 'listening')
  t.after(() => new Promise(done => portal.close(done)))
  const origin = 'http://127.0.0.1:' + portal.address().port
  const snapshot = { ...report, conditions: [{ label: '지역', value: '청주시' }], sections: [
    { title: '읍면동별 종합지수', metrics: [{ label: '오창읍', value: '71.25' }] },
  ] }
  async function request(service, method, headers) {
    return fetch(origin + '/api/assistant/reports/' + service, {
      method, headers: { origin, 'content-type': 'application/json', ...headers },
      ...(method === 'POST' ? { body: JSON.stringify(snapshot) } : {}),
    })
  }
  for (const service of ['settlement','commerce','population']) {
    permissions.delete('population')
    const headers = { cookie: cookie + '; unrelated=private', 'x-csrf-token':'test-token' }
    assert.equal((await request(service,'GET', {})).status, 401)
    assert.equal((await request(service,'POST', { cookie })).status, 403)
    if (service === 'population') {
      assert.equal((await request(service,'GET', headers)).status, 403)
      permissions.add('population')
    }
    const response = await request(service,'POST', headers)
    assert.equal(response.status, 200)
    assert.equal(response.headers.get('cache-control'), 'no-store')
    const html = await response.text()
    for (const value of ['충청북도', '청주시', '오창읍', '71.25', '출력 담당']) assert.ok(html.includes(value), value)
    assert.equal((await request(service,'GET', headers)).status, 204)
  }
})

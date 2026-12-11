import test from 'node:test'
import assert from 'node:assert/strict'
import { Readable, Writable } from 'node:stream'
import { pipeline } from 'node:stream/promises'
import { createSourceObserver } from './source-observer.mjs'

const firstId = 'A1B2C3D4-5678-5ABC-9123-123456789ABC'
const secondId = '12345678-1234-7890-0123-123456789abc'
const source = (document_id = firstId, document_title = '충북 통계 원문') => ({ document_id, document_title })
const named = sources => `event: sources\ndata: ${JSON.stringify(sources)}\n\n`
const envelope = sources => `event: message\ndata: ${JSON.stringify({ type: 'sources', data: sources })}\n\n`

async function observe(chunks, onSources) {
  const found = [], output = []
  const observer = createSourceObserver(onSources || (items => found.push(items)))
  await pipeline(Readable.from(chunks), observer, new Writable({ write(chunk, encoding, callback) { output.push(Buffer.from(chunk)); callback() } }))
  return { found, output: Buffer.concat(output) }
}

test('named and message-envelope sources register normalized IDs while preserving every response byte', async () => {
  const input = Buffer.from(': heartbeat\n\nevent: token\ndata: 안녕하세요\n\n' + named([source()]) + envelope([source(secondId, '다른 문서')]) + 'data: [DONE]\n\n')
  const result = await observe([input])
  assert.deepEqual(result.output, input)
  assert.deepEqual(result.found, [[{ documentId: firstId.toLowerCase(), title: '충북 통계 원문' }], [{ documentId: secondId, title: '다른 문서' }]])
})

test('BOM, CRLF, CR, multiline data and UTF-8 survive a split at every byte', async () => {
  const input = Buffer.from('\uFEFF: 시작\r\nevent:sources\r\ndata: [\r\ndata: ' + JSON.stringify(source(firstId, '한글 📄 제목')) + '\r\ndata: ]\r\n\r\nevent:message\rdata: ' + JSON.stringify({ type: 'sources', data: [source(secondId)] }) + '\r\r')
  const result = await observe(Array.from(input, byte => Buffer.from([byte])))
  assert.deepEqual(result.output, input)
  assert.deepEqual(result.found, [[{ documentId: firstId.toLowerCase(), title: '한글 📄 제목' }], [{ documentId: secondId, title: '충북 통계 원문' }]])
})

test('arbitrary chunk boundaries preserve both source protocols and default message events', async () => {
  const input = Buffer.from(named([source()]) + 'data: ' + JSON.stringify({ type: 'sources', data: [source(secondId)] }) + '\n\n')
  for (let split = 0; split <= input.length; split++) {
    const result = await observe([input.subarray(0, split), input.subarray(split)])
    assert.deepEqual(result.output, input)
    assert.deepEqual(result.found.flat().map(item => item.documentId), [firstId.toLowerCase(), secondId])
  }
})

test('only document UUIDs from sources frames are accepted; URLs and undocumented title fields are ignored', async () => {
  const invalid = ['../file', `https://example.test/${firstId}`, firstId + '\n', ' ' + firstId, firstId.replace('-', ''), 1, null]
  const entries = invalid.map(id => source(id)).concat([
    { ...source(secondId, ''), source_url: 'https://untrusted.invalid/file', filename: 'not-a-title.pdf' },
    { ...source(firstId), document_title: { value: 'nested' } },
  ])
  const input = Buffer.from('event: token\ndata: ' + JSON.stringify({ type: 'sources', data: [source()] }) + '\n\n' + envelope(entries) + 'event: sources\ndata: {"metadata":{"sources":[' + JSON.stringify(source()) + ']}}\n\n')
  const result = await observe([input])
  assert.deepEqual(result.output, input)
  assert.deepEqual(result.found, [[{ documentId: secondId, title: '' }, { documentId: firstId.toLowerCase(), title: '' }]])
})

test('registration examines only the first twenty sources and caps each title', async () => {
  const entries = Array.from({ length: 25 }, (_, index) => source(`12345678-1234-1234-1234-${index.toString(16).padStart(12, '0')}`, '문'.repeat(500)))
  const input = Buffer.from(named(entries))
  const result = await observe([input])
  assert.deepEqual(result.output, input)
  assert.equal(result.found[0].length, 20)
  assert.deepEqual(result.found[0].map(item => item.documentId), entries.slice(0, 20).map(item => item.document_id))
  assert.ok(result.found[0].every(item => item.title.length === 256))
})

test('oversized frames cannot register IDs or bleed into the following complete frame', async () => {
  for (const ending of ['\n', '\r\n']) {
    const oversized = 'event: sources' + ending + 'data: ' + JSON.stringify([{ ...source(), padding: 'x'.repeat(256 * 1024) }]) + ending + ending
    const input = Buffer.from(oversized + named([source(secondId)]))
    const chunks = Array.from({ length: Math.ceil(input.length / 997) }, (_, index) => input.subarray(index * 997, (index + 1) * 997))
    const result = await observe(chunks)
    assert.deepEqual(result.output, input)
    assert.deepEqual(result.found.flat().map(item => item.documentId), [secondId])
  }
  const manyLines = Buffer.from('event: sources\r\ndata: ' + JSON.stringify([source()]) + '\r\n' + ':\r\n'.repeat(90000) + '\r\n' + named([source(secondId)]))
  const result = await observe([manyLines])
  assert.deepEqual(result.output, manyLines)
  assert.deepEqual(result.found.flat().map(item => item.documentId), [secondId], 'the byte limit includes CRLF bytes, not only normalized text')
})

test('malformed JSON, invalid UTF-8 and incomplete final frames are passed through without registration', async () => {
  const invalidUtf8 = Buffer.concat([Buffer.from('event: sources\ndata: [{"document_id":"' + firstId + '","document_title":"'), Buffer.from([0xc3, 0x28]), Buffer.from('"}]\n\n')])
  const input = Buffer.concat([Buffer.from('event: sources\ndata: not-json\n\n'), invalidUtf8, Buffer.from(named([source(secondId)])), Buffer.from(named([source()]).slice(0, -1))])
  const result = await observe([input])
  assert.deepEqual(result.output, input)
  assert.deepEqual(result.found.flat().map(item => item.documentId), [secondId])
})

test('registration callback failures do not interrupt delivery or observation of later frames', async () => {
  const input = Buffer.from(named([source()]) + named([source(secondId)]))
  for (const fail of [() => { throw new Error('observer-only') }, () => Promise.reject(new Error('observer-only'))]) {
    let calls = 0
    const result = await observe([input], () => { calls++; return fail() })
    assert.deepEqual(result.output, input)
    assert.equal(calls, 2)
  }
})

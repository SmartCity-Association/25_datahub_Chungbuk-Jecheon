import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import { createServer } from 'node:http'
import test from 'node:test'
import { createIdentityResolver } from './identity.mjs'

test('anonymous traffic does not contact the identity service', async () => {
  const resolve = createIdentityResolver({})
  assert.equal((await resolve({headers: {}}, new AbortController().signal)).accessToken, null)
})

test('identity lookup forwards only the session cookie and authenticates its private request', async t => {
  const secret = randomBytes(32).toString('hex')
  const session = randomBytes(20).toString('hex')
  const token = randomBytes(24).toString('base64url')
  const permissions = ['admin.access', 'dashboard.population.read']
  const server = createServer((req, res) => {
    assert.equal(req.method, 'POST')
    assert.equal(req.url, '/internal/assistant-session')
    assert.equal(req.headers.cookie, 'PORTAL_SESSION=' + session)
    assert.equal(req.headers['x-cb-internal-key'], secret)
    res.writeHead(200, {'Content-Type': 'application/json'})
    res.end(JSON.stringify({sessionId: session, userId: 'test-subject', permissions, accessToken: token, expiresAt: Date.now() + 30000}))
  })
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
  t.after(() => { server.closeAllConnections(); server.close() })
  const resolve = createIdentityResolver({identityUrl: 'http://127.0.0.1:' + server.address().port, identityKey: secret})
  const identity = await resolve({headers: {cookie: 'other=unused; PORTAL_SESSION=' + session}}, new AbortController().signal)
  assert.deepEqual(identity.permissions, permissions)
  assert.equal(identity.accessToken, token)
  assert.notEqual(identity.key, session)
})

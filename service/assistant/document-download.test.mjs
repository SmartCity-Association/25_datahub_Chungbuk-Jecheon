import test from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { once } from 'node:events'
import { setTimeout as delay } from 'node:timers/promises'
import { createAssistantServer } from './index.mjs'

const ID='5172fd86-9cbe-5c78-b606-7f2544ba2746'
const OTHER='8e31f2d2-4f04-5151-879b-1eb4b8e3454d'
const pdf=Buffer.from('%PDF-1.4\noriginal binary\x00\x01\xff','latin1')
const sourceFrame=(id=ID,title='정주환경 지표 용어')=>'event: message\ndata: '+JSON.stringify({type:'sources',data:[{document_id:id,document_title:title,source_url:'s3/private/storage-key'}]})+'\n\n'
async function listen(t,server) {
  server.listen(0,'127.0.0.1');await once(server,'listening')
  t.after(()=>new Promise(resolve=>{server.close(resolve);server.closeAllConnections()}))
  return `http://127.0.0.1:${server.address().port}`
}
async function setup(t,options={}) {
  const state={key:'public',accessToken:null,permissions:[],expiresAt:Infinity,stream:sourceFrame(),bytes:pdf,headers:{},status:200,ttl:600,split:false,hang:false,oversize:false}
  const calls=[]
  let tokens=0
  const upstream=await listen(t,http.createServer(async(req,res)=>{
    const chunks=[];for await(const chunk of req)chunks.push(chunk)
    const body=chunks.length?JSON.parse(Buffer.concat(chunks)):undefined
    calls.push({path:req.url,headers:req.headers,body})
    if(req.url==='/auth/anonymous'){res.setHeader('Content-Type','application/json');return res.end(JSON.stringify({access_token:'private.chat.'+(++tokens),expires_in:state.ttl}))}
    if(req.url==='/conversations'){res.setHeader('Content-Type','application/json');return res.end(JSON.stringify({id:'conversation-'+tokens}))}
    if(req.url.startsWith('/messages/')){res.setHeader('Content-Type','text/event-stream');return res.end(state.stream)}
    if(req.url.startsWith('/documents/')) {
      res.writeHead(state.status,{'Content-Type':'application/octet-stream','Set-Cookie':'upstream-secret=never-forward',...state.headers})
      if(state.hang){res.flushHeaders();return}
      if(state.oversize){const chunk=Buffer.alloc(1024*1024,65);res.write(chunk);for(let i=0;i<30;i++)res.write(chunk);return res.end()}
      if(state.split){res.write(state.bytes.subarray(0,2));await delay(5);res.write(state.bytes.subarray(2,4));await delay(5);return res.end(state.bytes.subarray(4))}
      return res.end(state.bytes)
    }
    res.statusCode=404;res.end()
  }))
  const base=await listen(t,createAssistantServer({upstreamUrl:upstream,resolveIdentity:async()=>({key:state.key,accessToken:state.accessToken,permissions:state.permissions,expiresAt:state.expiresAt}),...options}))
  const request=(path,body,cookie='',method='POST',headers={})=>fetch(base+'/api/assistant'+path,{method,headers:{Origin:base,...(cookie?{Cookie:cookie}:{}),'Content-Type':'application/json',...headers},...(body===undefined?{}:{body:JSON.stringify(body)})})
  const start=async()=>{const response=await request('/conversations',{});assert.equal(response.status,201);const cookie=response.headers.get('set-cookie').split(';')[0];return{cookie,id:(await response.json()).id}}
  const answer=async(chat)=>{const response=await request('/messages',{conversationId:chat.id,question:'점수를 알려주세요'},chat.cookie);assert.equal(response.status,200);return response.text()}
  const download=(chat,id=ID,headers={})=>request('/documents/'+id+'/download',undefined,chat.cookie,'GET',headers)
  return{state,calls,request,start,answer,download}
}

test('only observed source IDs download with server token and binary PDF bytes remain unchanged',async t=>{
  const h=await setup(t),chat=await h.start()
  assert.equal((await h.download(chat)).status,403)
  assert.equal(await h.answer(chat),h.state.stream,'SSE bytes stay unchanged')
  h.state.split=true
  const response=await h.download(chat,ID.toUpperCase(),{Authorization:'Bearer forged','X-SSO-Access-Token':'forged'})
  assert.equal(response.status,200);assert.deepEqual(Buffer.from(await response.arrayBuffer()),pdf)
  assert.equal(response.headers.get('content-type'),'application/pdf')
  assert.match(response.headers.get('content-disposition'),/^inline;.*filename\*=UTF-8''/)
  assert.ok(decodeURIComponent(response.headers.get('content-disposition')).includes('정주환경 지표 용어.pdf'))
  assert.equal(response.headers.get('cache-control'),'no-store');assert.equal(response.headers.get('x-content-type-options'),'nosniff')
  assert.equal(response.headers.get('set-cookie'),null);assert.equal(response.headers.get('content-length'),null)
  const upstream=h.calls.at(-1)
  assert.equal(upstream.path,'/documents/'+ID+'/download')
  assert.equal(upstream.headers.authorization,'Bearer private.chat.1')
  assert.equal(upstream.headers['x-sso-access-token'],undefined)
  assert.equal(upstream.headers.cookie,undefined)
})

test('guessed IDs, another browser, metadata-only references and cross-site navigations cannot download',async t=>{
  const h=await setup(t),chat=await h.start()
  await h.answer(chat)
  const another=await h.start(),before=h.calls.filter(call=>call.path.startsWith('/documents/')).length
  assert.equal((await h.download(another)).status,403)
  assert.equal((await h.download(chat,OTHER)).status,403)
  assert.equal((await h.download(chat,'not-a-uuid')).status,400)
  assert.equal((await h.download(chat,ID,{'Sec-Fetch-Site':'cross-site'})).status,403)
  assert.equal((await h.request('/documents/'+ID+'/download',undefined,'','GET')).status,401)
  h.state.stream='event: metadata\ndata: '+JSON.stringify({sources:[{document_id:OTHER}]})+'\n\n'
  await h.answer(chat)
  assert.equal((await h.download(chat,OTHER)).status,403)
  assert.equal(h.calls.filter(call=>call.path.startsWith('/documents/')).length,before)
})

test('stream reconnects register source IDs and use the refreshed administrator token',async t=>{
  const h=await setup(t)
  Object.assign(h.state,{key:'admin-1',accessToken:'private.sso.first',permissions:['admin.access']})
  const chat=await h.start()
  const resumed=await h.request('/messages/'+chat.id+'/stream/stream-1',undefined,chat.cookie,'GET')
  assert.equal(await resumed.text(),h.state.stream)
  h.state.accessToken='private.sso.refreshed'
  const response=await h.download(chat);assert.equal(response.status,200);await response.arrayBuffer()
  assert.equal(h.calls.at(-1).headers['x-sso-access-token'],'private.sso.refreshed')
  assert.equal(response.headers.get('x-sso-access-token'),null)
})

test('logout, identity changes and expiry remove document access without upstream calls',async t=>{
  const h=await setup(t)
  for(const action of ['logout','identity','expiry']) {
    h.state.ttl=action==='expiry'?1:600
    const chat=await h.start();await h.answer(chat)
    if(action==='logout')assert.equal((await h.request('/session',undefined,chat.cookie,'DELETE')).status,200)
    if(action==='identity')h.state.key='admin-login-new'
    if(action==='expiry')await delay(1100)
    const before=h.calls.length
    assert.equal((await h.download(chat)).status,401)
    assert.equal(h.calls.length,before)
  }
})

test('non-PDF bytes are attachments even when upstream claims PDF, and unsafe titles use UUID names',async t=>{
  const h=await setup(t),chat=await h.start()
  h.state.stream=sourceFrame(ID,'../bad\r\nheader.html');await h.answer(chat)
  let response=await h.download(chat);assert.equal(response.status,200);await response.arrayBuffer()
  assert.match(response.headers.get('content-disposition'),new RegExp(`filename="${ID}\\.pdf"`))
  assert.ok(!response.headers.get('content-disposition').includes('bad'))
  h.state.bytes=Buffer.from('<script>not a PDF</script>');h.state.headers={'Content-Type':'application/pdf'}
  response=await h.download(chat)
  assert.equal(response.headers.get('content-type'),'application/octet-stream')
  assert.match(response.headers.get('content-disposition'),/^attachment;/)
  assert.deepEqual(Buffer.from(await response.arrayBuffer()),h.state.bytes)
})

test('oversized declared files fail before delivery and unbounded chunked files are cut off at 30MB',async t=>{
  const h=await setup(t),chat=await h.start();await h.answer(chat)
  h.state.headers={'Content-Length':String(30*1024*1024+1)}
  const rejected=await h.download(chat)
  assert.equal(rejected.status,413);assert.equal((await rejected.json()).error.code,'document_too_large')
  h.state.headers={};h.state.oversize=true
  const truncated=await h.download(chat)
  await assert.rejects(truncated.arrayBuffer())
})

test('download timeouts, upstream errors and redirects do not expose tokens or private responses',async t=>{
  const h=await setup(t,{downloadTimeoutMs:30}),chat=await h.start();await h.answer(chat)
  h.state.hang=true
  let response=await h.download(chat);assert.equal(response.status,504);assert.doesNotMatch(await response.text(),/private\.chat|private\.sso/)
  h.state.hang=false;h.state.status=404;h.state.bytes=Buffer.from('private upstream detail')
  response=await h.download(chat);assert.equal(response.status,404);assert.doesNotMatch(await response.text(),/private upstream/)
  h.state.status=302;h.state.headers={Location:'https://must-not-follow.invalid/private'}
  response=await h.download(chat);assert.equal(response.status,502);assert.doesNotMatch(await response.text(),/private\.chat|must-not-follow/)
})

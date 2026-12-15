const {execFileSync} = require('node:child_process')
const assert = require('node:assert/strict')
const {randomUUID} = require('node:crypto')
const docker = (...args) => execFileSync('docker', args, {encoding:'utf8'}).trim()
const network = 'source-test-' + randomUUID()
const containers = []
function start(alias, ...args) {
  const id = docker('run','--rm','-d','--network',network,'--network-alias',alias,...args)
  containers.unshift(id)
  return id
}

async function test() {
  docker('network','create',network)
  const db = start('app-db','-e','POSTGRES_USER=volgaask','-e','POSTGRES_PASSWORD=test','postgres:17')
  const sql = query => docker('exec',db,'psql','-U','volgaask','-At','-v','ON_ERROR_STOP=1','-c',query)
  start('document-recognizer','volgaask-document-recognizer','python','-c',`from http.server import BaseHTTPRequestHandler, HTTPServer
class Validator(BaseHTTPRequestHandler):
    def do_POST(self):
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.end_headers()
        self.wfile.write(b'{"values":{"name":"Sample"},"errors":{}}')
HTTPServer(("",8000),Validator).serve_forever()`)
  await waitFor(() => docker('exec',db,'pg_isready','-h','127.0.0.1','-U','volgaask'))
  sql('CREATE DATABASE catalog')
  docker('exec',db,'psql','-U','volgaask','-d','catalog','-v','ON_ERROR_STOP=1','-c',`
    CREATE TABLE form_versions(template_id text, revision int, title text);
    CREATE TABLE form_template_components(template_id text, revision int, component_key text, overrides jsonb, position int);
    CREATE TABLE form_components(key text, definition jsonb);`)
  const password = randomUUID()
  const backend = start('backend','-p','127.0.0.1::8080','-e','DB_PASSWORD=test','-e',
    'KB_CONNECTION=Host=app-db;Username=volgaask;Password=test;Database=catalog',
    '-e','ADMIN_PASSWORD='+password,'-e','RABBITMQ_USER=test','-e','RABBITMQ_PASSWORD=test','volgaask-backend')
  const api = 'http://' + docker('port',backend,'8080/tcp') + '/api/'
  await waitFor(() => {
    if (!docker('logs',backend).includes('Now listening on')) throw Error('Starting API')
  })
  const login = async login => {
    const response = await fetch(api+'auth/login',{signal:AbortSignal.timeout(timeoutMs),method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({login,password})})
    assert.equal(response.status,200)
    const cookie = response.headers.get('set-cookie').split(';')[0]
    return (path,options) => fetch(api+path,{signal:AbortSignal.timeout(timeoutMs),headers:{cookie},...options})
  }
  const owner = await login('admin')
  sql(`INSERT INTO "Accounts" ("Id","Login","Name","PasswordHash","Role") SELECT gen_random_uuid(),'other','Other',"PasswordHash",'Employee' FROM "Accounts" WHERE "Login"='admin'`)
  const other = await login('other')
  const id = randomUUID()
  const path = 'applications/'+id
  const original = 'Тестовое заявление'
  const save = text => {
    const body = new FormData()
    body.append('file',new Blob([text],{type:'text/plain'}),'Заявление.txt')
    body.append('fields',JSON.stringify({template_id:'test',revision:1,values:{name:'Sample'}}))
    body.append('transcript',original)
    return owner('recognition/'+id+'/source',{method:'PUT',body})
  }
  const saved = await save(original)
  assert.equal(saved.status,200,await saved.text())
  assert.equal((await save(original)).status,200)
  assert.equal((await save('other')).status,409)
  const details = await (await owner(path)).json()
  assert.equal(details.source.transcript,original)
  assert.equal(details.source.filename,'Заявление.txt')
  assert.equal(await (await owner(path+'/source')).text(),original)
  assert.equal((await other(path+'/source')).status,404)
  assert.equal((await other(path)).status,404)
  assert.equal((await owner(path,{method:'DELETE'})).status,204)
  assert.equal(sql('SELECT count(*) FROM "ApplicationSources"'),'0')
  console.log('PASS: save, retry, conflict, details, original, owner isolation, cascade')
}

async function waitFor(probe) {
  for(let attempt=0;attempt<30;attempt++) {
    try { await probe(); return } catch { await new Promise(resolve=>setTimeout(resolve,500)) }
  }
  throw Error('Test service did not start')
}

const timeoutMs = 10000
test().finally(()=>{
  for(const id of containers) {
    if (docker('ps','-q','--filter','id='+id)) docker('stop','-t','1',id)
  }
  docker('network','rm',network)
})

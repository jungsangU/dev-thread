"""Optional loopback web UI. Work mutations use the same project Work Store as the CLI."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import hmac
import json
import secrets

from .core import Error, add, transition
from .views import work_view

PAGE = """<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>DevThread</title>
<style>
body{margin:0 auto;max-width:62rem;padding:2rem;color:#eaf2ff;background:#111827;font:16px system-ui}
header,section{margin-bottom:1.25rem;padding:1rem;background:#1e293b;border-radius:.75rem}
h1,h2{margin:0 0 .7rem}button,input,textarea{font:inherit;padding:.5rem}
textarea,input{width:100%;box-sizing:border-box;margin:.3rem 0}button{cursor:pointer}
label{display:block}li{padding:.35rem;overflow-wrap:anywhere}#error{color:#fecaca;white-space:pre-wrap}
</style>
<header><h1 id="title">DevThread</h1><button id="refresh">새로고침</button><p id="error" role="status"></p></header>
<section><h2 id="work-heading">작업</h2><ul id="works"></ul><pre id="overview"></pre></section>
<section><h2>관측된 활동</h2><ul id="activity"></ul></section>
<section id="team" hidden>
<h2>팀 작업 등록·수정</h2>
<form id="form">
<label>수정할 작업 ID (등록은 비워두세요)<input name="id"></label>
<label>수정 기준 Revision<input name="revision" type="number" min="1"></label>
<label>제목<input name="title" required></label>
<label>목적<input name="purpose" required></label>
<label>요구사항 (한 줄에 하나)<textarea name="items" required></textarea></label>
<label>완료 기준 (한 줄에 하나)<textarea name="acceptance" required></textarea></label>
<button>저장</button>
</form></section>
<script>
const key=new URL(location.href).hash.slice(1);
history.replaceState(null,'',location.pathname);
const auth={'Authorization':'Bearer '+key};
const element=(id)=>document.getElementById(id);
async function request(path, options={}){
  const response=await fetch(path,{...options,headers:{...auth,...options.headers}});
  const data=await response.json();
  if(!response.ok) throw Error(data.error);
  return data;
}
function show(id,rows){
  element(id).replaceChildren(...rows.map(text=>{
    const item=document.createElement('li'); item.textContent=text; return item;
  }));
}
async function refresh(){
  try {
    const view=await request('/api/view');
    element('error').textContent='';
    element('title').textContent='DevThread '+(view.view==='team'?'Team':'Monitor');
    element('team').hidden=view.view!=='team';
    element('work-heading').textContent=view.shared?'Git 공유 작업':'이 프로젝트에 저장된 작업';
    show('works',view.recorded_work.map(w=>w.status+' · '+w.title+' · '+(w.owner||'미할당')+' · '+w.id+' · rev '+w.revision));
    element('overview').textContent=JSON.stringify({freshness:view.freshness, counts:view.counts, project:view.project, declared_scope_overlaps:view.declared_scope_overlaps},null,2);
    show('activity',view.sessions.length?view.sessions.map(s=>s.agent+' · '+s.activity+' · '+JSON.stringify(s.usage)):['관측 데이터 없음']);
  } catch(error){element('error').textContent=error.message}
}
element('refresh').onclick=refresh;
element('form').onsubmit=async event=>{
  event.preventDefault();
  const f=new FormData(event.target);
  const lines=name=>f.get(name).split('\u005cn').map(s=>s.trim()).filter(Boolean);
  const payload={id:f.get('id'),revision:Number(f.get('revision')),title:f.get('title'),
    requirements:{purpose:f.get('purpose'),items:lines('items'),acceptance:lines('acceptance')}};
  try{
    await request('/api/work',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    event.target.reset();await refresh();
  }catch(error){element('error').textContent=error.message}
};
refresh();
setInterval(()=>{if(!document.hidden && element('team').hidden) refresh()},5000);
</script></html>"""


def create_server(project, *, team=False, port=0):
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def log_message(self, *_):
            pass

        def output(self, status, payload, *, html=False):
            body = payload.encode() if html else json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'text/html; charset=utf-8' if html else 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy',
                             "default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def authorized(self):
            host = '127.0.0.1:' + str(self.server.server_port)
            if self.headers.get('Host') != host or self.headers.get('Origin', 'http://' + host) != 'http://' + host:
                self.output(403, {'error': 'Invalid origin'})
                return False
            return True

        def authenticated(self):
            provided = self.headers.get('Authorization', '').encode()
            if not hmac.compare_digest(provided, ('Bearer ' + token).encode()):
                self.output(401, {'error': 'Open the authenticated URL printed by DevThread'})
                return False
            return True

        def do_GET(self):
            if not self.authorized():
                return
            if self.path == '/':
                self.output(200, PAGE, html=True)
            elif self.path == '/api/view' and self.authenticated():
                try:
                    self.output(200, work_view(project, team=team))
                except Error as exc:
                    self.output(409, {'error': exc.message})
            elif self.path != '/api/view':
                self.output(404, {'error': 'Unknown endpoint'})

        def do_POST(self):
            if not self.authorized() or not self.authenticated():
                return
            if not team or self.path != '/api/work':
                self.output(405, {'error': 'Work changes require Team'})
                return
            try:
                if self.headers.get_content_type() != 'application/json':
                    raise ValueError()
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 65536:
                    raise ValueError()
                value = json.loads(self.rfile.read(size))
                if not isinstance(value, dict):
                    raise ValueError()
                work_id = value.get('id')
                if work_id:
                    revision = value.get('revision')
                    if type(revision) is not int or revision < 1:
                        raise ValueError()
                    work = transition(project, work_id, revision, 'edit',
                                      {'title': value.get('title'), 'requirements': value.get('requirements')})
                else:
                    work = add(project, value)
                self.output(200, {'id': work['id'], 'revision': work['revision']})
            except Error as exc:
                self.output(409, {'error': exc.message})
            except (ValueError, TypeError, TimeoutError):
                self.output(400, {'error': 'Invalid work data'})

    return HTTPServer(('127.0.0.1', port), Handler), token


def serve(project, *, team=False, port=0):
    work_view(project, team=team)
    server, token = create_server(project, team=team, port=port)
    with server:
        print(f'http://127.0.0.1:{server.server_port}/#{token}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return

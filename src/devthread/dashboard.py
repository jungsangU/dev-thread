"""Optional loopback web UI. Work mutations use the same project Work Store as the CLI."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import hmac
import json
import os
import secrets

from .core import Error, add, transition
from .views import work_view
from .activity import Presence

PAGE = """<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>DevThread</title>
<style>
body{margin:0 auto;max-width:62rem;padding:2rem;color:#eaf2ff;background:#111827;font:16px system-ui}
header,section{margin-bottom:1.25rem;padding:1rem;background:#1e293b;border-radius:.75rem}
h1,h2{margin:0 0 .7rem}button,input,textarea{font:inherit;padding:.5rem}
textarea,input{width:100%;box-sizing:border-box;margin:.3rem 0}button{cursor:pointer}
canvas{width:100%;background:#27364d;image-rendering:pixelated;border-radius:.4rem}label{display:block}li{padding:.35rem;overflow-wrap:anywhere}#error{color:#fecaca;white-space:pre-wrap}
</style>
<header><h1 id="title">DevThread</h1><button id="refresh">새로고침</button><p id="error" role="status"></p></header>
<section><h2 id="work-heading">작업</h2><ul id="works"></ul><pre id="overview"></pre></section>
<section><h2>관측된 활동</h2><canvas id="office" width="320" height="144" aria-label="관측된 Agent 작업 공간"></canvas><ul id="activity"></ul></section>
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
const office=element('office');
const brush=office.getContext('2d');
const occupants=new Map();
let currentSessions=[];
function observeRows(rows) {
  currentSessions=rows;
  const keys=new Set();
  rows.slice(0,12).forEach((row,index)=>{
    const id=JSON.stringify([row.member,row.agent,row.session]);
    const destination=20+(index%6)*48;
    keys.add(id);
    if(!occupants.has(id)) occupants.set(id,{x:8,offset:index});
    Object.assign(occupants.get(id),{destination,y:46+Math.floor(index/6)*63,row});
  });
  for(const key of occupants.keys()) if(!keys.has(key)) occupants.delete(key);
}
function paint(now){
  const box=(x,y,w,h,color)=>{brush.fillStyle=color;brush.fillRect(x|0,y|0,w,h)};
  box(0,0,320,144,'#24334c');
  box(0,19,320,3,'#475d7b');
  for(let x=0;x<320;x+=16) for(let y=24;y<144;y+=16)
    if((x/16+(y-24)/16)%2===0) box(x,y,16,16,'#2a3b52');
  for(let i=0;i<12;i++){
    const x=14+(i%6)*48,y=51+Math.floor(i/6)*63;
    box(x,y,28,9,'#b0795d');box(x,y+9,28,3,'#744b44');box(x+15,y-7,9,7,'#839ab1');
    box(x+16,y-6,7,4,'#384960');box(x+18,y,3,2,'#39475c');
  }
  for(const person of occupants.values()){
    const {row,y,destination}=person;
    const moving=Math.abs(person.x-destination)>.5;
    person.x+=(destination-person.x)*.09;
    const lastWrite=Date.parse(row.last_log_write);
    const recent=Number.isFinite(lastWrite)&&Date.now()-lastWrite<90000;
    const typing=recent&&['started','tool_started','tool_finished','patch_applied','responded'].includes(row.activity);
    const step=(moving||typing)&&Math.floor(now/165)%2===0?1:0;
    const x=person.x, coat=row.agent==='codex'?'#72c3b6':'#ebaa77';
    box(x+2,y-13,8,3,'#20243c');box(x+1,y-10,10,6,'#f3cba4');
    box(x+3,y-4,6,6,coat);box(x+1,y-3,2,4,coat);box(x+9,y-3,2,4+step,coat);
    box(x+3,y+2,2,3+step,'#1b2232');box(x+7,y+2,2,4-step,'#1b2232');
    if(recent&&['aborted','error'].includes(row.activity)){box(x+5,y-20,2,4,'#fa7876');box(x+5,y-15,2,1,'#fa7876')}
  }
  requestAnimationFrame(paint);
}
requestAnimationFrame(paint);
async function refresh(){
  try {
    const view=await request('/api/view');
    element('error').textContent='';
    element('title').textContent='DevThread '+(view.view==='team'?'Team':'Monitor');
    element('team').hidden=view.view!=='team';
    element('work-heading').textContent=view.shared?'Git 공유 작업':'이 프로젝트에 저장된 작업';
    element('works').replaceChildren(...view.recorded_work.map(work=>{
      const item=document.createElement('li'), details=document.createElement('details');
      const summary=document.createElement('summary'), info=document.createElement('pre');
      summary.textContent=[work.status,work.title,work.owner||'미할당'].join(' · ');
      info.textContent=JSON.stringify(work,null,2);
      details.append(summary,info);
      if(view.view==='team' && !['completed','cancelled'].includes(work.status)){
        const edit=document.createElement('button');
        edit.textContent='이 작업 수정';
        edit.onclick=()=>{
          const fields=element('form').elements;
          for(const name of ['id','revision','title']) fields.namedItem(name).value=work[name];
          fields.namedItem('purpose').value=work.requirements.purpose;
          for(const name of ['items','acceptance']) fields.namedItem(name).value=work.requirements[name].join('\u005cn');
          fields.namedItem('title').focus();
        };
        details.append(edit);
      }
      item.append(details);
      return item;
    }));
    element('overview').textContent=JSON.stringify({freshness:view.freshness, counts:view.counts, project:view.project, declared_scope_overlaps:view.declared_scope_overlaps},null,2);
    observeRows(view.sessions);
    show('activity',currentSessions.length?currentSessions.map(s=>[s.member,s.agent,s.activity,s.mode,s.owner,
      s.connection,s.usage?JSON.stringify(s.usage):'토큰 미확인'].filter(Boolean).join(' · ')):['관측 데이터 없음']);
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
setInterval(()=>{if(!document.hidden && !element('form').matches(':focus-within') && !document.querySelector('details[open]')) refresh()},5000);
</script></html>"""


def create_server(project, *, team=False, port=0):
    token = secrets.token_urlsafe(32)
    presence = Presence()
    publishers = json.loads(os.environ.get('DEVTHREAD_TEAM_PUBLISHERS', '{}')) if team else {}
    if not isinstance(publishers, dict) or len(publishers) > 100 or any(
            not name or len(name) > 80 or not isinstance(key, str) or len(key) < 24 or not key.isascii()
            for name, key in publishers.items()):
        raise Error('ACTIVITY', 'Expected DEVTHREAD_TEAM_PUBLISHERS as a JSON member-to-token map')
    if len(set(publishers.values())) != len(publishers):
        raise Error('ACTIVITY', 'Team publishers require distinct tokens')

    class Handler(BaseHTTPRequestHandler):
        def publisher(self):
            provided = self.headers.get('Authorization', '').encode()
            return next((name for name, key in publishers.items()
                         if hmac.compare_digest(provided, ('Bearer ' + key).encode())), None)

        def read_data(self):
            if self.headers.get_content_type() != 'application/json':
                raise ValueError()
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 65536:
                raise ValueError()
            return json.loads(self.rfile.read(size))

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
                    view = work_view(project, team=team)
                    if team:
                        view['sessions'].extend(presence.list(view['recorded_work']))
                        if view['sessions']:
                            view['agent_activity'] = 'observed'
                            view['token_usage'] = 'observed' if any(row['usage'] for row in view['sessions']) else 'unknown'
                    self.output(200, view)
                except Error as exc:
                    self.output(409, {'error': exc.message})
            elif self.path != '/api/view':
                self.output(404, {'error': 'Unknown endpoint'})

        def do_POST(self):
            if not self.authorized():
                return
            if team and self.path == '/api/activity':
                member = self.publisher()
                if member is None:
                    self.output(401, {'error': 'Team publisher token required'})
                    return
                try:
                    presence.update(member, self.read_data())
                    self.output(200, {'received': True})
                except (Error, ValueError, TimeoutError):
                    self.output(400, {'error': 'Invalid activity report'})
                return
            if not self.authenticated():
                return
            if not team or self.path != '/api/work':
                self.output(405, {'error': 'Work changes require Team'})
                return
            try:
                value = self.read_data()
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
    work_view(project, team=team, cached=True)
    server, token = create_server(project, team=team, port=port)
    with server:
        print(f'http://127.0.0.1:{server.server_port}/#{token}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return

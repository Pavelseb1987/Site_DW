import os, json, secrets, sqlite3, hashlib, re
from datetime import datetime
from zoneinfo import ZoneInfo
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from contextlib import closing

folder=os.getenv('DATA_DIR','data')
os.makedirs(folder,exist_ok=True)
path=folder+'/walks.db'
zone=ZoneInfo(os.getenv('FAMILY_TZ','Europe/Moscow'))
with closing(sqlite3.connect(path)) as db, db:
    db.execute("CREATE TABLE IF NOT EXISTS walks(id INTEGER PRIMARY KEY AUTOINCREMENT, person INTEGER, day TEXT, clock TEXT, device TEXT)")
    if 'device' not in [row[1] for row in db.execute("pragma table_info(walks)")]:
        db.execute("ALTER TABLE walks ADD COLUMN device TEXT")

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args):
        super().__init__(*args,directory='public')
    def reply(self,status,value=None,cookie=None):
        body=json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        if cookie: self.send_header('Set-Cookie',cookie)
        self.end_headers()
        self.wfile.write(body)
    def device(self):
        cookies=SimpleCookie(self.headers.get('Cookie',''))
        token=cookies['device'].value if 'device' in cookies else ''
        if not re.fullmatch('[0-9a-f]{64}',token):
            token=secrets.token_hex(32)
        cookie='device='+token+'; Path=/; HttpOnly; SameSite=Lax; Max-Age=34560000'
        if os.getenv('RAILWAY_ENVIRONMENT'):
            cookie+='; Secure'
        return hashlib.sha256(token.encode()).hexdigest(),cookie

    def do_GET(self):
        if self.path!='/api':return super().do_GET()
        device,cookie=self.device()
        with closing(sqlite3.connect(path)) as db:
            rows=db.execute('select id,person,day,clock,device=? from walks order by day,clock,id',(device,)).fetchall()
            self.reply(200,dict(now=datetime.now(zone).strftime('%Y-%m-%dT%H:%M'),walks=rows),cookie)

    def do_POST(self):
        try:
            size=int(self.headers['Content-Length'])
            if self.headers.get('Content-Type')!='application/json' or not 0<size<1024:raise ValueError()
            d=json.loads(self.rfile.read(size))
            i=d['person']
            if type(i)!=int or not 0<=i<6:raise ValueError()
            with closing(sqlite3.connect(path)) as db, db:
                db.execute('begin immediate')
                device,cookie=self.device()
                if self.path in ['/edit','/delete']:
                    row=db.execute('select device from walks where id=? and person=?',(d['id'],i)).fetchone()
                    if not row:return self.reply(404)
                    if row[0]!=device:return self.reply(403)
                if self.path in ['/add','/edit']:
                    day,clock=d['day'],d['clock']
                    if datetime.strptime(day+' '+clock,'%Y-%m-%d %H:%M').strftime('%Y-%m-%d %H:%M')!=day+' '+clock:raise ValueError()
                if self.path=='/add':db.execute('insert into walks(person,day,clock,device) values(?,?,?,?)',(i,day,clock,device))
                elif self.path=='/edit':cur=db.execute('update walks set clock=? where id=? and person=? and day=?',(clock,d['id'],i,day))
                elif self.path=='/delete':cur=db.execute('delete from walks where id=? and person=?',(d['id'],i))
                else:raise ValueError()
                if self.path!='/add' and not cur.rowcount:return self.reply(404)
                db.commit()
                self.reply(200,None,cookie)
        except (KeyError,ValueError,TypeError,sqlite3.InterfaceError):self.reply(400)

if __name__=='__main__':
    ThreadingHTTPServer((os.getenv('HOST','127.0.0.1'),int(os.getenv('PORT',8000))),Handler).serve_forever()

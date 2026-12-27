import os, json, secrets, sqlite3, time, re
from datetime import datetime
from zoneinfo import ZoneInfo
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from contextlib import closing

folder=os.getenv('DATA_DIR','data')
os.makedirs(folder,exist_ok=True)
path=folder+'/walks.db'
zone=ZoneInfo(os.getenv('FAMILY_TZ','Europe/Moscow'))
names=['Мама','Папа','Артем','Лизон','Макс','Влад']
with closing(sqlite3.connect(path)) as db, db:
    db.executescript("""
    CREATE TABLE IF NOT EXISTS walks(id INTEGER PRIMARY KEY AUTOINCREMENT, person INTEGER, day TEXT, clock TEXT);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, person INTEGER, expires REAL);
    CREATE TABLE IF NOT EXISTS attempts(person INTEGER, stamp REAL);
    CREATE TABLE IF NOT EXISTS pins(person INTEGER PRIMARY KEY, pin TEXT UNIQUE);
    """)
    for i in range(6):
        while not db.execute('select 1 from pins where person=?',(i,)).fetchone():
            db.execute('insert or ignore into pins values(?,?)',(i,f'{secrets.randbelow(1000000):06}'))
    db.commit()
    if __name__=='__main__' and 'pins' in __import__('sys').argv:
        for i,p in db.execute('select * from pins'): print(names[i],p)
        raise SystemExit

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
    def owner(self,db):
        c=SimpleCookie(self.headers.get('Cookie',''))
        if 'session' in c:
            row=db.execute('select person from sessions where token=? and expires>?',(c['session'].value,time.time())).fetchone()
            if row:return row[0]
    def do_GET(self):
        if self.path!='/api':return super().do_GET()
        with closing(sqlite3.connect(path)) as db:
            self.reply(200,dict(owner=self.owner(db),now=datetime.now(zone).strftime('%Y-%m-%dT%H:%M'),walks=db.execute('select * from walks order by day,clock,id').fetchall()))
    def do_POST(self):
        try:
            size=int(self.headers['Content-Length'])
            if self.headers.get('Content-Type')!='application/json' or not 0<size<1024:raise ValueError()
            d=json.loads(self.rfile.read(size))
            i=d['person']
            if type(i)!=int or not 0<=i<6:raise ValueError()
            with closing(sqlite3.connect(path)) as db, db:
                db.execute('begin immediate')
                owner=self.owner(db)
                if self.path=='/logout':
                    if owner!=None:db.execute('delete from sessions where token=?',(SimpleCookie(self.headers['Cookie'])['session'].value,))
                    db.commit()
                    return self.reply(200,None,'session=; Max-Age=0; Path=/')
                cookie=None
                if owner!=i:
                    now=time.time()
                    db.execute('delete from attempts where stamp<?',(now-300,))
                    if db.execute('select count(*) from attempts where person=?',(i,)).fetchone()[0]>=10:return self.reply(429)
                    if not secrets.compare_digest(str(d.get('pin','')),db.execute('select pin from pins where person=?',(i,)).fetchone()[0]):
                        db.execute('insert into attempts values(?,?)',(i,now))
                        return self.reply(403)
                    token=secrets.token_hex(32)
                    db.execute('delete from sessions where expires<?',(now,))
                    db.execute('insert into sessions values(?,?,?)',(token,i,now+2592000))
                    cookie='session='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=2592000'+('; Secure' if os.getenv('RAILWAY_ENVIRONMENT') else '')
                if self.path in ['/add','/edit']:
                    day,clock=d['day'],d['clock']
                    if datetime.strptime(day+' '+clock,'%Y-%m-%d %H:%M').strftime('%Y-%m-%d %H:%M')!=day+' '+clock:raise ValueError()
                if self.path=='/add':db.execute('insert into walks(person,day,clock) values(?,?,?)',(i,day,clock))
                elif self.path=='/edit':cur=db.execute('update walks set clock=? where id=? and person=? and day=?',(clock,d['id'],i,day))
                elif self.path=='/delete':cur=db.execute('delete from walks where id=? and person=?',(d['id'],i))
                else:raise ValueError()
                if self.path!='/add' and not cur.rowcount:return self.reply(404)
                db.commit()
                self.reply(200,None,cookie)
        except (KeyError,ValueError,TypeError,sqlite3.InterfaceError):self.reply(400)

if __name__=='__main__':
    ThreadingHTTPServer((os.getenv('HOST','127.0.0.1'),int(os.getenv('PORT',8000))),Handler).serve_forever()

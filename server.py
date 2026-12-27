import backups
import os, json, secrets, sqlite3, hashlib, re
from datetime import datetime, date, timedelta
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

    # Keep the actual date in walks, including for existing installations.
    db.execute("""CREATE VIEW IF NOT EXISTS walk_periods AS
        SELECT id, person, clock, device, day AS actual,
               CASE WHEN clock <= '03:00' THEN date(day,'-1 day') ELSE day END AS walk_day,
               CASE WHEN clock BETWEEN '03:01' AND '16:00' THEN 0 ELSE 1 END AS slot
        FROM walks""")

    db.execute("""CREATE VIEW IF NOT EXISTS walks_report AS
SELECT id AS "ID",
       CASE person
         WHEN 0 THEN 'Мама' WHEN 1 THEN 'Папа' WHEN 2 THEN 'Артем'
         WHEN 3 THEN 'Лизон' WHEN 4 THEN 'Макс' WHEN 5 THEN 'Влад'
         ELSE 'ID ' || person END AS "Имя",
       day AS "Дата",
       clock AS "Время",
       CASE WHEN clock BETWEEN '03:01' AND '16:00' THEN 'Утро' ELSE 'Вечер' END AS "Период",
       CASE WHEN clock <= '03:00' THEN date(day,'-1 day') ELSE day END AS "День в календаре"
FROM walks
ORDER BY day DESC, clock DESC, id DESC;""")

def period(day, clock):
    return ((day - timedelta(days=clock <= '03:00')).isoformat(),
            0 if '03:01' <= clock <= '16:00' else 1)

def snapshot(db, device, now):
    clock=now.strftime('%H:%M')
    today,slot=period(now.date(),clock)
    rows=db.execute("""SELECT id,person,walk_day,clock,device=?,slot,actual
        FROM walk_periods ORDER BY walk_day,slot,actual,clock,id""",(device,)).fetchall()
    late='13:30' <= clock <= '16:00' or clock >= '23:30' or clock <= '03:00'
    warning=late and not any(r[2]==today and r[5]==slot for r in rows)
    return dict(now=now.strftime('%Y-%m-%dT%H:%M'),today=today,slot=slot,warning=warning,walks=rows)

def store_walk(db, device, data, editing, now):
    person=data['person']
    if editing or 'clock' in data or 'day' in data:
        actual=date.fromisoformat(data['day'])
        clock=data['clock']
        if not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',clock):
            raise ValueError()
    else:
        clock=now.strftime('%H:%M')
        actual=now.date()
        if data.get('selected'):
            actual=date.fromisoformat(data['selected'])+timedelta(days=clock <= '03:00')
    day,slot=period(actual,clock)
    # BEGIN IMMEDIATE in the caller serializes this check with the write.
    others=db.execute("""SELECT person FROM walk_periods
        WHERE walk_day=? AND slot=? AND id<>?""",
        (day,slot,data['id'] if editing else -1)).fetchall()
    if (person,) in others or len(others)>=6:
        return 409
    values=(person,actual.isoformat(),clock)
    if editing:
        db.execute('UPDATE walks SET person=?,day=?,clock=? WHERE id=?',values+(data['id'],))
    else:
        db.execute('INSERT INTO walks(person,day,clock,device) VALUES(?,?,?,?)',values+(device,))
    return 200

from reminders import Reminders
push=Reminders(path,zone,snapshot)

class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, '.webmanifest':'application/manifest+json'}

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
        if self.path=='/push/config':
            return self.reply(200,dict(key=push.public,configured=len(push.secret)>=32))
        if self.path!='/api':return super().do_GET()
        device,cookie=self.device()
        with closing(sqlite3.connect(path)) as db:
            self.reply(200,snapshot(db,device,datetime.now(zone)),cookie)
    def do_POST(self):
        if self.path.startswith("/backup/"):
            return backups.handle(self,path,datetime.now(zone))
        try:
            if self.path in ('/cron/reminders','/cron/check','/cron/backup'):
                if not push.authorized(self.headers.get('X-Cron-Secret','')):
                    return self.reply(403)
                if self.path=='/cron/backup':
                    now=datetime.now(zone)
                    if not backups.configured():
                        return self.reply(503)
                    backups.try_daily(path,now)
                    saved=(backups.local_dir(path)/(now.date().isoformat()+'.dw')).exists()
                    return self.reply(200 if saved else 503,dict(saved=saved))
                if self.path=='/cron/check':
                    with closing(sqlite3.connect(path)) as db:
                        count=db.execute('SELECT count(*) FROM subscriptions').fetchone()[0]
                    return self.reply(200,dict(devices=count,local_time=datetime.now(zone).isoformat(timespec='minutes')))
                backups.try_daily(path,datetime.now(zone))
                return self.reply(*push.run())
            size=int(self.headers['Content-Length'])
            if self.headers.get('Content-Type')!='application/json' or not 0<size<4096:raise ValueError()
            d=json.loads(self.rfile.read(size))
            if self.path in ('/push/subscribe','/push/unsubscribe','/push/test'):
                device,cookie=self.device()
                status,body=push.manage(self.path,device,d)
                return self.reply(status,body,cookie)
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
                    status=store_walk(db,device,d,self.path=='/edit',datetime.now(zone))
                    if status!=200:return self.reply(status)
                elif self.path=='/delete':
                    db.execute('DELETE FROM walks WHERE id=?',(d['id'],))
                else:raise ValueError()
                walk=None
                if self.path=='/add':
                    walk=db.execute("""SELECT id,person,actual,clock,slot FROM walk_periods
                                       WHERE id=last_insert_rowid()""").fetchone()
                db.commit()
                if walk:
                    push.walk_added(db,device,walk)
                self.reply(200,None,cookie)
        except (OverflowError,KeyError,ValueError,TypeError,sqlite3.InterfaceError):self.reply(400)

if __name__=='__main__':
    ThreadingHTTPServer((os.getenv('HOST','127.0.0.1'),int(os.getenv('PORT',8000))),Handler).serve_forever()

"""Encrypted SQLite snapshots. Also works as a standalone recovery tool."""
import base64
import getpass
import hashlib
import json
import os
import re
import secrets
import sqlite3
import sys
import tempfile
import threading
import logging
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken

MAX_SIZE = 32 * 1024 * 1024
MAGIC = b'DW1:'
QUERY = 'SELECT id,person,day,clock,device FROM walks ORDER BY id'


def cipher(key):
    if not re.fullmatch('[a-fA-F0-9]{64}',key):
        raise ValueError('BACKUP_KEY')
    return Fernet(base64.urlsafe_b64encode(bytes.fromhex(key)))


def configured():
    values = [os.getenv(k,'') for k in ('ADMIN_SECRET','BACKUP_KEY','DRIVE_SECRET')]
    admin,key,drive = values
    return (len(admin)>=32 and bool(re.fullmatch('[a-fA-F0-9]{64}',key))
            and len(set(v.lower() for v in values))==3
            and os.getenv('CRON_SECRET','').lower() not in [admin.lower(),key.lower(),drive.lower() or '-'])


def export(path):
    # SQLite's backup API captures committed changes even in WAL mode.
    with tempfile.TemporaryDirectory() as tmp:
        filename=Path(tmp)/'snapshot.db'
        with closing(sqlite3.connect(path)) as src, closing(sqlite3.connect(filename)) as dest:
            src.backup(dest)
            dest.execute("PRAGMA journal_mode=DELETE")
            if dest.execute('PRAGMA quick_check').fetchone()!=('ok',):
                raise ValueError('corrupt database')
        encrypted=MAGIC+cipher(os.environ['BACKUP_KEY']).encrypt(filename.read_bytes())
        if len(encrypted)>MAX_SIZE:
            raise OverflowError()
        return encrypted


def decode(blob,key):
    if not blob.startswith(MAGIC):
        raise ValueError()
    f=cipher(key)
    token=blob[len(MAGIC):]
    raw=f.decrypt(token)
    if not raw.startswith(b'SQLite format 3\x00'):
        raise ValueError()
    return raw,datetime.fromtimestamp(f.extract_timestamp(token),timezone.utc).isoformat()


def inspect_copy(blob,key):
    raw,created=decode(blob,key)
    with tempfile.TemporaryDirectory() as tmp:
        filename=Path(tmp)/'copy.db'
        filename.write_bytes(raw)
        with closing(sqlite3.connect(filename.as_uri()+'?mode=ro',uri=True)) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            if db.execute('PRAGMA integrity_check').fetchone()!=('ok',):
                raise ValueError()
            rows=db.execute(QUERY).fetchall()
            for ident,person,day,clock,device in rows:
                if type(ident)!=int or ident<1 or type(person)!=int or person not in range(6):
                    raise ValueError()
                stamp=day+' '+clock
                if datetime.strptime(stamp,'%Y-%m-%d %H:%M').strftime('%Y-%m-%d %H:%M')!=stamp:
                    raise ValueError()
    return raw,created,rows


def restore(path,blob,confirm=None):
    _,created,rows=inspect_copy(blob,os.environ['BACKUP_KEY'])
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE' if confirm is not None else 'BEGIN')
        current=db.execute(QUERY).fetchall()
        revision=hashlib.sha256(blob+json.dumps(current).encode()).hexdigest()
        if confirm is None:
            return 200,dict(created=created,count=len(rows),current=len(current),revision=revision)
        if not rows or confirm!=revision:
            return 409,{}
        # Separate reader sees the last committed state while other writers wait.
        previous=export(path)
        target=Path(path).parent/'before-restore'
        target.mkdir(mode=0o700,exist_ok=True)
        name=datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')+'.dw'
        with (target/name).open('xb') as out:
            out.write(previous)
            out.flush()
            os.fsync(out.fileno())
        db.execute('DELETE FROM walks')
        db.executemany('INSERT INTO walks(id,person,day,clock,device) VALUES(?,?,?,?,?)',rows)
        return 200,dict(restored=len(rows),previous=name)


_lock=threading.Lock()


def local_dir(path):
    return Path(path).parent/'daily-backups'


def local_files(path):
    return sorted((p for p in local_dir(path).glob('*.dw')
                   if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}\.dw',p.name)), reverse=True)


def daily(path,now,payload=None):
    if not configured() or now.strftime('%H:%M')<'03:01':
        return
    with _lock:
        folder=local_dir(path)
        dest=folder/(now.date().isoformat()+'.dw')
        if dest.exists():
            return
        folder.mkdir(mode=0o700,exist_ok=True)
        tmp=dest.with_suffix('.tmp')
        with tmp.open('wb') as out:
            out.write(payload or export(path))
            out.flush()
            os.fsync(out.fileno())
        tmp.replace(dest)
        for old in local_files(path)[7:]:
            old.unlink()


def try_daily(path,now,payload=None):
    try:
        daily(path,now,payload)
    except (OSError, sqlite3.Error, ValueError, OverflowError):
        logging.exception('Daily backup failed')


def handle(handler,path,now):
    route=handler.path
    if not configured():
        return handler.reply(503)
    token=handler.headers.get('X-Backup-Token','').encode()
    expected=os.getenv('DRIVE_SECRET' if route=='/backup/drive' else 'ADMIN_SECRET','').encode()
    if len(expected)<32 or not secrets.compare_digest(token,expected):
        return handler.reply(403)
    try:
        if route in ('/backup/export','/backup/drive','/backup/local'):
            if route=='/backup/local':
                name=handler.headers.get('X-Backup-Name')
                file=next((p for p in local_files(path) if p.name==name),None)
                if not file:
                    return handler.reply(404)
                payload=file.read_bytes()
            else:
                payload=export(path)
                try_daily(path,now,payload)
            handler.send_response(200)
            handler.send_header('Cache-Control','no-store')
            handler.send_header('Content-Type','application/octet-stream')
            handler.send_header('Content-Disposition','attachment; filename="doggie-walk.dw"')
            handler.send_header('Content-Length',str(len(payload)))
            handler.end_headers()
            return handler.wfile.write(payload)
        if route=='/backup/status':
            with closing(sqlite3.connect(path)) as db:
                count=db.execute('SELECT count(*) FROM walks').fetchone()[0]
            return handler.reply(200,dict(count=count,files=[p.name for p in local_files(path)],drive=len(os.getenv('DRIVE_SECRET',''))>=32))
        if route not in ('/backup/preview','/backup/restore'):
            return handler.reply(404)
        size=int(handler.headers.get('Content-Length',0))
        if not 0<size<=MAX_SIZE:
            return handler.reply(413)
        blob=handler.rfile.read(size)
        confirmation=handler.headers.get('X-Confirm-Revision','') if route=='/backup/restore' else None
        return handler.reply(*restore(path,blob,confirmation))
    except (InvalidToken,ValueError,TypeError):
        return handler.reply(400)
    except OverflowError:
        return handler.reply(413)
    except (sqlite3.Error,OSError):
        return handler.reply(500)


if __name__=='__main__':
    if len(sys.argv)!=3:
        sys.exit('python3 backups.py doggie-walk.dw walks.db')
    try:
        raw,created,rows=inspect_copy(Path(sys.argv[1]).read_bytes(),getpass.getpass('BACKUP_KEY: ').strip())
        with os.fdopen(os.open(sys.argv[2],os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as output:
            output.write(raw)
        print('Восстановлено прогулок:',len(rows),'Дата копии:',created)
    except FileExistsError:
        sys.exit('Файл уже существует. Укажите новое имя.')
    except (ValueError,InvalidToken,sqlite3.Error):
        sys.exit('Проверьте ключ и целостность копии.')

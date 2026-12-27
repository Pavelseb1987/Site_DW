"""Web Push for the family calendar. Private keys never leave the data volume."""
import base64
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import requests
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid
from pywebpush import webpush, WebPushException


class DirectSession(requests.Session):
    def post(self, url, **kwargs):
        return super().post(url, allow_redirects=False, **kwargs)


def decode(value, size):
    if not isinstance(value, str) or not re.fullmatch('[A-Za-z0-9_-]{1,128}', value):
        raise ValueError()
    raw = base64.urlsafe_b64decode(value + '===')
    if len(raw) != size:
        raise ValueError()
    return raw


def validate(sub):
    endpoint = sub['endpoint']
    if not isinstance(endpoint, str) or len(endpoint) > 2048 or not endpoint.isascii():
        raise ValueError()
    url = urlsplit(endpoint)
    if url.scheme != 'https' or not re.fullmatch(
        r'fcm\.googleapis\.com|(?:[a-z0-9-]+\.)*push\.apple\.com|updates\.push\.services\.mozilla\.com|(?:[a-z0-9-]+\.)*notify\.windows\.com',
        url.netloc
    ) or not url.path.startswith('/') or any(c.isspace() for c in endpoint):
        raise ValueError()
    keys = sub['keys']
    decode(keys['auth'], 16)
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), decode(keys['p256dh'], 65))
    return endpoint, json.dumps(dict(endpoint=endpoint, keys={k: keys[k] for k in ('auth','p256dh')}))


class Reminders:
    def __init__(self, path, zone, snapshot):
        self.path, self.zone, self.snapshot = path, zone, snapshot
        self.lock = threading.Lock()
        self.delivery = ThreadPoolExecutor(max_workers=6, thread_name_prefix='walk-push')
        self.contact = os.getenv('VAPID_SUBJECT', 'https://sitedw-production.up.railway.app')
        self.secret = os.getenv('CRON_SECRET', '')
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS push_key(id INTEGER PRIMARY KEY, pem BLOB);
                CREATE TABLE IF NOT EXISTS subscriptions(
                    endpoint TEXT PRIMARY KEY, device TEXT NOT NULL, payload TEXT NOT NULL,
                    tested REAL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS push_log(
                    day TEXT, slot INTEGER, endpoint TEXT, PRIMARY KEY(day,slot,endpoint));
            """)
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT pem FROM push_key WHERE id=1').fetchone()
            if row:
                self.key = Vapid.from_pem(row[0])
            else:
                self.key = Vapid()
                self.key.generate_keys()
                db.execute('INSERT INTO push_key VALUES(1,?)', (self.key.private_pem(),))
        raw = self.key.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        self.public = base64.urlsafe_b64encode(raw).decode().rstrip('=')

    def authorized(self, token):
        return len(self.secret) >= 32 and secrets.compare_digest(self.secret.encode(), token.encode())

    def send(self, payload, message, ttl):
        try:
            with DirectSession() as session:
                response = webpush(subscription_info=json.loads(payload), data=json.dumps(message),
                    vapid_private_key=self.key, vapid_claims={'sub': self.contact},
                    timeout=5, ttl=ttl, requests_session=session, headers={'Urgency':'high'})
            return 'sent' if 200 <= response.status_code < 300 else 'failed'
        except WebPushException as exc:
            if getattr(exc.response,'status_code',0) in (404,410):
                return 'expired'
        except (ValueError, requests.RequestException):
            pass
        return 'failed'

    def manage(self, route, device, data):
        endpoint, payload = validate(data)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT payload, tested FROM subscriptions WHERE endpoint=? AND device=?',
                             (endpoint, device)).fetchone()
            if route == '/push/subscribe':
                if not row:
                    if db.execute('SELECT count(*) FROM subscriptions').fetchone()[0] >= 100:
                        return 429, {}
                    db.execute('INSERT OR IGNORE INTO subscriptions(endpoint,device,payload) VALUES(?,?,?)',
                               (endpoint, device, payload))
                    if not db.total_changes:
                        return 409, {}
                return 200, {'active':True}
            if route == '/push/unsubscribe':
                db.execute('DELETE FROM subscriptions WHERE device=? AND endpoint=?',(device,endpoint))
                return 200, {'active':False}
            if not row:
                return 404, {}
            if time.time() - row[1] < 30:
                return 429, {}
            db.execute('UPDATE subscriptions SET tested=? WHERE endpoint=?',(time.time(),endpoint))
            db.commit()
            result = self.send(row[0], {'body':'Проверка прошла успешно. Напоминания включены.', 'tag':'test'}, 120)
            if result == 'expired':
                db.execute('DELETE FROM subscriptions WHERE endpoint=?',(endpoint,))
            return (200 if result=='sent' else 502), {'result':result}

    def walk_added(self, db, device, walk):
        walk_id, person, actual, clock, slot = walk
        name = ('Мама', 'Папа', 'Артем', 'Лизон', 'Макс', 'Влад')[person]
        label = 'Вечерняя прогулка' if slot else 'Утренняя прогулка'
        stamp = datetime.fromisoformat(actual).strftime('%d.%m')
        message = {'body': f'{label} · {name} · {stamp} в {clock}', 'tag': f'added-{walk_id}'}
        for endpoint, payload in db.execute(
                'SELECT endpoint,payload FROM subscriptions WHERE device<>?', (device,)):
            self.delivery.submit(self._deliver_walk, endpoint, payload, message)

    def _deliver_walk(self, endpoint, payload, message):
        result = self.send(payload, message, 900)
        if result == 'expired':
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute('DELETE FROM subscriptions WHERE endpoint=? AND payload=?', (endpoint,payload))
        elif result == 'failed':
            print('Walk notification delivery failed', flush=True)

    def run(self, now=None):
        with self.lock, closing(sqlite3.connect(self.path)) as db, db:
            now = now or datetime.now(self.zone)
            state = self.snapshot(db, '', now)
            day, slot = state['today'], state['slot']
            if not state['warning']:
                return 200, {'result':'skipped','sent':0}
            db.execute("DELETE FROM push_log WHERE day < date(?, '-7 days')",(day,))
            pending = db.execute("""SELECT endpoint,payload FROM subscriptions s
                WHERE NOT EXISTS (SELECT 1 FROM push_log l WHERE l.day=? AND l.slot=?
                AND l.endpoint=s.endpoint)""",(day,slot)).fetchall()
            db.commit()
            end = datetime.fromisoformat(day).replace(tzinfo=self.zone) + timedelta(hours=27 if slot else 16, minutes=1)
            ttl = max(1,min(900,int((end-now).total_seconds())))
            body = ('Нет отметок о вечерней прогулке. Отметьте её до 03:00.' if slot else
                    'Нет отметок об утренней прогулке. Отметьте её до 16:00.')
            message = {'body':body, 'tag':f'walk-{day}-{slot}'}
            counts = dict(sent=0, failed=0, expired=0)
            with ThreadPoolExecutor(max_workers=10) as pool:
                tasks = {pool.submit(self.send,payload,message,ttl):ep for ep,payload in pending}
                for task,ep in tasks.items():
                    result = task.result()
                    counts[result] += 1
                    if result == 'sent':
                        db.execute('INSERT OR IGNORE INTO push_log VALUES(?,?,?)',(day,slot,ep))
                    elif result == 'expired':
                        db.execute('DELETE FROM subscriptions WHERE endpoint=?',(ep,))
                    db.commit()
            return (502 if counts['failed'] else 200), counts

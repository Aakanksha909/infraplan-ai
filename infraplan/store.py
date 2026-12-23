"""Local-only SQLite snapshots and embedding cache; no shared/public deployment."""
import os, sqlite3, json, hashlib, uuid
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from contextlib import contextmanager

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)

def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def now():
    return datetime.now(ZoneInfo('Asia/Kolkata')).isoformat(timespec='seconds')

class Store:

    def __init__(self, path=None):
        self.path = Path(path or os.getenv('INFRAPLAN_DB', 'runtime/infraplan.sqlite3'))

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path, timeout=10) as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, timestamp TEXT, parent TEXT, payload TEXT, hash TEXT, reviewed TEXT)')
            conn.execute('CREATE TABLE IF NOT EXISTS embeddings (key TEXT PRIMARY KEY, vector TEXT)')
            yield conn

    def save(self, payload, parent=None):
        id = uuid.uuid4().hex
        timestamp = now()
        digest = fingerprint(payload)
        with self.connection() as c:
            c.execute('INSERT INTO runs VALUES (?,?,?,?,?,NULL)', (id, timestamp, parent, canonical(payload), digest))
        return {'id': id, 'timestamp': timestamp, 'parent': parent, 'hash': digest, 'reviewed': None, **payload}

    def get(self, id):
        with self.connection() as c:
            row = c.execute('SELECT * FROM runs WHERE id=?', (id,)).fetchone()
        if not row:
            raise KeyError('Plan not found')
        id, timestamp, parent, payload, digest, reviewed = row
        payload = json.loads(payload)
        if fingerprint(payload) != digest:
            raise ValueError('Stored snapshot integrity check failed')
        return {'id': id, 'timestamp': timestamp, 'parent': parent, 'hash': digest, 'reviewed': reviewed, **payload}

    def review(self, id):
        run = self.get(id)
        if not run['result']['plans'] or not all((p['verification']['passed'] for p in run['result']['plans'].values())):
            raise ValueError('No verified plan to review')
        with self.connection() as c:
            c.execute('UPDATE runs SET reviewed=COALESCE(reviewed,?) WHERE id=?', (now(), id))
        return self.get(id)

    def history(self):
        with self.connection() as c:
            rows = c.execute('SELECT id,timestamp,parent,hash,reviewed FROM runs ORDER BY rowid DESC LIMIT 30').fetchall()
        return [dict(zip(('id', 'timestamp', 'parent', 'hash', 'reviewed'), row)) for row in rows]

    def cache_get(self, key):
        with self.connection() as c:
            row = c.execute('SELECT vector FROM embeddings WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def cache_put(self, key, vector):
        with self.connection() as c:
            c.execute('INSERT OR REPLACE INTO embeddings VALUES (?,?)', (key, canonical(vector)))

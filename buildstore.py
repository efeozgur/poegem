"""Yayınlanan build'lerin deposu (sqlite3, yalnızca standart kütüphane).

İstemciye güvenilmez: validate() gelen build'i sıfırdan kurar (yalnızca bilinen alanlar, sınırlı uzunluk ve sayı,
gem ve node kimlikleri oyun verisinde olmalı). Silme anahtarı yalnızca özet (sha256) olarak saklanır.
Yol: POEGEMS_BUILDS (üretimde yazılabilir bir dizin, ör. /var/lib/poegems/builds.sqlite); varsayılan data/shared/builds.sqlite."""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path

import i18n

MAX_BODY = 64 * 1024            # istek gövdesi
MAX_BUILDS = 20000              # depodaki toplam kayıt üst sınırı
MAX_PER_MINUTE = 30             # tüm ziyaretçiler için dakikada yayın (uygulama yalnız 127.0.0.1 görür; asıl sınır nginx'te)
MAX_STEPS, MAX_LEVEL = 12, 100
ROLES = {'main', 'side', 'utility'}
WEAPONS = {'', 'bow', 'crossbow', 'spear', 'quarterstaff', 'mace', 'sword', 'dagger', 'talisman', 'caster'}
DEFENSES = {0.1, 0.35, 0.8}
ID_RE = re.compile(r'[A-Za-z0-9_-]{6,16}')
GOAL_RE = re.compile(r'[a-z_]{1,20}')

_lock = threading.Lock()
_recent = []                    # son yayınların zamanları


def _path():
    root = Path(__file__).resolve().parent
    return Path(os.environ.get('POEGEMS_BUILDS') or root / 'data' / 'shared' / 'builds.sqlite')


def _connect():
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('CREATE TABLE IF NOT EXISTS builds (id TEXT PRIMARY KEY, secret TEXT NOT NULL, json TEXT NOT NULL, created INTEGER NOT NULL)')
    return db


def _text(value, limit):
    return str(value if value is not None else '')[:limit]


def _int(value, lo, hi, default):
    try:
        return min(hi, max(lo, round(float(value))))
    except (TypeError, ValueError, OverflowError):
        return default


def _ids(value, known, limit):
    out = []
    for item in value if isinstance(value, list) else []:
        item = str(item)
        if item in known and item not in out:
            out.append(item)
        if len(out) >= limit:
            break
    return out


def _skills(value, gem_ids, limit=16):
    out = []
    for k in value if isinstance(value, list) else []:
        if not isinstance(k, dict) or str(k.get('gem')) not in gem_ids:
            continue
        goals = [g for g in (k.get('goals') if isinstance(k.get('goals'), list) else []) if isinstance(g, str) and GOAL_RE.fullmatch(g)]
        out.append({
            'gem': str(k['gem']), 'level': _int(k.get('level'), 1, 40, 1),
            'supports': _ids(k.get('supports'), gem_ids, 5),
            'slots': _int(k.get('slots'), 1, 5, 5),
            'goals': goals[:10],
            'role': k.get('role') if k.get('role') in ROLES else 'main',
        })
        if len(out) >= limit:
            break
    return out


def validate(data, gem_ids, node_ids, class_names):
    """Geçerli build'i temiz kopya olarak döndürür; kullanılamazsa ValueError. gear ve reasons paylaşılmaz."""
    if not isinstance(data, dict) or data.get('v') != 1 or not isinstance(data.get('steps'), list) or not data['steps']:
        raise ValueError('build biçimi')
    cls = _text(data.get('cls'), 40)
    if cls not in class_names:
        raise ValueError('sınıf')
    out = {
        'v': 1, 'name': _text(data.get('name'), 80), 'cls': cls,
        'weapon': data.get('weapon') if data.get('weapon') in WEAPONS else '',
        'asc': _text(data.get('asc'), 40), 'ascAuto': bool(data.get('ascAuto')),
        'skills': _skills(data.get('skills'), gem_ids),
        'defense': data.get('defense') if data.get('defense') in DEFENSES else 0.35,
        'excluded': _ids(data.get('excluded'), node_ids, 200),
        'keys': _ids(data.get('keys'), node_ids, 6),
        'sockets': _ids(data.get('sockets'), node_ids, 8),
        'steps': [],
    }
    ranking = []
    for r in data.get('ranking') if isinstance(data.get('ranking'), list) else []:
        if isinstance(r, dict):
            ranking.append({'id': _text(r.get('id'), 40), 'name': _text(r.get('name'), 40), 'total': _int(r.get('total'), 0, 10 ** 6, 0)})
    out['ranking'] = ranking[:6]
    for s in data['steps'][:MAX_STEPS]:
        if not isinstance(s, dict):
            continue
        lo, hi = _int(s.get('from'), 1, MAX_LEVEL, 1), _int(s.get('to'), 1, MAX_LEVEL, 1)
        out['steps'].append({
            'from': lo, 'to': max(lo, hi), 'title': _text(s.get('title'), 80), 'note': _text(s.get('note'), 2000),
            'skills': _skills(s.get('skills'), gem_ids), 'nodes': _ids(s.get('nodes'), node_ids, 400), 'gear': {},
            'auto': s['auto'] if isinstance(s.get('auto'), bool) else True,
        })
    if not out['steps']:
        raise ValueError('adım yok')
    return out


def _hash(secret):
    return hashlib.sha256(secret.encode('utf-8')).hexdigest()


def publish(build):
    """(id, silme anahtarı). Dakikalık ve toplam sınırlar aşılırsa OverflowError."""
    body = json.dumps(build, ensure_ascii=False, separators=(',', ':'))
    now = time.time()
    with _lock:
        _recent[:] = [t for t in _recent if now - t < 60]
        if len(_recent) >= MAX_PER_MINUTE:
            raise OverflowError('çok sık')
        db = _connect()
        try:
            if db.execute('SELECT COUNT(*) FROM builds').fetchone()[0] >= MAX_BUILDS:
                raise OverflowError('depo dolu')
            secret = secrets.token_urlsafe(16)
            for _ in range(5):
                build_id = secrets.token_urlsafe(6)
                try:
                    with db:
                        db.execute('INSERT INTO builds VALUES (?, ?, ?, ?)', (build_id, _hash(secret), body, int(now)))
                    _recent.append(now)
                    return build_id, secret
                except sqlite3.IntegrityError:
                    continue
            raise OverflowError('kimlik üretilemedi')
        finally:
            db.close()


def get(build_id):
    """Kayıtlı build (dict) ya da None."""
    if not isinstance(build_id, str) or not ID_RE.fullmatch(build_id):
        return None
    if not _path().exists():
        return None
    db = _connect()
    try:
        row = db.execute('SELECT json FROM builds WHERE id = ?', (build_id,)).fetchone()
    finally:
        db.close()
    return json.loads(row[0]) if row else None


def delete(build_id, secret):
    """Silme anahtarı doğruysa True."""
    if not isinstance(build_id, str) or not isinstance(secret, str) or not ID_RE.fullmatch(build_id) or len(secret) > 64:
        return False
    with _lock:
        if not _path().exists():
            return False
        db = _connect()
        try:
            row = db.execute('SELECT secret FROM builds WHERE id = ?', (build_id,)).fetchone()
            if not row or not hmac.compare_digest(row[0], _hash(secret)):
                return False
            with db:
                db.execute('DELETE FROM builds WHERE id = ?', (build_id,))
            return True
        finally:
            db.close()


def summary(build, gem_names=None, asc_names=None, lang='tr'):
    """Sayfa başlığı ve açıklaması için (başlık, açıklama). asc_names: ascendancy kimliği -> adı."""
    names = gem_names or {}
    skills = [names.get(k['gem'], '') for k in build['skills'][:4] if names.get(k['gem'])]
    asc = (asc_names or {}).get(build['asc'])
    who = build['cls'] + (f' · {asc}' if asc else '')
    title = (build['name'] or who) + ' · Build'
    points = max((len(s['nodes']) for s in build['steps']), default=0)
    parts = [i18n.tr('{0} build planı', lang, who)]
    if skills:
        parts.append(i18n.tr('skill', lang) + ': ' + ', '.join(skills))
    if points:
        parts.append(i18n.tr('{0} pasif puan', lang, points))
    return title, ' · '.join(parts)

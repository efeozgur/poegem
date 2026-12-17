"""Eskiden yayınlanmış build'lerin deposu (sqlite3, yalnızca standart kütüphane): okuma ve silme. Yeni yayın yapılmaz.

Silme anahtarı yalnızca özet (sha256) olarak saklıdır.
Yol: POEGEMS_BUILDS (üretimde yazılabilir bir dizin, ör. /var/lib/poegems/builds.sqlite); varsayılan data/shared/builds.sqlite."""
import hashlib
import hmac
import json
import os
import re
import sqlite3
from pathlib import Path

import i18n

ID_RE = re.compile(r'[A-Za-z0-9_-]{6,16}')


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


def _hash(secret):
    return hashlib.sha256(secret.encode('utf-8')).hexdigest()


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

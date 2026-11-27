"""Atomic JSON snapshots. Path locks are leaf locks: never acquire app locks here."""
import json
import logging
import os
from pathlib import Path
import tempfile
import threading
import time

_locks = {}
_registry = threading.Lock()
_delays = (0.05, 0.1, 0.2, 0.4, 0.8)
log = logging.getLogger(__name__)

def _lock(path):
    key = os.path.normcase(os.path.abspath(path))
    with _registry:
        return _locks.setdefault(key, threading.RLock())

def _retry(fn, path, operation):
    for attempt in range(len(_delays) + 1):
        try:
            return fn()
        except OSError as exc:
            transient = getattr(exc, 'winerror', None) in (5, 32, 33)
            if not transient or attempt == len(_delays):
                log.exception('JSON %s failed path=%s pid=%s thread=%s attempts=%s',
                              operation, path, os.getpid(), threading.current_thread().name, attempt + 1)
                raise
            log.warning('JSON %s retry path=%s winerror=%s attempt=%s', operation, path, exc.winerror, attempt + 1)
            time.sleep(_delays[attempt])

def read_json(path):
    path = Path(path)
    with _lock(path):
        return _retry(lambda: json.loads(path.read_text(encoding='utf-8')), path, 'read')

def write_json(path, data):
    path = Path(path)
    payload = json.dumps(data, indent=2)
    with _lock(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                             prefix=path.name + '.', suffix='.tmp', delete=False) as f:
                temp = Path(f.name)
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            _retry(lambda: os.replace(temp, path), path, 'replace')
        finally:
            if temp is not None and temp.exists():
                try:
                    temp.unlink()
                except OSError:
                    log.exception('JSON temp cleanup failed path=%s; original target retained', temp)

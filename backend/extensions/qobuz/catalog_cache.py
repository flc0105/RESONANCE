"""Qobuz catalog snapshots shared by metadata lookup and download previews."""
import hashlib
import json
import re
from datetime import datetime
from threading import RLock
from urllib.request import getproxies
from ...metadata_cache import read_raw, save_raw
from .client import META_LIMIT, album_id, validate_catalog

_LOCK = RLock()


def scope(cfg):
    # Account and effective proxy may change catalog access or language. Never
    # persist credentials or reuse an authenticated response for a new account.
    if not cfg.get('app_id') or not cfg.get('token'):
        return None
    proxy = cfg.get('proxy') or getproxies()
    return hashlib.sha256(json.dumps([cfg['app_id'], cfg['token'], proxy], sort_keys=True).encode()).hexdigest()


class CatalogCache:
    def __init__(self, data_dir):
        self.root = data_dir / 'metadata_cache' / 'qobuz'
        self.tasks = data_dir / 'extensions' / 'qobuz' / 'tasks'

    @staticmethod
    def validate(aid, raw, context):
        if (len(raw) > META_LIMIT or not isinstance(context, dict) or context.get('album_id') != aid
                or context.get('http_status') != 200
                or context.get('catalog_sha256') != hashlib.sha256(raw).hexdigest()):
            raise ValueError('Qobuz 元数据缓存校验失败')
        data = json.loads(raw)
        validate_catalog(aid, data)
        return data

    @classmethod
    def read(cls, path, aid):
        raw = read_raw(path, META_LIMIT)
        context = json.loads(read_raw(path.with_suffix('.meta.json'), 64 * 1024))
        return cls.validate(aid, raw, context), raw, context

    @classmethod
    def write(cls, path, aid, raw, context):
        cls.validate(aid, raw, context)
        # Pair writes are serialized; a crash between writes is detected by SHA-256.
        save_raw(path, raw)
        save_raw(path.with_suffix('.meta.json'), json.dumps(context, ensure_ascii=False).encode())

    def save(self, cfg, aid, raw, context):
        key = scope(cfg)
        if key:
            with _LOCK:
                self.write(self.root / key / (album_id(aid) + '.json'), aid, raw, context)

    def load(self, cfg, aid):
        aid = album_id(aid)
        key = scope(cfg)
        with _LOCK:
            if key:
                try:
                    result = self.read(self.root / key / (aid + '.json'), aid)
                    if result[2].get('app_id') == cfg['app_id']:
                        return (*result, 'cache')
                except (OSError, ValueError, TypeError, AttributeError, KeyError):
                    pass
            else:
                # Without a configured account, an exact-ID lookup can still
                # use locally stored catalog text; it grants no download access.
                best = None
                for path in self.root.glob('*/' + aid + '.json'):
                    if not re.fullmatch(r'[0-9a-f]{64}', path.parent.name):
                        continue
                    try:
                        result = self.read(path, aid)
                        stamp = datetime.fromisoformat(result[2]['retrieved_at_utc']).timestamp()
                        if best is None or stamp > best[0]:
                            best = stamp, result
                    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError):
                        continue
                if best:
                    return (*best[1], 'cache')
            # Existing task evidence has no account fingerprint. Reuse it only
            # as explicitly identified historical metadata, never for downloads.
            historical = self.root / 'history' / (aid + '.json')
            try:
                result = self.read(historical, aid)
                return (*result, 'history')
            except (OSError, ValueError, TypeError, AttributeError, KeyError):
                pass
            best = None
            for path in self.tasks.glob('*/.evidence/' + aid + '.json'):
                try:
                    task = json.loads(read_raw(path.parent.parent / 'task.json', 4 * 1024 * 1024))
                    if task.get('id') != path.parent.parent.name or task.get('album', {}).get('id') != aid:
                        continue
                    result = self.read(path, aid)
                    stamp = datetime.fromisoformat(result[2]['retrieved_at_utc']).timestamp()
                    if best is None or stamp > best[0]:
                        best = stamp, result
                except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError):
                    continue
            if best:
                data, raw, context = best[1]
                self.write(historical, aid, raw, context)
                return data, raw, context, 'history'
        return None

"""Qobuz catalog snapshots shared by metadata lookup and download previews."""
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from contextlib import nullcontext
from threading import RLock
from urllib.request import getproxies
from ..metadata_cache import read_raw, MetadataCache
from .client import META_LIMIT, validate_catalog
from .product import qobuz_album_id

_LOCK = RLock()


def scope(cfg):
    # Account and effective proxy may change catalog access or language. Never
    # persist credentials or reuse an authenticated response for a new account.
    if not cfg.get('app_id') or not cfg.get('token'):
        return None
    proxy = cfg.get('proxy') or getproxies()
    return hashlib.sha256(json.dumps([cfg['app_id'], cfg['token'], proxy], sort_keys=True).encode()).hexdigest()


def pending_products(data_dir):
    """Pending downloads have independent evidence; keep their shared cache too."""
    refs = set()
    for path in (Path(data_dir) / 'extensions' / 'qobuz' / 'tasks').glob('*/task.json'):
        try:
            task = json.loads(read_raw(path, 4 * 1024 * 1024))
            if task['id'] != path.parent.name or not isinstance(task['state'], str):
                raise ValueError('无效下载任务')
            if task['state'] != 'completed':
                refs.add(('qobuz', qobuz_album_id(task['album']['id'])))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError('下载任务状态无法核验') from exc
    return refs


class CatalogCache:
    def __init__(self, data_dir):
        self.cache = MetadataCache(data_dir)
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

    def cached(self, aid, key):
        raw, context = self.cache.load('qobuz', aid, key, '', META_LIMIT)
        return self.validate(aid, raw, context), raw, context

    def save(self, cfg, aid, raw, context):
        aid = qobuz_album_id(aid)
        key = scope(cfg)
        if key:
            self.validate(aid, raw, context)
            with _LOCK:
                self.cache.save('qobuz', aid, key, '', raw, context)

    def load(self, cfg, aid, *, cache_only=False):
        aid = qobuz_album_id(aid)
        key = scope(cfg)
        read_error = None
        # SQLite-only reads need no evidence-file lock, particularly while
        # a batch fill holds a library write transaction.
        with (nullcontext() if cache_only else _LOCK):
            if key:
                try:
                    result = self.cached(aid, key)
                    if result[2].get('app_id') == cfg['app_id']:
                        return (*result, 'cache')
                except FileNotFoundError:
                    pass
                except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
                    read_error = exc
            else:
                # Preserve accountless exact-ID lookup; never grant download access.
                best = None
                for cache_scope in self.cache.scopes('qobuz', aid, ''):
                    if not re.fullmatch(r'[0-9a-f]{64}', cache_scope):
                        continue
                    try:
                        result = self.cached(aid, cache_scope)
                        stamp = datetime.fromisoformat(result[2]['retrieved_at_utc']).timestamp()
                        if best is None or stamp > best[0]:
                            best = stamp, result
                    except FileNotFoundError:
                        continue
                    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError) as exc:
                        read_error = exc
                if best:
                    return (*best[1], 'cache')
            # Existing task evidence has no account fingerprint. Reuse it only
            # as explicitly identified historical metadata, never for downloads.
            try:
                result = self.cached(aid, 'history')
                return (*result, 'history')
            except FileNotFoundError:
                pass
            except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
                read_error = exc
            if cache_only:
                if read_error is not None:
                    raise read_error
                return None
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
                self.cache.save('qobuz', aid, 'history', '', raw, context)
                return data, raw, context, 'history'
        return None

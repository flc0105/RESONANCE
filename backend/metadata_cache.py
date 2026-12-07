"""Atomic storage for complete remote metadata responses (not saved album edits)."""
import os
import tempfile


def read_raw(path, limit):
    with path.open('rb') as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('元数据缓存超过大小限制')
    return raw


def save_raw(path, raw):
    if isinstance(raw, str):
        raw = raw.encode('utf-8')
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            tmp = handle.name
            handle.write(raw)
        os.replace(tmp, path)
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)

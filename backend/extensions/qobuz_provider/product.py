"""Shared Qobuz product references and response interpretation."""
from backend.library.sources import qobuz_link_target, qobuz_native_id


def qobuz_album_id(value) -> str:
    if not isinstance(value, str):
        raise ValueError('请输入 Qobuz 专辑 URL 或 ID')
    value = value.strip()
    if '://' in value:
        value = qobuz_link_target(value)
        if value is None:
            raise ValueError('不是 Qobuz 专辑链接')
    if not qobuz_native_id(value):
        raise ValueError('无效专辑 ID')
    return value

def number(v, default=None):
    try:
        return int(str(v).split('/')[0])
    except (ValueError,TypeError):
        return default

def display_title(obj):
    t=obj.get('title'); v=obj.get('version')
    if not isinstance(t,str): return None
    if not isinstance(v,str) or not v.strip(): return t
    v=v.strip()
    if t.strip()==v or t.rstrip().endswith((f'({v})',f'[{v}]',f' - {v}',f' – {v}')): return t
    return f'{t} ({v})'

def tracks(d): return (d.get('tracks') or {}).get('items') or []

def track_pos(t): return number(t.get('media_number'),1),number(t.get('track_number'))

def name(obj,key):
    return (obj.get(key) or {}).get('name') if isinstance(obj.get(key),dict) else None

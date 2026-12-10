"""Shared Qobuz product and track response interpretation."""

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

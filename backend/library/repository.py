"""Configured music libraries: one row per directory, caller-owned transactions."""


def rows(c):
    return [dict(id=r['id'],name=r['name'],path=r['path'],enabled=bool(r['enabled']),created_at=r['created_at'])
            for r in c.execute('SELECT id,name,path,enabled,created_at FROM library ORDER BY position,id')]


def replace(c, libraries):
    previous={r['id']:bool(r['enabled']) for r in c.execute('SELECT id,enabled FROM library')}
    current={r['id']:r['enabled'] for r in libraries}
    c.executemany('DELETE FROM library WHERE id=?', ((i,) for i in previous.keys()-current.keys()))
    c.executemany('''INSERT INTO library(id,name,path,enabled,position) VALUES(?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET name=excluded.name,path=excluded.path,enabled=excluded.enabled,position=excluded.position''',
        ((r['id'],r['name'],r['path'],int(r['enabled']),i) for i,r in enumerate(libraries)))
    return {i for i in previous.keys()|current.keys() if previous.get(i)!=current.get(i)}

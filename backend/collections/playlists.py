"""User playlist operations and transactional collection imports."""
from backend.library.paths import safe_path
from backend.collections.errors import DuplicatePlaylistTrack


class PlaylistService:
    def __init__(self, library):
        self.library = library

    def list(self):
        with self.library.database.connect() as c: return [dict(x) for x in c.execute('SELECT p.*,count(i.id) AS count FROM playlists p LEFT JOIN playlist_items i ON i.playlist_id=p.id GROUP BY p.id ORDER BY p.id')]

    def get(self,id):
        with self.library.database.connect() as c:
            c.execute('BEGIN')
            p=c.execute('SELECT * FROM playlists WHERE id=?',(id,)).fetchone()
            if not p: raise KeyError('Playlist not found')
            rows=c.execute('SELECT tracks.*,i.id AS item_id,(SELECT f.added FROM favorites f WHERE f.track_id=tracks.id) AS favorite_added, '+self.library.queries.RELATED_COUNT+' FROM playlist_items i JOIN tracks ON tracks.id=i.track_id WHERE i.playlist_id=? ORDER BY i.position,i.id',(id,)).fetchall()
            return dict(p,items=self.library.queries.public_tracks(c,rows))

    @staticmethod
    def _create_playlist(c,name):
        name=str(name).strip()
        if not name or len(name)>150: raise ValueError('Name must be 1–150 characters')
        return c.execute('INSERT INTO playlists(name) VALUES(?)',(name,)).lastrowid

    def create_playlist(self,name):
        with self.library.database.connect() as c: id=self._create_playlist(c,name)
        return self.get(id)

    def rename_playlist(self,id,name):
        self.get(id); name=str(name).strip()
        if not name or len(name)>150: raise ValueError('Invalid name')
        with self.library.database.connect() as c: c.execute('UPDATE playlists SET name=? WHERE id=?',(name,id))

    def delete_playlist(self,id):
        self.get(id)
        with self.library.database.connect() as c: c.execute('DELETE FROM playlists WHERE id=?',(id,))

    @staticmethod
    def _validate_track_ids(ids):
        if not isinstance(ids,list) or len(ids)>10000 or any(not isinstance(t,str) or not t for t in ids):
            raise ValueError('Invalid track list')

    @staticmethod
    def _add_items(c,id,ids,*,skip_duplicates=False):
        if not c.execute('SELECT 1 FROM playlists WHERE id=?',(id,)).fetchone(): raise KeyError('Playlist not found')
        existing={row[0] for row in c.execute('SELECT track_id FROM playlist_items WHERE playlist_id=?',(id,))}
        requested=set(); insert=[]
        for t in ids:
            if t in requested or t in existing:
                if skip_duplicates: continue
                raise DuplicatePlaylistTrack('存在重复曲目，本次添加已取消。')
            requested.add(t)
            if not c.execute('SELECT 1 FROM tracks WHERE id=?',(t,)).fetchone(): raise KeyError('Track not found')
            insert.append(t)
        pos=c.execute('SELECT coalesce(max(position),-1)+1 FROM playlist_items WHERE playlist_id=?',(id,)).fetchone()[0]
        c.executemany('INSERT INTO playlist_items(playlist_id,track_id,position) VALUES(?,?,?)',
                      [(id,t,pos+i) for i,t in enumerate(insert)])
        return len(insert)

    def add_items(self,id,ids):
        self._validate_track_ids(ids)
        # Validate and insert under the same write transaction, including concurrent requests.
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            self._add_items(c,id,ids)

    def import_collection(self,target,ids,*,name=None,playlist_id=None):
        """Commit the explicitly selected current track IDs, in preview order."""
        self._validate_track_ids(ids)
        if not ids: raise ValueError('没有可导入的曲目')
        if target not in ('new','playlist','favorites'): raise ValueError('Invalid import target')
        if target=='new' and not isinstance(name,str): raise ValueError('Invalid playlist name')
        if target=='playlist' and (type(playlist_id) is not int or playlist_id<=0): raise ValueError('Invalid playlist ID')
        if not self.library.lock.acquire(blocking=False): raise ValueError('音乐库正在更新，请稍后重试')
        try:
            roots={r['id']:r['path'] for r in self.library.settings.roots() if r['online']}
            with self.library.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                for t in dict.fromkeys(ids):
                    row=c.execute('SELECT root,rel FROM tracks WHERE id=? AND available=1',(t,)).fetchone()
                    try:
                        valid=row is not None and row['root'] in roots and safe_path(roots[row['root']],row['rel']).is_file()
                    except (OSError,ValueError): valid=False
                    if not valid: raise ValueError('曲目已不可用，请重新匹配后导入')
                if target=='favorites':
                    added=self.library.collections.insert_favorites(c,reversed(list(dict.fromkeys(ids))))
                    playlist_id=None
                else:
                    if target=='new': playlist_id=self._create_playlist(c,name)
                    added=self._add_items(c,playlist_id,ids,skip_duplicates=True)
            return {'playlist_id':playlist_id,'added':added,'duplicates':len(ids)-added}
        finally: self.library.lock.release()

    def remove_item(self,id,item):
        self.remove_items(id,[item],require_all=False)

    def remove_items(self,id,items,*,require_all=True):
        if not isinstance(items,list) or not items or len(items)>10000 or any(type(item) is not int or item<=0 for item in items):
            raise ValueError('Invalid playlist item list')
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            existing={row[0] for row in c.execute('SELECT id FROM playlist_items WHERE playlist_id=?',(id,))}
            if require_all and not set(items).issubset(existing): raise ValueError('歌单已变化，请刷新后重试')
            c.executemany('DELETE FROM playlist_items WHERE playlist_id=? AND id=?',((id,item) for item in dict.fromkeys(items)))

    def reorder(self,id,items):
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE'); existing=[x[0] for x in c.execute('SELECT id FROM playlist_items WHERE playlist_id=?',(id,))]
            if not isinstance(items,list) or sorted(existing)!=sorted(items): raise ValueError('Playlist changed; reload')
            c.executemany('UPDATE playlist_items SET position=? WHERE playlist_id=? AND id=?',[(i,id,item) for i,item in enumerate(items)])

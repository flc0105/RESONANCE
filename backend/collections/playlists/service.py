"""Playlist rules and transaction ownership."""
from backend.collections.errors import DuplicatePlaylistTrack
from backend.collections.playlists import repository as repo

MAX_TRACKS = 10000


def validate_track_ids(ids):
    if not isinstance(ids,list) or len(ids)>MAX_TRACKS or any(not isinstance(t,str) or not t for t in ids):
        raise ValueError('Invalid track list')


def transfer_track_references(c, source, target):
    """Preserve the earliest position and item ID inside the caller's transaction."""
    seen=set()
    for row in repo.transfer_candidates(c, source, target):
        if row['playlist_id'] in seen:
            repo.delete_item(c, row['id'])
        else:
            seen.add(row['playlist_id'])
            repo.replace_track(c, row['id'], target)


class PlaylistService:
    def __init__(self, database, track_queries):
        self.database = database
        self.track_queries = track_queries

    def list(self):
        with self.database.connect() as c:
            return [dict(row) for row in repo.list_playlists(c)]

    def get(self,id):
        with self.database.connect() as c:
            c.execute('BEGIN')
            p=repo.get(c,id)
            if not p: raise KeyError('Playlist not found')
            return dict(p,items=self.track_queries.public_tracks(c,repo.items(c,id)))

    def create_in_transaction(self,c,name):
        name=str(name).strip()
        if not name or len(name)>150: raise ValueError('Name must be 1–150 characters')
        return repo.create(c,name)

    def create_playlist(self,name):
        with self.database.connect() as c: id=self.create_in_transaction(c,name)
        return self.get(id)

    def rename_playlist(self,id,name):
        self.get(id); name=str(name).strip()
        if not name or len(name)>150: raise ValueError('Invalid name')
        with self.database.connect() as c: repo.rename(c,id,name)

    def delete_playlist(self,id):
        self.get(id)
        with self.database.connect() as c: repo.delete(c,id)

    def add_in_transaction(self,c,id,ids,*,skip_duplicates=False):
        """Add validated IDs under a write transaction owned by the caller."""
        if not repo.exists(c,id): raise KeyError('Playlist not found')
        existing=repo.track_ids(c,id)
        requested=set(); insert=[]
        for t in ids:
            if t in requested or t in existing:
                if skip_duplicates: continue
                raise DuplicatePlaylistTrack('存在重复曲目，本次添加已取消。')
            requested.add(t)
            if not repo.track_exists(c,t): raise KeyError('Track not found')
            insert.append(t)
        repo.insert_items(c,id,insert,repo.next_position(c,id))
        return len(insert)

    def add_items(self,id,ids):
        validate_track_ids(ids)
        # Validate and insert under the same write transaction, including concurrent requests.
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            self.add_in_transaction(c,id,ids)

    def remove_item(self,id,item):
        self.remove_items(id,[item],require_all=False)

    def remove_items(self,id,items,*,require_all=True):
        if not isinstance(items,list) or not items or len(items)>10000 or any(type(item) is not int or item<=0 for item in items):
            raise ValueError('Invalid playlist item list')
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            existing={r['id'] for r in repo.visible_item_positions(c,id)}
            if require_all and not set(items).issubset(existing): raise ValueError('歌单已变化，请刷新后重试')
            repo.remove_items(c,id,dict.fromkeys(items))

    def reorder(self,id,items):
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE'); existing=[r['id'] for r in repo.visible_item_positions(c,id)]
            if not isinstance(items,list) or sorted(existing)!=sorted(items): raise ValueError('Playlist changed; reload')
            repo.reorder(c,id,items)

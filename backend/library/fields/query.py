"""Collection queries over the same field definitions used by individual records."""
from backend.library.visibility import enabled_library
from backend.metadata import query as metadata
from backend.library.indexes.genres import service as genres
from .contract import ALBUM_FACTS, FACTS, SAVED, credit_role, spec_label
from . import repository as repo
from .values import Album


def saved(name, *, members=False):
    if name not in SAVED:
        return 'SELECT NULL AS entity_id, NULL AS value, NULL AS type WHERE 0'
    return (metadata.members if members else metadata.saved_field)(*SAVED[name])


class _AlbumRelease:
    """One group of visible tracks, independent of the current search page."""
    def __init__(self):
        self.rows = []
        self.meta = {}

    def step(self, tags, indexed, adopted):
        self.rows.append({'tags': tags, 'date': indexed})
        if adopted:
            self.meta['release_date'] = adopted

    def finalize(self):
        album = Album({'meta': self.meta, 'sources': {}}, self.rows)
        year = album.get('album.effective.release_year')
        return f'{year:04d}' if year else None


def release_years(c, ids=None):
    c.create_aggregate('library_release', 3, _AlbumRelease)
    restriction = '' if ids is None else 'AND t.album_id IN (' + ','.join('?' * len(ids)) + ')'
    return f"""SELECT t.album_id AS entity_id, library_release(t.tags,t.date,m.value) AS value
        FROM tracks t LEFT JOIN ({saved('album.saved.release_date')}) m ON m.entity_id=t.album_id
        WHERE {enabled_library('t')} AND t.available=1 {restriction} GROUP BY t.album_id"""


def needs_refresh(path):
    return path in ('track.effective.genre', 'album.effective.genre')


def values(c, path, protected=()):
    return repo.distribution(c, membership(c, path, protected=protected))


def membership(c, name, roles=(), protected=()):
    if needs_refresh(name):
        return genres.membership(c, name == 'album.effective.genre'), []
    if name == 'album.effective.release_year':
        return repo.album_members(release_years(c))
    if name in ALBUM_FACTS:
        return repo.album_facts(c, name)
    if name == 'track.audio.spec':
        c.create_function('audio_spec_label', 2, spec_label, deterministic=True)
        return repo.track_scalar('audio_spec_label(t.bits,t.rate)')
    if name in FACTS:
        return repo.track_scalar('CAST(t.' + FACTS[name] + ' AS TEXT)')
    role = credit_role(name)
    if role:
        name, roles = 'track.saved.credits', (role,)
    if not name.startswith(('track.saved.', 'album.saved.')):
        if name.startswith('album.'):
            return repo.computed_albums(c, name)
        return repo.computed_tracks(c, name, tuple(protected))
    if name == 'track.saved.credits':
        relation, entity = metadata.credit_members(), 'id'
        predicate = 'm.role IN (' + ','.join('?' for _ in roles) + ')'
    else:
        relation = saved(name, members=True)
        entity = 'album_id' if name.startswith('album.') else 'id'
        predicate = '1'
    return f"""SELECT DISTINCT t.id AS track_id,t.album_id,m.value FROM tracks t
        JOIN ({relation}) m ON m.entity_id=t.{entity}
        WHERE {enabled_library('t')} AND t.available=1 AND {predicate}
        AND m.type='text' AND trim(m.value)<>'' """, list(roles)

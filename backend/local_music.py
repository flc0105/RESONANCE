"""Local release facts from indexed rows or newly inspected audio files."""
import json
from .audio_info import TrackFields, tag_fields
from .sources import MORA_PRODUCT, MORA_TRACK, qobuz_tag_id


class LocalTrack(TrackFields):
    id: str
    source: str
    albumartist: str
    album: str


LOCAL_TRACK_COLUMNS = tuple(LocalTrack.__annotations__)


class LocalRelease:
    """Collect ordered tracks and their original catalog identity evidence.

    The native-tag selection policy is supplied by the caller. The Qobuz
    identity requires the same unambiguous ID on every track.
    """
    def __init__(self, artist, album, *, first_tag_only=False):
        self.artist = artist
        self.album = album
        self.tracks: list[LocalTrack] = []
        self._first_tag_only = first_tag_only
        self._catalogs = set()
        self._track_ids = set()
        self._qobuz_ids = set()

    def add(self, row, fields=None):
        track = {key: row[key] for key in LOCAL_TRACK_COLUMNS}
        if fields is None:
            fields = tag_fields(json.loads(track['tags'] or '[]'), canonical=True)
        for key, target in ((MORA_PRODUCT, self._catalogs), (MORA_TRACK, self._track_ids)):
            values = fields.get(key, [])
            target.update(v for v in (values[:1] if self._first_tag_only else values) if v)
        self._qobuz_ids.add(qobuz_tag_id(fields))
        self.tracks.append(track)

    def context(self, *, include_tracks=True):
        result = dict(artist=self.artist, album=self.album, catalogs=sorted(self._catalogs),
                      trackIds=sorted(self._track_ids))
        if len(self._qobuz_ids) == 1 and None not in self._qobuz_ids:
            result['qobuzId'] = next(iter(self._qobuz_ids))
        if include_tracks:
            result['trackRows'] = self.tracks
        return result

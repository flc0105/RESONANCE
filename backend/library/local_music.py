"""Local release facts from indexed rows or newly inspected audio files."""
from backend.media.audio_info import TrackFields, row_tag_fields
from backend.library.sources import release_identities


class LocalTrack(TrackFields):
    id: str
    source: str
    albumartist: str
    album: str


class LocalRelease:
    """Collect ordered tracks and their original catalog identity evidence.

    The native-tag selection policy is supplied by the caller. Link evidence requires the same unambiguous identity on every track.
    """
    def __init__(self, artist, album, *, first_tag_only=False):
        self.artist = artist
        self.album = album
        self.tracks: list[LocalTrack] = []
        self._first_tag_only = first_tag_only
        tags, links = release_identities({})
        self._tags = tags
        self._links = {key: set() for key in links}

    def add(self, row, fields=None):
        track = {key: row[key] for key in LocalTrack.__annotations__}
        if fields is None:
            fields = row_tag_fields(track, canonical=True)
        tags, links = release_identities(fields, first_tag_only=self._first_tag_only)
        for key, values in tags.items():
            self._tags[key].update(values)
        for key, value in links.items():
            self._links[key].add(value)
        self.tracks.append(track)

    def context(self, *, include_tracks=True):
        result = dict(artist=self.artist, album=self.album)
        result['native'] = {key: sorted(values) for key, values in self._tags.items()}
        result['native'].update({key: next(iter(values)) for key, values in self._links.items()
                                 if len(values) == 1 and None not in values})
        if include_tracks:
            result['trackRows'] = self.tracks
        return result

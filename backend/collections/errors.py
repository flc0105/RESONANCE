"""Collection domain errors."""


class DuplicatePlaylistTrack(ValueError):
    """A request would insert a track more than once into the same playlist."""


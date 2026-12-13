"""Manual online lyrics actions; local lyric resolution remains in Core."""
from . import provider
from backend.media.lyrics import lyric_offset


class OnlineLyrics:
    def __init__(self, library):
        self.library = library
        self.actions = {name: self._action(handler) for name, handler in (
            ('online-context', self.context), ('search', self.search),
            ('preview', self.preview), ('check-update', self.check_update),
            ('save', self.save),
        )}

    @staticmethod
    def _action(handler):
        # Preserve the existing error status and description at the HTTP boundary.
        def call(params):
            track_id = params.get('trackId')
            if not isinstance(track_id, str) or not track_id:
                raise ValueError('trackId required')
            try:
                return handler(track_id, params)
            except provider.ProviderError as exc:
                from werkzeug.exceptions import BadGateway
                raise BadGateway(description=str(exc)) from exc
            except provider.SaveConflict as exc:
                from werkzeug.exceptions import Conflict
                raise Conflict(description=str(exc)) from exc
        return call

    def context(self, track_id, params):
        return provider.context(self.library, track_id)

    def search(self, track_id, params):
        self.library.queries.track(track_id)
        return dict(items=provider.search(params.get('keyword')))

    def preview(self, track_id, params):
        self.library.queries.track(track_id)
        return dict(provider.fetch_preview(params.get('result')),
                    offset_ms=lyric_offset(self.library, track_id))

    def check_update(self, track_id, params):
        return provider.check_update(self.library, track_id)

    def save(self, track_id, params):
        return provider.save(self.library, track_id, params.get('text'),
                             params.get('expected'), params.get('directory'),
                             params.get('filename'))

    def close(self):
        pass  # Registry drains synchronous requests before closing.


create = OnlineLyrics

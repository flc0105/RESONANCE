"""Read-only examples of extension actions using the library service."""


class DemoService:
    def __init__(self, library):
        self.library = library
        self.actions = {'track.info': self.track, 'library.list': self.roots, 'library.folders': self.folders}

    def track(self, params):
        track_id = params.get('trackId')
        if not isinstance(track_id, str) or not track_id:
            raise ValueError('trackId required')
        return self.library.queries.track(track_id)

    def roots(self, params):
        return self.library.settings.roots()

    def folders(self, params):
        root_id = params.get('rootId')
        if not isinstance(root_id, str) or not root_id:
            raise ValueError('rootId required')
        return [entry for entry in self.library.folders.folder(root_id, '') if entry['directory']]

    def close(self):
        pass


create = DemoService

"""Read-only examples of extension actions using the library service."""


class DemoService:
    def __init__(self, library):
        self.library = library
        self.actions = {'track.info': self.track, 'library.list': self.libraries, 'library.folders': self.folders}

    def track(self, params):
        track_id = params.get('trackId')
        if not isinstance(track_id, str) or not track_id:
            raise ValueError('trackId required')
        return self.library.tracks.track(track_id)

    def libraries(self, params):
        return self.library.settings.enabled_libraries()

    def folders(self, params):
        library_id = params.get('library_id')
        if not isinstance(library_id, str) or not library_id:
            raise ValueError('library_id required')
        return [entry for entry in self.library.folders.folder(library_id, '') if entry['directory']]

    def close(self):
        pass


create = DemoService

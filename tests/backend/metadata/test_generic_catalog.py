"""Declarative sources must work without any of the built-in online providers."""
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from backend.library.service import Library
from backend.core.json_store import atomic_json
from backend.extensions.online_metadata_manager.service import MetadataManager
from metadata.test_support import manager_for


class GenericCatalogTests(unittest.TestCase):
    def test_two_declarative_sources_share_native_recording_and_audio_matching(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            lib = Library(base/'data', base/'config.json')
            with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(lib.data.parent / 'fixture-r')))
            svc = manager_for(lib)
            row = dict(id='t1', library_id='r', rel='t1.flac', album_id='album', artist='Artist', albumartist='Artist',
                       album='Album', title='Song', disc=1, track=1, duration=100, source='fixture', codec='FLAC',
                       bits=24, rate=96000, channels=2, available=1, search='Song',
                       tags=json.dumps([('albumid','r1'), ('trackid','t1'), ('ISRC','JPABC2512345')]))
            with lib.database.connect() as conn:
                lib.indexer.index_track(conn, row)
            album = dict(id='r1', title='Album', artist='Artist', count=1, bits=24, rate=96000, channels=2)
            track = dict(id='t1', title='Song', disc=1, number=1, duration=100, isrc='JPABC2512345', composer='Remote C',
                         bits=24, rate=96000, channels=2)
            calls = []
            class Handler(BaseHTTPRequestHandler):
                def do_GET(self):
                    calls.append(self.path)
                    body = {'results':[album]} if '/search' in self.path else {'album':album,'tracks':[track]}
                    self.send_response(200)
                    self.send_header('Content-Type','application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps(body).encode())
                def log_message(self,*args): pass
            with ThreadingHTTPServer(('127.0.0.1',0), Handler) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    for name, native in [('fixture-native', True), ('fixture-recording', False)]:
                        fields = dict(catalog='id',title='title',artist='artist',tracks='count',bits='bits',rate='rate',channels='channels')
                        cfg = dict(id=name,label=name,api=dict(baseUrl=f'http://127.0.0.1:{server.server_port}',allowHttp=True,
                            search=dict(path=f'/{name}/search',items='results',fields=fields),
                            metadata=dict(path=f'/{name}/albums/$id',fields=fields)),
                            response=dict(albumRoot='$.album',tracksRoot='$.tracks',trackAttributes='$'),
                            mapping={'album':{},'track':{'composer':'composer','isrc':'isrc'}},
                            matching={'remoteTrack':dict(id='id',title='title',disc='disc',track='number',duration='duration',
                                                         isrc='isrc',bits='bits',rate='rate',channels='channels')})
                        if native:
                            cfg['matching'].update(localProductTag='albumid',localTrackTag='trackid')
                        atomic_json(svc.metadata.registry.path/f'{name}.json', cfg)
                    svc.reload_providers({})
                    for name, expected in [('fixture-native','exact'),('fixture-recording','best_guess')]:
                        params = dict(albumId='album',provider=name,field='isrc',url='r1')
                        data = svc.fetch_metadata(params)
                        self.assertEqual(data['match'],expected)
                        self.assertEqual(data['trackTitles'],['Song'])
                        self.assertEqual(data['trackCredits'][0]['isrc'],['JPABC2512345'])
                        self.assertFalse(data.get('upc'))
                        before = len(calls)
                        self.assertEqual(svc.search_metadata(dict(params,keyword='Album'))[0]['match'],expected)
                        self.assertEqual(len(calls),before+1)  # search only; cached detail is reused
                        # Matching is shared by Organizer as well as the metadata editor.
                        from backend.extensions.album_organizer.service import AlbumOrganizer
                        org = AlbumOrganizer(lib,registry=svc.metadata.registry)
                        try:
                            from unittest.mock import patch
                            local = svc.metadata_context(params,include_tracks=True)
                            with patch.object(org,'metadata_context',return_value=local):
                                self.assertEqual(org.search_metadata(dict(params,keyword='Album'))[0]['match'],expected)
                        finally: org.close()
                    for key,value in [('rate',44100),('isrc','JPABC2512346')]:
                        old = track[key]; track[key] = value
                        params = dict(albumId='album',provider='fixture-recording',field='isrc',url='r1',refresh=True)
                        self.assertFalse(svc.fetch_metadata(params).get('match'))
                        self.assertFalse(svc.search_metadata(dict(params,keyword='Album'))[0].get('match'))
                        track[key] = old
                finally:
                    server.shutdown()

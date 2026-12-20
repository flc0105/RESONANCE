"""Exercise the standard HTTP API with optional extension code physically absent."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class PluginFreeHTTPTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('flask'), 'Flask required')
    def test_standard_api_with_only_extension_host(self):
        project = Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(project / 'backend', root / 'backend',
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            shutil.copytree(project / 'contracts', root / 'contracts')
            # Remove concrete plugins AND optional shared provider modules, not
            # merely disable registration. A fresh interpreter cannot use a
            # cached import from the original project.
            for path in (root / 'backend/extensions').iterdir():
                if path.name in {'registry.py', 'state.py', 'contracts.py', '__init__.py'}:
                    continue
                if path.is_dir(): shutil.rmtree(path)
                else: path.unlink()
            env = dict(os.environ, PYTHONPATH=str(root))
            result = subprocess.run([sys.executable, '-c', HTTP_PROBE], cwd=root,
                                    env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('PLUGIN_FREE_HTTP_OK', result.stdout)


HTTP_PROBE = r'''
import contextlib
import io
import time
import uuid
import wave
from pathlib import Path
import backend.app
from backend.extensions.registry import discover_extensions

root = Path.cwd()
assert Path(backend.app.__file__).resolve().is_relative_to(root)
assert not discover_extensions()
music = root / 'music'
music.mkdir()
source = music / 'example.wav'
with wave.open(str(source), 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
    w.writeframes(b'\x00\x00' * 8000 * 2)
source.with_suffix('.lrc').write_text('[00:00.00]Example lyric\n', encoding='utf-8')
token = 'x' * 32
with contextlib.redirect_stdout(io.StringIO()):
    app = backend.app.create_app(dict(TESTING=True, ADMIN_TOKEN=token,
        SECRET_KEY='z' * 64, SESSION_COOKIE_SECURE=False,
        DATA_DIR=str(root / 'data'), CONFIG_FILE=str(root / 'data/config.json')))
try:
    client = app.test_client()
    headers = {'Authorization': 'Bearer ' + token}
    def call(method, path, status=200, **kwargs):
        response = client.open(path, method=method, headers=headers, **kwargs)
        assert response.status_code == status, (method, path, response.status_code, response.get_data(as_text=True))
        return response
    assert client.get('/api/tracks').status_code == 401
    assert call('GET', '/api/extensions').json == []
    assert call('GET', '/api/extensions/manage').json == []
    assert call('GET', '/api/library/maintenance/people').json['total'] == 0
    assert call('GET', '/api/library/maintenance/albums').json['total'] == 0
    assert call('POST', '/api/tracks/unavailable/remove/preview', json={'ids':None}).json['orphan_albums'] == []
    assert call('GET', '/api/library/maintenance/cache').json['cover']['count'] == 0
    assert call('POST', '/api/library/maintenance/cache/clean', json={'categories':['cover']}).json['removed']['cover']['count'] == 0
    call('PUT', '/api/settings', json={'libraries':[{'name':'Test','path':str(music)}]})
    call('POST', '/api/scan', 202, json={})
    deadline = time.monotonic() + 15
    while True:
        status = call('GET', '/api/scan').json
        if not status['running']: break
        assert time.monotonic() < deadline, status
        time.sleep(.05)
    assert status['error_count'] == 0 and status['indexed'] == 1, status
    tracks = call('GET', '/api/tracks').json['items']
    assert len(tracks) == 1, tracks
    track = tracks[0]; tid = track['id']; aid = track['album_id']
    assert call('GET', '/api/tracks/' + tid).json['id'] == tid
    assert call('GET', '/api/albums').json['items'][0]['id'] == aid
    call('GET', '/api/search?q=example')
    call('GET', '/api/home')
    assert call('GET', '/api/lyrics/' + tid).json['lines'][0]['text'] == 'Example lyric'
    assert call('PUT', '/api/lyrics/' + tid + '/offset', json={'offset_ms':125}).json['offset_ms'] == 125
    assert call('GET', '/api/lyrics/' + tid).json['offset_ms'] == 125
    call('PUT', '/api/favorites/' + tid, json={'favorite':True})
    playlist = call('POST', '/api/playlists', 201, json={'name':'Test'}).json
    saved = call('POST', '/api/playlists/' + str(playlist['id']) + '/items', json={'track_ids':[tid]}).json
    assert saved['items'][0]['id'] == tid
    now = time.time()
    play_key = str(uuid.uuid4())
    assert call('POST', '/api/play-events', json={'track_id':tid,'session_id':play_key,
        'segments':[{'id':str(uuid.uuid4()),'start':now-2,'end':now,'seconds':2}]}).json['count'] == 0
    assert call('GET', '/api/home').json['summary']['seconds'] == 0
    assert call('POST', '/api/play-events', json={'track_id':tid,'session_id':play_key,
        'segments':[{'id':str(uuid.uuid4()),'start':now-15,'end':now,'seconds':15}]}).json['count'] == 1
    assert tid in call('GET', '/api/collection').json['favorites']
    call('GET', '/api/albums/' + aid + '/track-meta')
    assert call('PUT', '/api/albums/' + aid + '/meta', json={'meta':{'description':'Local metadata'},'sources':{'description':'custom'}}).json['meta']['description'] == 'Local metadata'
    prepared = call('POST', '/api/stream/prepare', json={'track_id':tid,'quality':'original'}).json
    assert prepared['mode'] == 'direct' and prepared['state'] == 'ready'
    response = client.get(prepared['url'], headers=dict(headers, Range='bytes=0-31'))
    assert response.status_code == 206 and response.data == source.read_bytes()[:32]
    response.close()
    download = call('GET', '/api/download/' + tid)
    assert download.data == source.read_bytes()
    download.close()
    # A missing music root is a resource failure, not a missing plugin.
    music.rename(root / 'disconnected')
    call('GET', '/api/stream/' + tid, 404)
    assert call('GET', '/api/lyrics/' + tid, 404).json['code'] == 'resource_unavailable'
    assert call('GET', '/api/tracks/' + tid).json['id'] == tid
    assert tid in call('GET', '/api/collection').json['favorites']
    assert call('GET', '/api/extensions').json == []
    assert not (root / 'data/extensions').exists()
    print('PLUGIN_FREE_HTTP_OK')
finally:
    app.extensions['streaming'].close()
'''

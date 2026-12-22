"""Activate and omit metadata declarations across process restarts."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from backend.library.service import Library
from backend.metadata import read, repository
from backend.metadata.contract import read_contract
from metadata.test_support import manager_for

ROOT = Path(__file__).resolve().parents[3]
VALUES = {
    'album': {'description': 'Saved introduction', 'release_date': '2014-03-01',
              'copyright': 'Rights', 'record_label': 'Label', 'genre': ['Rock'], 'release_type': 'EP'},
    'track': {'release_date': ['2012-04-01'], 'isrc': ['JPABC2512345'], 'copyright': ['Rights'],
              'composer': ['Composer'], 'lyricist': ['Lyricist'], 'arranger': ['Arranger'],
              'producer': ['Producer'], 'credits': {'Vocals': ['Voice']}, 'genre': ['Rock']},
}
CHILD = """
from pathlib import Path
from unittest.mock import patch
import json
import sys

base, scope, field = sys.argv[1:]
base = Path(base)
original = Path.read_text
def read_contract(self, *args, **kwargs):
    content = original(self, *args, **kwargs)
    if self.name == 'metadata.json' and self.parent.name == 'contracts':
        document = json.loads(content)
        if scope == 'all':
            document.update(album={}, track={})
        else:
            document[scope].pop(field)
        return json.dumps(document)
    return content

with patch.object(Path, 'read_text', read_contract):
    from backend.library.service import Library
    from backend.metadata import read, repository, query, lifecycle, track
    from backend.api.metadata import create_blueprint
    from backend.extensions.catalog.registry import validate
    from backend.extensions.online_metadata_manager.service import MetadataManager
    from backend.extensions.online_metadata_manager.source_policy import SOURCE_POLICY_PATH
    from flask import Flask

lib = Library(base/'data', base/'config.json')
app = Flask(__name__)
app.register_blueprint(create_blueprint(lib))
client = app.test_client()
fields = client.get('/api/metadata/fields').json
policy_path = base / 'source-policy.json'
policy_path.write_bytes(SOURCE_POLICY_PATH.read_bytes())
manager = MetadataManager(lib, policy_path=policy_path)
if scope == 'all' or (scope == 'album' and field == 'release_date'):
    from backend.extensions.album_organizer.service import AlbumOrganizer
    from backend.extensions.catalog import mora
    organizer = AlbumOrganizer(lib)
    assert 'release_date' not in organizer.metadata.registry.get('mora')['mapping']['album']
    data = {'title':'Album','artistName':'Artist','dispStartDate':'2022/05/06','trackList':[{'title':'T'}]}
    params = {'provider':'mora','url':'https://mora.jp/package/43000188/AICL04124B00Z/'}
    with patch.object(organizer,'metadata_context',return_value={'trackRows':[]}), patch.object(mora,'metadata',return_value=(data,'moraCallback('+json.dumps(data)+');')):
        result = organizer.fetch_metadata(params)
        assert result['date'] == '2022-05-06' and 'meta' not in result
if scope != 'all':
    assert field not in [row['key'] for row in fields[scope]], fields
    from backend.library.discovery.browse import Dimension, available
    assert not available(Dimension(field, field, 'Music', f'{scope}.saved.{field}'))
    provider_file = manager.metadata.registry.path/'apple.json'
    provider = json.loads(provider_file.read_text())
    provider['mapping'][scope][field] = {'handler': 'invalid.removed.field'}
    assert field not in validate(provider)['mapping'][scope]
    assert field not in manager.get_settings({})['profile'][scope]
    profile = manager.get_settings({})['profile']
    old = json.loads(manager.policy_path.read_text())[scope][field]
    manager.save_settings({'profile': profile})
    assert json.loads(manager.policy_path.read_text())[scope][field] == old
    with lib.database.connect() as c:
        assert not c.execute(f'SELECT * FROM ({query.saved_field(scope, field)})').fetchall()
    selected = {'album': [], 'track': []}
    selected[scope] = [field]
    plan = manager.fill_preview({'albumId':'a','fields':selected})
    assert not plan['writes'] and not plan['skipped'], plan
    public = lib.tracks.tracks(album='a')
    detail = lib.tracks.track('t', True)
    projected = public['album_meta'] if scope == 'album' else detail['track_meta']
    assert field not in projected['meta'] and field not in projected['sources']
    if scope == 'track':
        assert field not in [row['key'] for row in detail['metadata_info']]
        assert field not in client.get('/api/albums/a/track-meta').json[0]['saved_track_meta']['meta']
    browse_fields = {d['id'] for d in lib.discovery.browse_fields()['fields']}
    if scope == 'track' and field == 'credits':
        assert not {'lyrics','vocals'} & browse_fields
        assert lib.discovery.browse_values('vocals') == []
    if scope == 'album' and field in ('release_type', 'record_label'):
        assert field not in browse_fields
        assert lib.discovery.browse_values(field) == []
    if field == 'genre':
        assert {row['id'] for row in lib.discovery.genres() if row[scope+'s']} == {'pop'}
    if scope == 'album' and field == 'release_date':
        assert [r['value'] for r in lib.discovery.browse_values('release_year')] == ['2000']
    # Existing drafts may name an absent field, but may never apply or remove it.
    payload = {'meta': {'description':'Edited'},'sources':{'description':'custom'},'remove':[]}
    if scope == 'album':
        payload['remove'] = [field]
    else:
        payload['track_changes'] = [{'id':'t','meta':{'credits':{'Mix':['Edited']}},
                                     'sources':{'credits':'custom'},'remove':[field]}]
    assert client.put('/api/albums/a/meta', json=payload).status_code == 200
else:
    assert fields['album'] == fields['track'] == []
    assert manager.get_settings({})['profile'] == {'album':{},'track':{}}
    assert not client.get('/api/albums/a/track-meta').json[0]['track_meta']['meta']
    assert manager.fill_preview({'albumId':'a'})['writes'] == []
# The old scoped PUT must also respect hidden values, including rows with only hidden values.
assert client.put('/api/albums/a/meta',json={'meta':{},'sources':{},'clear_tracks':True}).status_code == 200
if scope != 'all':
    target = 'genre' if scope == 'track' and field == 'isrc' else 'isrc'
    profile = manager.get_settings({})['profile']
    profile['track'][target] = ['tag']
    manager.save_settings({'profile': profile})
    selected = {'album': [], 'track': [target]}
    selected[scope].append(field)
    params = {'albumId': 'a', 'fields': selected}
    plan = manager.fill_preview(params)
    assert [write['field'] for write in plan['writes']] == [target]
    assert manager.fill_apply(dict(params, signature=plan['signature']))['counts']['track'] == 1
    assert client.put('/api/albums/a/meta',json={'meta':{},'sources':{},'clear_tracks':True}).status_code == 200
with lib.database.connect() as c:
    if scope == 'all':
        assert lifecycle.track_protected_ids(c, ['t']) == {'t'}
        assert lifecycle.protect_album(c, 'a')
        repository.upsert_track(c, 'conflict', {'meta': {'release_date': ['1990-01-01']},
                                                'sources': {'release_date': 'custom'}})
        try:
            track.transfer(c,'t','conflict','source')
        except ValueError:
            pass
        else:
            raise AssertionError('A choice must not overwrite a hidden field')
        assert repository.saved(c,'t')['meta']['release_date'] == ['2012-04-01']
        assert repository.saved(c,'conflict')['meta']['release_date'] == ['1990-01-01']
        track.transfer(c,'t','another')
        assert repository.saved(c,'another')['meta']
        assert not repository.saved(c,'t')['meta']
    else:
        assert (lifecycle.protect_album(c,'a') if scope == 'album' else lifecycle.track_protected_ids(c,['t']))
"""


class FieldContractTests(unittest.TestCase):
    def fixture(self, base):
        lib = Library(base/'data', base/'config.json')
        with lib.database.connect() as c:
            c.execute("INSERT INTO library(id,name,path,enabled,position) VALUES('on','On','/on',1,0)")
            c.execute("""INSERT INTO tracks(id,album_id,library_id,rel,title,artist,album,albumartist,codec,tags,available)
                         VALUES('t','a','on','t.flac','Title','Artist','Album','Artist','FLAC',?,1)""",
                      (json.dumps([['YEAR', '2000'], ['GENRE', 'Pop'], ['COMPOSER', 'Tag'], ['ISRC', 'USABC2512345']]),))
            changed = lambda scope: {key: 'saved-source' for key in VALUES[scope]}
            repository.upsert_album(c, 'a', VALUES['album'], changed('album'), {})
            repository.upsert_track(c, 't', {'meta': VALUES['track'], 'sources': changed('track')})
        return lib

    def check_restart(self, path, scope, field):
        result = subprocess.run([sys.executable, '-B', '-c', CHILD, path, scope, field],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_contract_rejects_comments_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            contract = Path(tmp) / 'metadata.json'
            for content in ('// Comment\n{"album":{},"track":{}}',
                            '{"album":{},"track":{},"track":{}}',
                            '{"album":{"name":{"label":"A","type":"text","publish":false}},"track":{}}',
                            '{"album":{"name":{"label":"A","type":"text","tag":"fallback"}},"track":{}}'):
                with self.subTest(content=content):
                    contract.write_text(content, encoding='utf-8')
                    with self.assertRaises(ValueError):
                        read_contract(contract)

    def test_each_field_is_omitted_without_erasing_value_or_source(self):
        for scope, fields in VALUES.items():
            for key in fields:
                with self.subTest(scope=scope, key=key), tempfile.TemporaryDirectory() as tmp:
                    lib = self.fixture(Path(tmp))
                    self.assertTrue(lib.discovery.genres())
                    self.check_restart(tmp, scope, key)
                    with lib.database.connect() as c:
                        restored = read.album(c, 'a') if scope == 'album' else read.track(c, 't')
                        self.assertEqual(restored, {'meta': {key: VALUES[scope][key]},
                                                    'sources': {key: 'saved-source'}})

    def test_declared_creators_share_edit_display_and_fill_fields(self):
        from backend.extensions.online_metadata_manager.service import MetadataManager
        from backend.library.discovery.browse import Dimension, available
        from backend.metadata.album import save_meta
        from backend.metadata.contract import catalog

        with tempfile.TemporaryDirectory() as tmp:
            lib = self.fixture(Path(tmp))
            manager = manager_for(lib)
            creators = ['composer', 'lyricist', 'arranger', 'producer']
            fields = catalog()
            self.assertEqual([f['key'] for f in fields['track']], list(VALUES['track']))
            self.assertEqual(set(fields), {'album', 'track', 'releaseTypes', 'releaseTypeOptions'})
            with lib.database.connect() as c:
                c.execute("UPDATE tracks SET tags=? WHERE id='t'",
                          (json.dumps([['COMPOSER', 'Tag C'], ['LYRICIST', 'Tag L'],
                                       ['ARRANGER', 'Tag A'], ['PRODUCER', 'Tag P'], ['GENRE', 'Tag G']]),))
            before = lib.tracks.track('t', True)
            self.assertEqual(before['credits']['composer'], ['Tag C'])
            self.assertEqual([row['key'] for row in before['metadata_info']], list(VALUES['track']))
            self.assertEqual([row['label'] for row in before['metadata_info']], [f['label'] for f in fields['track']])
            self.assertEqual({row['name'] for row in lib.artist_queries.facets('composer')}, {'Tag C'})
            for key in creators:
                self.assertEqual(before['track_meta']['meta'][key], VALUES['track'][key])
                self.assertTrue(available(Dimension(key, key, 'Music', 'track', key)))
                self.assertIn('mora', manager.providers({'field': key}))

            save_meta(lib, 'a', {}, {}, [{'id': 't', 'meta': {'composer': ['Edited']},
                                          'sources': {'composer': 'custom'}, 'remove': ['lyricist']}], remove=[])
            edited = lib.tracks.track('t', True)['track_meta']
            self.assertEqual(edited['meta']['composer'], ['Edited'])
            self.assertNotIn('lyricist', edited['meta'])
            save_meta(lib, 'a', {}, {}, clear_tracks=True, remove=[])
            with lib.database.connect() as c:
                self.assertEqual(repository.saved(c, 't'), {'meta': {}, 'sources': {}})

            self.assertNotIn('tag', manager.providers({'field': 'track_genre'}))
            self.assertNotIn('genre', lib.tracks.track('t', True)['track_meta']['meta'])
            profile = {'album': {key: [] for key in manager.policy()['album']},
                       'track': {key: ['tag'] if key in creators + ['genre'] else [] for key in manager.policy()['track']}}
            manager.save_settings({'profile': profile})
            self.assertIn('tag', manager.providers({'field': 'track_genre'}))
            self.assertEqual(set(manager.batch_metadata({'albumId': 'a', 'scope': 'track'})['results']), set(creators + ['track_genre']))
            params = {'albumId': 'a', 'fields': {'album': [], 'track': creators + ['genre']}}
            plan = manager.fill_preview(params)
            self.assertEqual([w['field'] for w in plan['writes']], creators + ['genre'])
            expected = {'composer': ['Tag C'], 'lyricist': ['Tag L'], 'arranger': ['Tag A'],
                        'producer': ['Tag P'], 'genre': ['Tag G']}
            self.assertEqual({w['field']: w['value'] for w in plan['writes']}, expected)
            self.assertEqual(manager.fill_apply(dict(params, signature=plan['signature']))['counts']['track'], 5)
            self.assertEqual(lib.tracks.track('t', True)['track_meta']['meta'], expected)

    def test_empty_scopes_and_hidden_track_relocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = self.fixture(Path(tmp))
            self.check_restart(tmp, 'all', '')
            with lib.database.connect() as c:
                self.assertEqual(read.album(c, 'a')['meta'], VALUES['album'])
                self.assertEqual(repository.saved(c, 'another')['meta'], VALUES['track'])

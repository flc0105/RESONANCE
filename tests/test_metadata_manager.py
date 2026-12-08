import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.library import Library
from backend.album_meta import save_meta, get_meta, identifiers_for, relocate_meta
from backend.extensions.metadata_manager.service import MetadataManager, DEFAULT_PROFILE
from backend.metadata_cache import MetadataCache


class MetadataManagerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)/'data'
        self.lib = Library(self.data, self.data/'config.json')
        with self.lib.db() as c:
            self.lib.index_track(c, dict(id='t', root='r', rel='t.flac', album_id='a', artist='A', albumartist='A', album='Album', title='T', disc=1, track=1, available=1, duration=1, tags='[]', search='T'))
        self.svc = MetadataManager(self.lib)

    def test_profile_is_server_owned_persisted_and_validated(self):
        info = self.svc.get_settings({})
        self.assertEqual(info['profile'], DEFAULT_PROFILE)
        self.assertEqual(self.svc.metadata_context({'albumId':'a','field':'composer'})['providers'], ['mora'])
        with patch.object(self.svc.metadata, 'candidate') as candidate:
            with self.assertRaisesRegex(ValueError, '获取规范'):
                self.svc.fetch_metadata({'albumId':'a','field':'composer','provider':'apple','url':'123'})
            candidate.assert_not_called()
        profile = info['profile']; profile['album']['release_date'] = ['qobuz','mora']
        self.svc.save_settings({'profile':profile})
        self.assertEqual(MetadataManager(self.lib).get_settings({})['profile']['album']['release_date'], ['qobuz','mora'])
        for scope, key, invalid in [('track','composer',['apple']),('track','composer',['mora','qobuz']),('track','lyricist',['apple']),('track','genre',['qobuz']),('album','copyright',['mora']),('album','genre',['apple','qobuz'])]:
            profile = self.svc.get_settings({})['profile']; profile[scope][key] = invalid
            with self.assertRaises(ValueError): self.svc.save_settings({'profile':profile})
        for invalid in ([], ['mora','mora'], ['unknown'], [None], [{}]):
            profile = self.svc.get_settings({})['profile']; profile['album']['description'] = invalid
            with self.assertRaises(ValueError): self.svc.save_settings({'profile':profile})
        # A saved preference cannot override fixed policy after upgrading.
        profile = self.svc.get_settings({})['profile']; profile['track']['composer'] = ['qobuz','mora']
        self.svc.settings_path.write_text(json.dumps(profile))
        self.assertEqual(self.svc.get_settings({})['profile']['track']['composer'], ['mora'])
        self.assertEqual(self.svc.get_settings({})['profile']['album']['release_date'], ['qobuz','mora'])
        self.assertEqual(self.svc.metadata_context({'albumId':'a','field':'identifiers'})['providers'], ['apple','mora','qobuz'])

    def test_identifiers_only_and_cache_independence(self):
        save_meta(self.lib, 'a', {}, {}, links={'apple':'123','mora':'https://mora.jp/package/123/CAT/'})
        with self.lib.db() as c:
            self.assertEqual(identifiers_for(c,'a'), {'apple':{'id':'123','storefront':'jp'},'mora':{'url':'https://mora.jp/package/123/CAT/'}})
            self.assertEqual(get_meta(c,'a'), {'meta':{},'sources':{}})
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='album_metadata_links'").fetchone())
        payload = {'data':[{'id':'123','type':'albums','attributes':{'url':'https://music.apple.com/jp/album/a/123','name':'Album','artistName':'A','trackCount':1,'copyright':'℗ Label'},'relationships':{'tracks':{'data':[{'id':'1','type':'songs','attributes':{'name':'T'}}]}}}]}
        params = {'albumId':'a','field':'copyright','provider':'apple','url':self.svc.metadata_context({'albumId':'a','field':'copyright'})['links']['apple']}
        with patch.object(self.svc.metadata.apple.client,'catalog',return_value=payload) as network:
            self.assertEqual(self.svc.fetch_metadata(params)['cacheOrigin'],'online')
            self.assertEqual(self.svc.fetch_metadata(params)['cacheOrigin'],'cache')
            network.assert_called_once()
            with self.lib.db() as c:c.execute('DELETE FROM metadata_cache')
            self.assertEqual(self.svc.fetch_metadata(params)['cacheOrigin'],'online')
            self.assertEqual(network.call_count,2)
        save_meta(self.lib,'a',{'copyright':'℗ Label'},{'copyright':'apple'},links={'apple':None})
        with self.lib.db() as c:
            self.assertEqual(identifiers_for(c,'a'),{'mora':{'url':'https://mora.jp/package/123/CAT/'}})
            self.assertEqual(get_meta(c,'a')['sources'],{'copyright':'apple'})
        save_meta(self.lib,'a',{}, {})
        with self.lib.db() as c:
            c.execute("UPDATE tracks SET album_id='b' WHERE id='t'")
            relocate_meta(c,{'a':{'b'}})
            self.assertEqual(identifiers_for(c,'a'),{})
            self.assertEqual(identifiers_for(c,'b'),{'mora':{'url':'https://mora.jp/package/123/CAT/'}})
        save_meta(self.lib,'b',{}, {},links={'mora':None})
        with self.lib.db() as c:self.assertEqual(c.execute('SELECT count(*) FROM album_meta').fetchone()[0],0)

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.library import Library
from backend.album_meta import save_meta, relocate_meta, links_for
from backend.extensions.metadata_manager.service import MetadataManager

MORA_URL = 'https://mora.jp/package/43000074/TCJPR0000393903/'
APPLE_URL = 'https://music.apple.com/jp/album/test/123'


def apple_raw():
    return json.dumps({'data':[{'id':'123','type':'albums','attributes':{'url':APPLE_URL,'name':'Album','artistName':'Artist','trackCount':1,'copyright':'℗ 2025 Label'},'relationships':{'tracks':{'data':[{'id':'321','type':'songs','attributes':{'name':'Song','composerName':'鎖那 & 岸田勇気','discNumber':1,'trackNumber':1,'durationInMillis':100000}}]}}}]},ensure_ascii=False).encode()



class MetadataAssociationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.data=Path(temp.name)/'data'
        self.lib=Library(self.data,self.data/'config.json')
        with self.lib.db() as c:
            self.lib.index_track(c,dict(id='song',root='root',rel='song.flac',album_id='local',artist='Artist',albumartist='Artist',album='Album',title='Song',disc=1,track=1,available=1,duration=100,tags='[]',search='Song'))

    def test_links_are_confirmed_atomic_reused_after_restart_and_relocated(self):
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        raw=apple_raw()
        params={'albumId':'local','provider':'apple','url':APPLE_URL,'field':'copyright'}
        with patch.object(svc.metadata.apple.client,'catalog',return_value=json.loads(raw)) as network:
            candidate=svc.fetch_metadata(params);network.assert_called_once()
        self.assertEqual(svc.metadata_context(params)['links'],{})
        save_meta(self.lib,'local',candidate['meta'],{'copyright':'apple'},links={'apple':candidate['url'],'mora':MORA_URL+'?test=1'})
        self.lib=Library(self.data,self.data/'config.json');svc2=MetadataManager(self.lib);self.addCleanup(svc2.close)
        links=svc2.metadata_context(params)['links'];self.assertEqual(links,{'apple':'123','mora':MORA_URL})
        with patch.object(svc2.metadata.apple.client,'catalog',side_effect=AssertionError('network forbidden')):
            again=svc2.fetch_metadata(dict(params,url=links['apple']))
            self.assertEqual(again['cacheOrigin'],'cache');self.assertEqual(again['meta']['copyright'],'℗ 2025 Label')
        with self.assertRaises(ValueError):save_meta(self.lib,'local',{}, {},links={'apple':'456','mora':'https://evil.test/package/a/b/'})
        with self.lib.db() as c:self.assertEqual(links_for(c,'local'),links)
        save_meta(self.lib,'local',{}, {}) # clear metadata but not links
        with self.lib.db() as c:
            c.execute("UPDATE tracks SET album_id='new' WHERE id='song'");relocate_meta(c,{'local':{'new'}})
            self.assertEqual(links_for(c,'local'),{});self.assertEqual(links_for(c,'new'),links)

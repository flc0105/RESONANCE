import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack

from backend.library import Library
from backend.album_meta import save_identifiers
from backend.extensions.catalog.identifiers import cache_key, normalize_links
from backend.extensions.catalog.ototoy import BASE, MARKER
from backend.extensions.metadata_manager.service import MetadataManager
from backend.extensions.catalog.contracts import MetadataAction
from backend.sources import MORA_ISRC
from test_track_meta import local, apple_response, apple_song
from test_qobuz_metadata import response, AID, CFG


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.lib = Library(base/'data', base/'config.json')
        self.svc = MetadataManager(self.lib)
        self.cache = self.svc.metadata.cache
        self.mora = 'https://mora.jp/package/123/CAT/'
        self.ototoy = '12345'
        with self.lib.db() as c:
            self.lib.index_track(c, dict(local('a','A',1,[(MORA_ISRC,'JPABC2512345'),('UPC','0190295517267')]), bits=24, rate=96000, channels=2))
            self.lib.index_track(c, dict(local('b','B',2), bits=16, rate=44100, channels=2))
            self.lib.index_track(c, local('c','C',1,album='unlinked'))
        self.link({'apple':'123','mora':self.mora,'qobuz':AID,'ototoy':self.ototoy})
        self.apple = apple_response([apple_song('1','A',1,isrc='USABC2512345',releaseDate='2021-01-01'),apple_song('2','B',2,isrc='JPABC2512346')])
        self.apple['data'][0]['attributes'].update(upc='190295517267',releaseDate='2022-01-01',audioTraits=['hi-res-lossless'])
        self.mora_data = {'title':'Album','artistName':'Artist','packageId':'CAT','dispStartDate':'2022/01/02 00:00:00','trackList':[
            dict(materialNo=1,title='A',trackNo=1,duration=100,mediaFormatNo=12,bitPerSample='24',samplingFreq=96000,channelConf='2'),
            dict(materialNo=2,title='B',trackNo=2,duration=100,mediaFormatNo=10,samplingFreq=44100,channelConf='2')]}
        self.qdata,_,self.ctx = response()
        self.qdata.update(upc='0190295517267',release_date_original='2022-01-01',tracks_count=2,maximum_bit_depth=24,maximum_sampling_rate=96)
        self.qdata['tracks']={'total':2,'items':[
            dict(id=1,title='A',track_number=1,media_number=1,duration=100,isrc='JPABC2512345',maximum_bit_depth=24,maximum_sampling_rate=96,maximum_channel_count=2),
            dict(id=2,title='B',track_number=2,media_number=1,duration=100,isrc='JPABC2512346',maximum_bit_depth=16,maximum_sampling_rate=44.1,maximum_channel_count=2)]}
        self.svc.metadata.adapter('qobuz').connection.save_settings(CFG)
        self.odata={'album':{'og:url':f'{BASE}/_/default/p/{self.ototoy}', 'og:title':'Album / Artist on OTOTOY Music Store','og:description':MARKER+' description'},
                    'track_response':{'result':'OK','count':2,'tracks':[
                        dict(pcode=self.ototoy,code=str(i),title=t,ptitle='Album',aname='Artist',track_num=str(i),duration=100,bit_depth=b,freq=r)
                        for i,t,b,r in [(1,'A',24,96000),(2,'B',16,44100)]]}}
        self.save()
        stack=ExitStack(); self.addCleanup(stack.close)
        self.network=[stack.enter_context(patch(target,side_effect=AssertionError('network forbidden'))) for target in ('backend.extensions.catalog.mora.metadata','backend.extensions.catalog.qobuz.Client','backend.extensions.catalog.ototoy.read_album')]
        self.network.append(stack.enter_context(patch.object(self.svc.metadata.adapter('apple').client,'catalog',side_effect=AssertionError('network forbidden'))))

    def link(self, refs):
        save_identifiers(self.lib,'album',normalize_links(refs,self.svc.metadata.registry))

    def save(self):
        self.cache.save(*cache_key('apple','123'),json.dumps(self.apple))
        self.cache.save(*cache_key('mora',self.mora),'moraCallback('+json.dumps(self.mora_data)+');')
        raw=json.dumps(self.qdata).encode(); self.ctx['catalog_sha256']=hashlib.sha256(raw).hexdigest()
        self.svc.metadata.adapter('qobuz').cache.save(CFG,AID,raw,self.ctx)
        self.cache.save(*cache_key('ototoy',self.ototoy),json.dumps(self.odata))

    def snapshot(self):
        with self.lib.db() as c:
            return [list(map(tuple,c.execute('SELECT * FROM '+t+' ORDER BY 1,2'))) for t in ('tracks','album_meta','track_meta','metadata_cache')]

    def audit(self, aid='album'):
        before=self.snapshot()
        result=self.svc.actions[MetadataAction.AUDIT]({'albumId':aid})
        self.assertEqual(before,self.snapshot())
        for net in self.network: net.assert_not_called()
        return result

    def test_all_evidence_and_independent_pairing(self):
        a=self.audit(); d=a['dimensions']
        self.assertEqual(set(d),{'audio','upc','isrc','tracks','date'})
        self.assertEqual({p:s['status'] for p,s in a['sources'].items()},{p:'cached' for p in ('apple','mora','qobuz','ototoy')})
        self.assertEqual(d['audio']['counts'],{'same':1,'different':1})
        self.assertEqual(d['audio']['items'][1]['differences'],[{'provider':'mora','field':'codec'}])
        self.assertEqual(d['audio']['items'][1]['values']['qobuz']['rate'],44100)
        self.assertEqual(d['isrc']['counts'],{'different':1,'same':1})
        self.assertEqual(d['isrc']['items'][0]['values']['local'],'JPABC2512345')
        self.assertEqual(d['isrc']['items'][0]['values']['apple'],'USABC2512345')
        self.assertIsNone(d['isrc']['items'][1]['values']['local'])
        self.assertEqual(d['upc']['status'],'same')
        self.assertEqual(d['upc']['items'][0]['values']['apple'],'190295517267')
        self.assertEqual(d['upc']['items'][0]['values']['local'],'0190295517267')
        self.assertEqual(d['tracks']['status'],'same')
        self.assertEqual(d['tracks']['items'][0]['correspondence']['ototoy'],{'total':2,'matched':2,'kind':'complete'})
        self.assertEqual(d['date']['status'],'different')
        self.assertEqual(d['date']['items'][0]['values'],{'apple':'2022-01-01','mora':'2022-01-02','qobuz':'2022-01-01'})

    def test_missing_and_count_difference_not_agreement(self):
        self.mora_data['trackList'].pop(); self.save()
        count=self.audit()['dimensions']['tracks']
        self.assertEqual(count['status'],'different')
        self.assertTrue(count['items'][0]['editionDifference'])
        self.assertEqual(count['items'][0]['correspondence']['mora']['kind'],'extra')
        self.assertEqual(self.audit()['dimensions']['audio']['items'][1]['status'],'partial')
        self.link({'apple':None,'mora':None,'ototoy':None})
        a=self.audit(); self.assertEqual(a['dimensions']['isrc']['items'][1]['status'],'insufficient')
        self.assertEqual(a['dimensions']['date']['status'],'insufficient')
        self.assertEqual(self.audit('unlinked')['dimensions']['audio']['status'],'insufficient')
        self.svc.metadata.adapter('qobuz').connection.save_settings({'token':'changed'})
        self.assertEqual(self.audit()['sources']['qobuz']['status'],'missing')
        self.assertEqual(self.audit()['dimensions']['tracks']['status'],'insufficient')

    def test_unsupported_and_missing_fields(self):
        self.link({'mora':None,'qobuz':None,'ototoy':None})
        d=self.audit()['dimensions']
        self.assertEqual(d['audio']['status'],'na') # Apple audioTraits never becomes a sample rate.
        self.assertEqual(d['isrc']['counts'],{'different':1,'insufficient':1})
        self.apple['data'][0]['attributes']['upc']='123456789013'; self.save()
        self.assertEqual(self.audit()['dimensions']['upc']['status'],'insufficient')

    def test_same_count_unmatched_is_partial(self):
        self.qdata['tracks']['items'][1]['duration']=200; self.save()
        d=self.audit()['dimensions']
        self.assertEqual(d['tracks']['status'],'partial')
        self.assertEqual(d['tracks']['items'][0]['correspondence']['qobuz'],{'total':2,'matched':1,'kind':'unmatched'})
        self.assertEqual(d['isrc']['items'][1]['status'],'insufficient')


if __name__ == '__main__':
    unittest.main()

"""Apple/Qobuz optional product details, recording evidence and native identity."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.extensions.catalog.apple import AppleMetadata, match_title
from backend.extensions.catalog.qobuz import audio_spec
from backend.extensions.catalog.metadata import OnlineMetadata
from backend.extensions.catalog.registry import registry_for, ProviderRegistry, PROVIDERS
from metadata.test_support import project_for_tests
from backend.extensions.catalog.release_match import product_match
from backend.library.service import Library
from backend.library.sources import MORA_ISRC, qobuz_tag_id
from metadata.test_qobuz_metadata import CFG, AID, URL

ISRC1 = 'JPABC2300001'
ISRC2 = 'JPABC2300002'
AURL = 'https://music.apple.com/jp/album/test/123'


def local_track(n, *, tags=None, source='mora', bits=24, rate=96000):
    return dict(id='local'+str(n), title='Song '+str(n), disc=1, track=n, duration=100,
                source=source, codec='FLAC', bits=bits, rate=rate, channels=2,
                tags=json.dumps(tags if tags is not None else [[MORA_ISRC, (ISRC1, ISRC2)[n-1]]]))


def context(*rows):
    return dict(album='Album', artist='Artist', trackRows=list(rows))


def apple():
    return {'data':[{'id':'123','type':'albums','attributes':{'name':'Album - EP','artistName':'Artist','url':AURL,
        'trackCount':2,'upc':'0123456789012','audioTraits':['lossy-stereo','lossless','hi-res-lossless','atmos','spatial']},
        'relationships':{'tracks':{'data':[{'id':str(n),'type':'songs','attributes':{'name':'Song '+str(n),
        'discNumber':1,'trackNumber':n,'durationInMillis':100000,'isrc':isrc}}
        for n,isrc in ((2,ISRC2),(1,ISRC1))]}}}]}


def qobuz():
    return dict(id=AID, title='Album', artist={'name':'Artist'}, tracks_count=2,
                upc='0012345678901', maximum_bit_depth=24, maximum_sampling_rate=96,
                tracks={'total':2,'items':[dict(id=n,title='Song '+str(n),media_number=1,track_number=n,
                     duration=100,isrc=isrc,maximum_bit_depth=24,maximum_sampling_rate=rate,maximum_channel_count=2)
                    for n,isrc,rate in ((2,ISRC2,48),(1,ISRC1,96))]})


def apple_result(data):
    return AppleMetadata.summarize('123',data,json.dumps(data))


def qobuz_result(data):
    from backend.extensions.catalog.qobuz import summary_details
    return dict(title=data['title'],artist=data['artist']['name'],tracks=len(data['tracks']['items']),
                catalogs=[AID],raw=json.dumps(data),**summary_details(data))


class ProductDetailsTests(unittest.TestCase):
    def setUp(self):
        self.registry=registry_for(); self.registry.reload()
        self.apple_cfg=self.registry.get('apple')
        self.qobuz_cfg=self.registry.get('qobuz')

    def test_apple_traits_upc_and_first_position(self):
        d=apple();r=apple_result(d)
        self.assertEqual(r['audioQuality'],['Hi-Res Lossless','Dolby Atmos'])
        self.assertEqual(r['upc'],'0123456789012')
        self.assertEqual(r['firstIsrc'],ISRC1)  # reversed response order
        self.assertNotIn('bits',r);self.assertNotIn('rate',r)
        a=d['data'][0]['attributes'];a['audioTraits']=['lossy-stereo']
        self.assertEqual(apple_result(d)['audioQuality'],['AAC'])
        a['audioTraits']=['spatial','unknown'];a.pop('upc')
        d['data'][0]['relationships']['tracks']['data'][1]['attributes'].pop('isrc')
        r=apple_result(d)
        for key in ('audioQuality','upc','firstIsrc'): self.assertNotIn(key,r)

    def test_qobuz_summary_max_and_track_audio(self):
        d=qobuz();r=qobuz_result(d)
        self.assertEqual((r['codec'],r['bits'],r['rate'],r['upc'],r['firstIsrc']),('FLAC',24,96000,'0012345678901',ISRC1))
        self.assertEqual(audio_spec({'maximum_sampling_rate':44.1})['rate'],44100)
        self.assertEqual(audio_spec({'maximum_sampling_rate':88.2})['rate'],88200)
        self.assertEqual(audio_spec({'maximum_sampling_rate':'NaN'}),{})
        local=context(local_track(1),local_track(2,rate=48000))
        self.assertEqual(product_match(self.qobuz_cfg,r,local,audio_spec=audio_spec),'best_guess')
        self.assertIsNone(product_match(self.qobuz_cfg,r,context(local_track(1),local_track(2)),audio_spec=audio_spec))

    def test_apple_isrc_guess_rejects_conflicts_partial_and_weak_evidence(self):
        r=apple_result(apple());local=context(local_track(1),local_track(2))
        def match(l):return product_match(self.apple_cfg,r,l,title_key=match_title)
        self.assertEqual(match(local),'best_guess')
        self.assertIsNone(match(context(local_track(1),local_track(2,tags=[['ISRC','USABC2300002']]))))
        self.assertIsNone(match(context(local_track(2))))
        self.assertIsNone(match(context(local_track(1,tags=[]),local_track(2,tags=[]))))
        # First ISRC alone is not sufficient if remaining title/duration evidence conflicts.
        bad=local_track(2,tags=[]);bad['title']='Different'
        self.assertIsNone(match(context(local_track(1),bad)))
        good=local_track(2,tags=[])
        self.assertEqual(match(context(local_track(1),good)),'best_guess')
        self.assertIsNone(match(context(local_track(1),dict(local_track(2),track=1))))
        self.assertIsNone(match(context(local_track(1),dict(local_track(2),duration=110))))

    def test_apple_matching_survives_omitted_external_isrc_mapping(self):
        cfg = copy.deepcopy(self.apple_cfg)
        cfg['mapping']['track'].pop('isrc')
        product = apple_result(apple())
        native = local_track(2, tags=[['ALBUMID', '123'], ['TRACKID', '2']], source='Apple Music JP')
        self.assertEqual(product_match(cfg, product, context(native), title_key=match_title), 'exact')
        self.assertEqual(product_match(cfg, product, context(local_track(1), local_track(2)), title_key=match_title),
                         'best_guess')

    def test_native_identity_partial_and_edited_title(self):
        row=local_track(2,tags=[['ALBUMID','123'],['TRACKID','2']],source='Apple Music JP')
        row['title']='Edited'
        self.assertEqual(product_match(self.apple_cfg,apple_result(apple()),context(row),title_key=match_title),'exact')
        row=local_track(2,tags=[['ALBUMID',AID],['TRACKID','2'],['COMMENT',URL]],source='Qobuz',rate=48000)
        row['title']='Edited'
        r=qobuz_result(qobuz())
        self.assertEqual(product_match(self.qobuz_cfg,r,context(row),audio_spec=audio_spec),'exact')
        self.assertIsNone(product_match(self.qobuz_cfg,r,context(dict(row,rate=96000)),audio_spec=audio_spec))
        self.assertIsNone(product_match(self.qobuz_cfg,r,context(row,dict(row,id='duplicate')),audio_spec=audio_spec))
        bad=dict(row,tags=json.dumps([['ALBUMID','other'],['TRACKID','2'],['COMMENT',URL]]))
        self.assertIsNone(product_match(self.qobuz_cfg,r,context(bad),audio_spec=audio_spec))
        self.assertEqual(qobuz_tag_id({'comment':[URL],'albumid':[AID]}),AID)
        self.assertIsNone(qobuz_tag_id({'comment':[URL],'albumid':['other']}))
        self.assertIsNone(qobuz_tag_id({'albumid':[AID]}))

    def test_search_uses_only_returned_evidence_and_ties_unmarked(self):
        svc=OnlineMetadata();a=apple()['data'][0];local=context(local_track(1),local_track(2))
        with patch.object(svc.adapter('apple').client,'catalog',return_value={'results':{'albums':{'data':[a]}}}) as call:
            result=svc.search({'provider':'apple','keyword':'Album'},local)[0]
            self.assertEqual(result['match'],'best_guess');self.assertEqual(result['firstIsrc'],ISRC1)
            call.assert_called_once()
        b=copy.deepcopy(a);b['id']='456';b['attributes']['url']='https://music.apple.com/jp/album/456'
        with patch.object(svc.adapter('apple').client,'catalog',return_value={'results':{'albums':{'data':[a,b]}}}) as call:
            self.assertTrue(all('match' not in h for h in svc.search({'provider':'apple','keyword':'Album'},local)))
            call.assert_called_once()
        a.pop('relationships')
        with patch.object(svc.adapter('apple').client,'catalog',return_value={'results':{'albums':{'data':[a]}}}) as call:
            result=svc.search({'provider':'apple','keyword':'Album'},local)[0]
            self.assertIn('upc',result);self.assertNotIn('firstIsrc',result);self.assertEqual(result['match'],'best_guess')
            call.assert_called_once()
        with tempfile.TemporaryDirectory() as directory:
            svc=OnlineMetadata(Path(directory));adapter=svc.adapter('qobuz');adapter.connection.save_settings(CFG)
            d=qobuz();local=context(local_track(1),local_track(2,rate=48000))
            with patch('backend.extensions.catalog.qobuz.Client') as factory:
                client=factory.return_value.__enter__.return_value
                client.search.return_value=[d]
                hit=svc.search({'provider':'qobuz','keyword':'Album'},local)[0]
                self.assertEqual(hit['match'],'best_guess')
                d.pop('tracks');hit=svc.search({'provider':'qobuz','keyword':'Album'},local)[0]
                self.assertNotIn('firstIsrc',hit);self.assertEqual(hit['match'],'best_guess');self.assertEqual(hit['rate'],96000)
                client.catalog.assert_not_called();self.assertEqual(client.search.call_count,2)

    def test_summary_guesses_ties_and_known_partial_conflicts(self):
        svc=OnlineMetadata();a=apple()['data'][0];local=context(local_track(1),local_track(2))
        def search(items):
            with patch.object(svc.adapter('apple').client,'catalog',return_value={'results':{'albums':{'data':items}}}) as call:
                hits=svc.search({'provider':'apple','keyword':'Album'},local)
                call.assert_called_once()
                return hits
        partial=copy.deepcopy(a)
        partial['relationships']['tracks']['data']=partial['relationships']['tracks']['data'][:1]
        partial['relationships']['tracks']['next']='next'
        self.assertEqual(search([partial])[0]['match'],'best_guess')
        partial['relationships']['tracks']['data'][0]['attributes']['isrc']='USABC2300002'
        self.assertNotIn('match',search([partial])[0])
        # Summary-only and reference-only relations are both usable, but not exact.
        summary=copy.deepcopy(a);summary.pop('relationships')
        refs=copy.deepcopy(a);refs['relationships']['tracks']['data']=[{'id':'1','type':'songs'},{'id':'2','type':'songs'}]
        self.assertEqual(search([refs])[0]['match'],'best_guess')
        other=copy.deepcopy(summary);other['id']='456';other['attributes']['url']='https://music.apple.com/jp/album/456'
        self.assertTrue(all('match' not in h for h in search([summary,other])))
        other['attributes']['artistName']='Other'
        self.assertEqual(search([summary,other])[0]['match'],'best_guess')
        for key,value in (('name','Other'),('artistName','Other'),('trackCount',3)):
            wrong=copy.deepcopy(summary);wrong['attributes'][key]=value
            self.assertNotIn('match',search([wrong])[0])
        # A complete response with contradictory ISRC never falls back to summary.
        a['relationships']['tracks']['data'][0]['attributes']['isrc']='USABC2300002'
        self.assertNotIn('match',search([a])[0])
        # UPC is a positive tie-break only when all original tags agree.
        other=copy.deepcopy(summary);other['id']='456';other['attributes']['url']='https://music.apple.com/jp/album/456'
        summary['attributes']['upc']='0190295517267';other['attributes']['upc']='190295600341'
        for row in local['trackRows']:
            row['tags']=json.dumps([['UPC','190295517267']])
        self.assertEqual(search([summary,other])[0]['match'],'best_guess')
        self.assertNotIn('match',search([summary,other])[1])
        self.assertEqual(search([other])[0]['match'],'best_guess')  # different UPC is not a veto

    def test_cached_apple_conflicts_are_not_overridden_by_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);lib=Library(root/'data',root/'config.json')
            svc=OnlineMetadata(lib.data);adapter=svc.adapter('apple')
            data=apple();summary=copy.deepcopy(data['data'][0]);summary.pop('relationships')
            local=context(local_track(1),local_track(2))
            def search():
                with patch.object(adapter.client,'catalog',return_value={'results':{'albums':{'data':[summary]}}}) as call:
                    hit=svc.search({'provider':'apple','keyword':'Album'},local)[0]
                    call.assert_called_once()
                    self.assertNotIn('firstIsrc',hit)  # do not add cache-only display fields
                    return hit
            self.assertEqual(search()['match'],'best_guess')
            svc.cache.save('apple','123','jp','ja',json.dumps(data))
            self.assertEqual(search()['match'],'best_guess')
            data['data'][0]['relationships']['tracks']['data'][0]['attributes']['isrc']='USABC2300002'
            svc.cache.save('apple','123','jp','ja',json.dumps(data))
            self.assertNotIn('match',search())
            self.assertEqual(json.loads(svc.cache.load('apple','123','jp','ja')[0]),data)

    def test_qobuz_summary_mixed_specs_partial_and_scoped_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);lib=Library(root/'data',root/'config.json')
            svc=OnlineMetadata(lib.data);adapter=svc.adapter('qobuz');adapter.connection.save_settings(CFG)
            data=qobuz();summary=copy.deepcopy(data);summary.pop('tracks')
            local=context(local_track(1),local_track(2,rate=48000))
            def search(item, ctx=local):
                with patch('backend.extensions.catalog.qobuz.Client') as factory:
                    client=factory.return_value.__enter__.return_value;client.search.return_value=[item]
                    hit=svc.search({'provider':'qobuz','keyword':'Album'},ctx)[0]
                    client.search.assert_called_once();client.catalog.assert_not_called()
                    return hit
            self.assertEqual(search(summary)['match'],'best_guess')
            self.assertNotIn('match',search(dict(summary,maximum_sampling_rate=48)))
            self.assertNotIn('match',search(dict(summary,maximum_bit_depth=16)))
            self.assertNotIn('match',search(dict(summary,maximum_sampling_rate=None)))
            partial=dict(summary,tracks={'total':2,'items':[copy.deepcopy(data['tracks']['items'][0])]})
            self.assertEqual(search(partial)['match'],'best_guess')
            partial['tracks']['items'][0]['maximum_sampling_rate']=96
            self.assertNotIn('match',search(partial))
            partial['tracks']['items'][0]['maximum_sampling_rate']=48
            partial['tracks']['items'][0]['isrc']='USABC2300002'
            self.assertNotIn('match',search(partial))
            def save(d):
                raw=json.dumps(d).encode()
                adapter.cache.save(adapter.connection.snapshot(),AID,raw,{'album_id':AID,'app_id':CFG['app_id'],
                    'http_status':200,'catalog_sha256':hashlib.sha256(raw).hexdigest(),'retrieved_at_utc':'2026-12-07T00:00:00+00:00'})
            save(data)
            hit=search(summary);self.assertEqual(hit['match'],'best_guess');self.assertNotIn('firstIsrc',hit)
            native=local_track(2,tags=[['ALBUMID',AID],['TRACKID','2'],['COMMENT',URL]],source='Qobuz',rate=48000)
            self.assertEqual(search(summary,context(native))['match'],'exact')
            self.assertNotIn('match',search(partial))  # fresh contradiction wins over cached guess
            data['tracks']['items'][0]['isrc']='USABC2300002';save(data)
            self.assertNotIn('match',search(summary))
            # A different account may not borrow the conflicting scoped cache.
            adapter.connection.save_settings({'token':'other-token'})
            self.assertEqual(search(summary)['match'],'best_guess')

    def test_preview_handler_adds_match_without_fetching_more(self):
        svc=OnlineMetadata();data=apple();local=context(local_track(1),local_track(2))
        with patch.object(svc.adapter('apple').client,'catalog',return_value=data) as call:
            r=svc.candidate({'provider':'apple','url':'123'},local)
            self.assertEqual(r['match'],'best_guess');self.assertEqual(r['firstIsrc'],ISRC1);self.assertEqual(call.call_count,2)
        with tempfile.TemporaryDirectory() as directory:
            svc=OnlineMetadata(Path(directory));adapter=svc.adapter('qobuz');d=qobuz()
            with patch.object(adapter.cache,'load',return_value=(d,json.dumps(d).encode(),{},'cache')), patch('backend.extensions.catalog.qobuz.Client') as call:
                r=svc.candidate({'provider':'qobuz','url':AID},context(local_track(1),local_track(2,rate=48000)))
                self.assertEqual(r['match'],'best_guess');self.assertEqual(r['rate'],96000);call.assert_not_called()

    def test_native_search_and_detail_share_facts_preserving_counts_and_raw(self):
        # Search summaries and detail lists have deliberately different count semantics.
        data = apple()
        album = data['data'][0]
        album['attributes'].update(trackCount=3, releaseDate='2024-01-02')
        album['relationships']['tracks']['data'][0]['attributes']['name'] = ''
        raw = json.dumps(data, ensure_ascii=False, indent=2)
        adapter = AppleMetadata()
        with patch.object(adapter.client, 'catalog', return_value={'results': {'albums': {'data': [album]}}}):
            hit = adapter.search('Album')[0]
        detail = adapter.candidate('123', raw=raw)
        for key in ('title', 'artist', 'date', 'audioQuality', 'upc', 'firstIsrc'):
            self.assertEqual(hit[key], detail[key], key)
        self.assertEqual((hit['tracks'], detail['tracks'], detail['trackTitles']), (3, 3, ['', 'Song 1']))
        self.assertEqual((detail['catalogs'], detail['filename'], detail['format'], detail['raw']),
                         (['123'], '123.json', 'json', raw))
        self.assertNotIn('catalog', detail)
        self.assertNotIn('raw', hit)
        with tempfile.TemporaryDirectory() as directory:
            adapter = OnlineMetadata(Path(directory)).adapter('qobuz')
            adapter.connection.save_settings(CFG)
            data = qobuz()
            data.update(tracks_count=3, release_date_original='2024-01-02')
            data['tracks']['items'][0].pop('title')
            raw = json.dumps(data, ensure_ascii=False, indent=2).encode()
            with patch('backend.extensions.catalog.qobuz.Client') as factory:
                factory.return_value.__enter__.return_value.search.return_value = [data]
                hit = adapter.search('Album')[0]
            with patch.object(adapter.cache, 'load', return_value=(data, raw, {}, 'cache')):
                detail = adapter.candidate(AID, cache_only=True)
            for key in ('title', 'artist', 'date', 'bits', 'rate', 'codec', 'upc', 'firstIsrc'):
                self.assertEqual(hit[key], detail[key], key)
            self.assertEqual((hit['tracks'], detail['tracks'], detail['trackTitles']), (3, 2, [None, 'Song 1']))
            self.assertEqual((detail['catalogs'], detail['filename'], detail['format'], detail['raw'], detail['cacheOrigin']),
                             ([AID], AID+'.json', 'json', raw.decode(), 'cache'))
            self.assertNotIn('catalog', detail)
            self.assertNotIn('raw', hit)

    def test_shared_track_facts_keep_preview_and_recording_evidence(self):
        from backend.extensions.catalog import mora, ototoy
        from backend.extensions.catalog.product_facts import ProductFacts
        from backend.extensions.catalog import apple as apple_provider, qobuz as qobuz_provider
        from backend.extensions.catalog.track_credits import mapped_rows
        from backend.extensions.catalog.results import FieldStatus

        a=apple()
        a['data'][0]['relationships']['tracks']['data'].insert(0, {'id':'video','type':'music-videos','attributes':{'name':'Not a song'}})
        a['data'][0]['attributes']['trackCount']=3  # declared count, not length of returned songs
        ar=apple_result(a)
        self.assertEqual(ar['tracks'],3)
        self.assertEqual(ar['firstIsrc'],ISRC1)
        q=qobuz(); q['tracks']['items'][0]['version']='Live'
        with tempfile.TemporaryDirectory() as directory:
            adapter=OnlineMetadata(Path(directory)).adapter('qobuz')
            with patch.object(adapter.cache,'load',return_value=(q,json.dumps(q).encode(),{},'cache')):
                qr=adapter.candidate(AID,cache_only=True)
        self.assertEqual(qr['trackTitles'],['Song 2 (Live)','Song 1'])
        self.assertEqual(qr['firstIsrc'],ISRC1)
        m={'title':'Album','artistName':'Artist','trackList':[{'materialNo':123,'title':'','musicTitle':'Song 1',
             'discNo':1,'trackNo':1,'duration':100,'isrc':ISRC1}]}
        mr=mora.candidate('https://mora.jp/package/1/2/',{},raw='moraCallback('+json.dumps(m)+');')
        pid='1266083'; url=ototoy.BASE+'/_/default/p/'+pid
        o={'album':{'og:url':url,'og:title':'Album / Artist on OTOTOY Music Store','og:description':ototoy.MARKER+' Description'},
           'track_response':{'result':'OK','count':1,'tracks':[{'pcode':pid,'code':'1','title':'Song 1','ptitle':'Album',
               'aname':'Artist','disc_num':1,'track_num':1,'duration':100,'bit_depth':'24','freq':'48000'}]}}
        service=OnlineMetadata(); or_=ototoy.candidate(service,self.registry.get('ototoy'),url,{},raw=json.dumps(o))
        for provider,result,expected in [('apple',ar,['Song 2','Song 1']),('qobuz',qr,['Song 2 (Live)','Song 1']),
                                         ('mora',mr,['Song 1']),('ototoy',or_,['Song 1'])]:
            with self.subTest(provider=provider):
                cfg=self.registry.get(provider); product=ProductFacts(cfg,result['raw']); rows=product.rows
                projected=list(mapped_rows(product,(),'isrc'))
                self.assertEqual(result['trackTitles'],expected)
                self.assertEqual({'apple':apple_provider,'qobuz':qobuz_provider,'mora':mora,'ototoy':ototoy}[provider].PREVIEW_TRACKS.titles(rows),expected)
                self.assertEqual([r['title'] for r in projected],expected)
                self.assertEqual(projected[-1]['duration'],100)
                if provider=='mora':
                    self.assertEqual(projected[0]['id'],'123')
                    self.assertEqual(projected[0]['isrc'],ISRC1.lower())
                    self.assertIs(projected[0]['fieldResult'].status,FieldStatus.UNSUPPORTED)
        self.assertEqual((or_['bits'],or_['rate']),('24','48000'))

    def test_provider_configuration_is_read_only_from_project_directory(self):
        import shutil
        from backend.extensions.catalog.identifiers import cache_key
        from backend.library.service import Library
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory)
            library=Library(base/'data',base/'config.json')
            provider_dir=base/'project'/'providers'
            shutil.copytree(PROVIDERS,provider_dir)
            registry=ProviderRegistry(provider_dir)
            service=OnlineMetadata(library.data,registry=registry)
            self.assertFalse((library.data/'extensions/catalog/providers').exists())
            raw=json.dumps(apple())
            service.cache.save(*('apple','123','jp','ja'),raw)
            params={'provider':'apple','field':'identifiers','url':AURL}
            local=context(local_track(1),local_track(2))
            original=service.candidate(params,local,cache_only=True)
            path=provider_dir/'apple.json'
            moved=provider_dir/'apple.disabled'
            path.rename(moved)
            registry.reload()
            self.assertNotIn('apple',registry.ids())
            moved.rename(path)
            registry.reload()
            self.assertEqual(service.candidate(params,local,cache_only=True),original)
            with patch.object(service.adapter('apple').client,'catalog',return_value={'results':{'albums':apple()}}):
                hits=service.search({'provider':'apple','field':'identifiers','keyword':'Album'},local)
            self.assertEqual(len(hits),1)
            self.assertEqual(hits[0]['url'],AURL)

    def test_configured_match_mapping_does_not_change_native_preview(self):
        from backend.extensions.catalog.product_facts import ProductFacts
        from backend.extensions.catalog.track_credits import mapped_rows
        data=apple(); cfg=copy.deepcopy(self.apple_cfg)
        cfg['matching']['remoteTrack']['title']='attributes.altName'
        cfg['matching']['remoteTrack']['isrc']='attributes.altIsrc'
        rows=data['data'][0]['relationships']['tracks']['data']
        for row in rows:
            row['attributes'].update(altName='Configured '+row['id'],altIsrc='USABC2300001')
        result=apple_result(data)
        self.assertEqual(result['trackTitles'],['Song 2','Song 1'])
        self.assertEqual(result['firstIsrc'],ISRC1)
        projected=list(mapped_rows(ProductFacts(cfg,result['raw']),(),'isrc'))
        self.assertEqual([r['title'] for r in projected],['Configured 2','Configured 1'])
        self.assertEqual(projected[0]['isrc'],'usabc2300001')
        self.assertEqual(projected[0]['fieldResult'].value,[ISRC2])

    def test_candidate_custom_decoder_and_cache_retry_keep_native_preview_independent(self):
        from backend.extensions.catalog import handlers
        from backend.extensions.catalog.product_facts import ProductFacts, TrackMapping
        from backend.extensions.catalog.track_credits import match
        from backend.extensions.catalog.identifiers import cache_key
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            lib = Library(root/'data',root/'config.json')
            registry, _ = project_for_tests(root)
            service = OnlineMetadata(lib.data,registry=registry)
            path = service.registry.path/'apple.json'
            cfg = json.loads(path.read_text())
            cfg['handlers']['decode'] = 'fixture.product_decode'
            path.write_text(json.dumps(cfg))
            data = apple()
            attrs = data['data'][0]['attributes']
            attrs['recordLabel'] = 'Native label'
            for row in data['data'][0]['relationships']['tracks']['data']:
                row['attributes']['composerName'] = 'Native composer'
            cached = copy.deepcopy(data)
            cached['data'][0]['attributes']['recordLabel'] = 'Expired response'
            def decode(raw):
                decoded = json.loads(raw)
                album = decoded['data'][0]
                if album['attributes']['recordLabel'] == 'Expired response':
                    album['relationships']['tracks']['data'] = None
                else:
                    album['attributes']['recordLabel'] = 'Configured label'
                    for row in album['relationships']['tracks']['data']:
                        row['attributes']['composerName'] = 'Configured composer'
                return decoded
            decoder = Mock(side_effect=decode)
            with patch.dict(handlers._HANDLERS, {'fixture.product_decode':decoder}):
                service.registry.reload()
                cfg = service.registry.get('apple')
                key = ('apple','123','jp','ja')
                service.cache.save(*key,json.dumps(cached))
                product = ProductFacts(cfg)
                params = dict(provider='apple',url='123',field='record_label')
                local = context(local_track(1),local_track(2))
                # The old response passes native preview validation but not the configured roots.
                with patch.object(service.adapter('apple').client,'catalog',return_value=data) as request, \
                     patch.object(TrackMapping,'facts',autospec=True,side_effect=TrackMapping.facts) as facts:
                    result = service.candidate(params,local,product=product)
                    credits = match('apple',result,local['trackRows'],field='composer',registry=service.registry,product=product)
                    self.assertEqual(facts.call_count,2)
                self.assertEqual(request.call_count,2)
                self.assertEqual(decoder.call_count,2)
                self.assertEqual(result['cacheOrigin'],'online')
                self.assertEqual(result['title'],'Album - EP')
                self.assertEqual(result['trackTitles'],['Song 2','Song 1'])
                self.assertEqual(result['meta']['record_label'],'Configured label')
                self.assertEqual([r['composer'] for r in credits],[['Configured composer'],['Configured composer']])
                self.assertEqual(json.loads(result['raw'])['data'][0]['attributes']['recordLabel'],'Native label')
                self.assertEqual(product.raw,result['raw'])
                self.assertEqual(service.cache.load(*key)[0].decode('utf-8'),result['raw'])
                self.assertEqual(product.data['data'][0]['attributes']['recordLabel'],'Configured label')
                self.assertNotIn('product',result)

    def test_bound_native_facts_reset_and_preserve_configured_json_errors(self):
        from backend.extensions.catalog.product_facts import ProductFacts
        product = ProductFacts(self.apple_cfg)
        first = apple()
        raw = json.dumps(first)
        product.bind_native(raw,first)
        self.assertEqual(next(product.tracks())[1]['title'],'Song 2')
        second = copy.deepcopy(first)
        second['data'][0]['relationships']['tracks']['data'][0]['attributes']['name'] = 'Updated'
        product.bind_native(json.dumps(second),second)
        self.assertEqual(next(product.tracks())[1]['title'],'Updated')
        # A Qobuz byte decode may accept a BOM; the configured JSON text decoder
        # still rejects it, as before. Native success must not hide this error.
        product.bind_native('\ufeff'+raw,first)
        with self.assertRaises(ValueError):
            product.validate_roots()
        self.assertEqual(product.raw,'\ufeff'+raw)

    def test_product_facts_reuse_is_scoped_to_mapping_and_response(self):
        from backend.extensions.catalog.product_facts import ProductFacts, TrackMapping
        from backend.extensions.catalog.track_credits import match
        cfg=self.apple_cfg
        data=apple()
        data['data'][0]['relationships']['tracks']['data'][0]['attributes']['composerName']='Composer B'
        result=apple_result(data)
        product=ProductFacts(cfg,result['raw'])
        self.assertIs(ProductFacts.for_response(cfg,result['raw'],product),product)
        changed=copy.deepcopy(cfg)
        changed['matching']['remoteTrack']['title']='attributes.alternate'
        fresh=ProductFacts.for_response(changed,result['raw'],product)
        self.assertIsNot(fresh,product)
        self.assertIsNone(next(fresh.tracks())[1]['title'])
        self.assertIsNot(ProductFacts.for_response(cfg,'{}',product),product)
        rows=context(local_track(1),local_track(2))['trackRows']
        with patch.object(TrackMapping,'facts',autospec=True,side_effect=TrackMapping.facts) as facts:
            composer=match('apple',result,rows,field='composer',registry=self.registry,product=product)
            isrc=match('apple',result,rows,field='isrc',registry=self.registry,product=product)
            self.assertEqual(facts.call_count,2)
        self.assertEqual([row['composer'] for row in composer],[[],['Composer B']])
        self.assertEqual([row['isrc'] for row in isrc],[[ISRC1],[ISRC2]])
        self.assertEqual(product.raw,result['raw'])

    def test_shared_facts_keep_unknown_disc_and_resource_fields_independent(self):
        from backend.extensions.catalog.product_facts import ProductFacts
        from backend.extensions.catalog.track_credits import match
        mora=self.registry.get('mora')
        result={'raw':'moraCallback('+json.dumps({'trackList':[{'materialNo':1,'title':'Song 1','trackNo':1,'duration':100,'composer':'C'}]})+');','catalogs':['x']}
        product=ProductFacts(mora,result['raw'])
        rows=[local_track(1,tags=[])]
        self.assertEqual(next(product.tracks())[1]['disc'],0)
        self.assertEqual(match('mora',result,rows,field='composer',registry=self.registry,product=product)[0]['composer'],['C'])
        self.assertEqual(next(product.tracks())[1]['disc'],0)
        data=apple(); result=apple_result(data); product=ProductFacts(self.apple_cfg,result['raw'])
        resource=copy.deepcopy(data)
        for row in resource['data'][0]['relationships']['tracks']['data']:
            row['attributes']['genreNames']=['Music','Rock']
        without=match('apple',result,rows,field='genre',registry=self.registry,product=product)
        with_resource=match('apple',result,rows,field='genre',registry=self.registry,product=product,resource=resource)
        self.assertEqual(without[0]['genre'],[])
        self.assertEqual(with_resource[0]['genre'],['Music','Rock'])
        self.assertEqual(match('apple',result,rows,field='genre',registry=self.registry,product=product),without)

    def test_shared_audio_comparison_preserves_provider_requirements(self):
        from backend.extensions.catalog import mora
        from backend.extensions.catalog.product_facts import audio_compatible
        local=dict(codec='FLAC',bits=24,rate=96000,channels=2)
        self.assertTrue(audio_compatible(local,{'bits':24,'rate':96000},required=('bits','rate')))
        self.assertFalse(audio_compatible(local,{'bits':24},required=('bits','rate')))
        self.assertTrue(audio_compatible(local,{'bits':24}))
        self.assertFalse(audio_compatible(local,{'rate':48000}))
        self.assertTrue(mora.audio_matches(local,{'codec':'FLAC','bits':'24','rate':'96000'}))
        self.assertFalse(mora.audio_matches(local,{'codec':'FLAC','bits':'24','rate':96000.0}))
        self.assertFalse(mora.audio_matches(local,{'codec':'FLAC','rate':'96000'}))
        self.assertTrue(mora.audio_matches(dict(local,codec='AAC'),{'codec':'AAC-LC','bits':16,'rate':'96000'}))
        self.assertFalse(mora.audio_matches(dict(local,codec='AAC'),{'codec':'AAC-LC','rate':'96000','channels':1}))

    def test_product_audio_match_decodes_once(self):
        from backend.extensions.catalog import product_facts
        from backend.extensions.catalog.release_match import search_product_match
        result=qobuz_result(qobuz()); local=context(local_track(1),local_track(2,rate=48000))
        with patch.object(product_facts,'decode',wraps=product_facts.decode) as decode:
            self.assertEqual(product_match(self.qobuz_cfg,result,local,audio_spec=audio_spec),'best_guess')
            self.assertEqual(decode.call_count,1)
        with patch.object(product_facts,'decode',wraps=product_facts.decode) as decode:
            self.assertEqual(search_product_match(self.qobuz_cfg,result,local,audio_spec=audio_spec),'best_guess')
            self.assertEqual(decode.call_count,1)

    def test_shared_release_identity_and_candidate_priority(self):
        from backend.extensions.catalog.release_match import native_pairs, classify_release, unique_product_matches
        from unittest.mock import Mock
        local = [{'id':'2'}, {'id':'1'}]
        remote = [{'id':'1'}, {'id':'3'}, {'id':'2'}]
        identity = lambda row: row['id']
        pairs = native_pairs(local, remote, identity, identity)
        self.assertEqual(pairs, [(local[0], remote[2]), (local[1], remote[0])])
        guess = Mock(return_value=True)
        self.assertEqual(classify_release(len(local), pairs, lambda l,r: True, guess), 'exact')
        guess.assert_not_called()
        self.assertEqual(classify_release(len(local), pairs, lambda l,r: False, guess), 'best_guess')
        guess.assert_called_once()
        self.assertEqual(native_pairs(local, remote+[{'id':'2'}], identity, identity), [(local[1], remote[0])])
        self.assertEqual(native_pairs(local+[{'id':'1'}], remote, identity, identity), [(local[0], remote[2])])
        self.assertEqual(native_pairs([{'id':''}], [{'id':''}], identity, identity), [])
        # An ambiguous exact match cannot fall back to a weaker label.
        guess.reset_mock()
        hits = [{'match':'exact'}, {'match':'exact'}, {'match':'best_guess'}]
        self.assertEqual(unique_product_matches(hits, guess=guess), [{}, {}, {}])
        guess.assert_not_called()
        # UPC tie-break remains opt-in by supplying the original local context.
        hits = [{'match':'best_guess','upc':'0190295517267'}, {'match':'best_guess','upc':'190295600341'}]
        tagged = context(local_track(1,tags=[['UPC','190295517267']]))
        self.assertNotIn('match', unique_product_matches(copy.deepcopy(hits))[0])
        self.assertEqual(unique_product_matches(hits,tagged)[0]['match'],'best_guess')
        self.assertNotIn('match',hits[1])

    def test_shared_search_cache_evidence_is_lazy_and_authoritative(self):
        from backend.extensions.catalog.release_match import search_product_match
        from unittest.mock import Mock
        data = apple(); result = apple_result(data)
        local = context(local_track(1),local_track(2))
        args = dict(title_key=match_title)
        loader = Mock(side_effect=AssertionError('complete response must not read cache'))
        self.assertEqual(search_product_match(self.apple_cfg,result,local,complete=True,load_cached=loader,**args),'best_guess')
        loader.assert_not_called()
        summary = dict(result); summary.pop('raw')
        loader = Mock(return_value=result)
        self.assertEqual(search_product_match(self.apple_cfg,summary,local,load_cached=loader,**args),'best_guess')
        loader.assert_called_once()
        self.assertIs(loader.call_args.args[0].cfg,self.apple_cfg)
        data['data'][0]['relationships']['tracks']['data'][0]['attributes']['isrc']='USABC2300002'
        loader = Mock(return_value=apple_result(data))
        self.assertIsNone(search_product_match(self.apple_cfg,summary,local,load_cached=loader,**args))
        loader.assert_called_once()
        self.assertIs(loader.call_args.args[0].cfg,self.apple_cfg)
        loader = Mock(side_effect=FileNotFoundError('no cache'))
        self.assertEqual(search_product_match(self.apple_cfg,summary,local,load_cached=loader,**args),'best_guess')
        loader.assert_called_once()
        self.assertIs(loader.call_args.args[0].cfg,self.apple_cfg)

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from contextlib import ExitStack

from backend.extensions.catalog.registry import registry_for
from backend.extensions.catalog.identifiers import links_for, normalize_links
from backend.library.service import Library
from backend.metadata.album import save_meta, save_identifiers
from backend.metadata.repository import get_meta
from backend.metadata.repository import saved, upsert_track
from backend.extensions.catalog.identifiers import cache_key
from backend.extensions.online_metadata_manager.service import MetadataManager
from metadata.test_track_meta import local, apple_response, apple_song
from metadata.test_support import manager_for
from metadata.test_qobuz_metadata import response, AID, CFG


class MetadataBatchFillTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.lib = Library(base/'data', base/'config.json')
        with self.lib.database.connect() as c: c.execute("INSERT INTO library(id,name,path,enabled,position) VALUES('root','Fixture',?,1,0)",(str(base/'music'),))
        self.svc = manager_for(self.lib)
        self.cache = self.svc.metadata.cache
        self.mora = 'https://mora.jp/package/123/CAT/'
        self.fields = {'album':['record_label','copyright','description','genre','release_type'],
                       'track':['composer','lyricist','arranger','producer','copyright','genre','isrc','release_date']}
        rows = [local('a','A',1,[('COMPOSER','Tag C'),('ISRC','JPABC2512345')]),
                local('b','B',2,[('ARRANGER','Tag arranger')]), local('c','C',1,album='unlinked')]
        with self.lib.database.connect() as c:
            for row in rows: self.lib.indexer.index_track(c,row)
        save_meta(self.lib,'album',{'copyright':'Keep'},{'copyright':'custom'},
                  identifier_changes=normalize_links({'apple':'123','mora':self.mora,'qobuz':AID}, self.svc.metadata.registry))
        with self.lib.database.connect() as c:
            upsert_track(c, 'a', {'meta': {'lyricist': []}, 'sources': {'lyricist': 'custom'}})
            upsert_track(c, 'b', {'meta': {'arranger': ['Tag arranger'], 'composer': ['Keep C']},
                                  'sources': {'arranger': 'tag', 'composer': 'custom'}})
        self.mora_data = {'title':'Album','artistName':'Artist','packageId':'CAT','labelcompanyname':'Mora Label','packageComment':'Mora description','trackList':[
            dict(musicId='1',title='A',trackNo=1,duration=100,composer='Remote C',lyrics='Remote L',arranger='A/B',producer='P/Q',master='Rights A'),
            dict(musicId='2',title='B',trackNo=2,duration=100,composer='Remote C2',lyrics='Remote L2',arranger='Remote A2',producer='Remote P2',master='Rights B')]}
        self.cache_mora()
        ja = apple_response([apple_song('1','A',1,'Apple C',isrc='USABC2512345',releaseDate='2018-09-12'),apple_song('2','B',2,'Apple C2',isrc='JPXYZ2512345',releaseDate='2020-02-30')])
        ja['data'][0]['attributes'].update(name='Album - EP',releaseDate='2022-01-01',copyright='Apple rights',editorialNotes={'standard':'Apple description'},genreNames=['Japanese'])
        self.cache.save(*('apple','123','jp','ja'),json.dumps(ja))
        self.en = apple_response([apple_song('1','A',1,genreNames=['Music','Rock']),apple_song('2','B',2,genreNames=['Music','Anime'])])
        self.en['data'][0]['attributes']['genreNames']=['Music','Rock']
        stack=ExitStack(); self.addCleanup(stack.close)
        self.network = [stack.enter_context(patch(target,side_effect=AssertionError('network forbidden'))) for target in ('backend.extensions.catalog.mora.metadata','backend.extensions.catalog.qobuz.Client')]
        self.network.append(stack.enter_context(patch.object(self.svc.metadata.adapter('apple').client,'catalog',side_effect=AssertionError('network forbidden'))))

    def cache_mora(self):
        self.cache.save(*cache_key('mora',self.mora),'moraCallback('+json.dumps(self.mora_data)+');')

    def preview(self, fields=None):
        return self.svc.fill_preview({'albumId':'album','fields':self.fields if fields is None else fields})

    def apply(self, plan, **kw):
        return self.svc.fill_apply(dict(albumId='album',fields=plan['fields'],signature=plan['signature'],**kw))

    def db_state(self):
        with self.lib.database.connect() as c, self.cache.db() as cache_c:
            return tuple([tuple(r) for r in (cache_c if table=='metadata_cache' else c).execute('SELECT * FROM '+table+' ORDER BY 1,2')] for table in ('album_meta','track_meta','metadata_cache','tracks'))

    def test_original_mora_product_and_audio_differences_are_read_only(self):
        from backend.library.sources import MORA_MARKER, MORA_TRACK, MORA_PRODUCT
        tags = [(MORA_MARKER,'10006001'),(MORA_TRACK,'101'),(MORA_PRODUCT,'ORIGINAL')]
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET tags=?,bits=24,rate=96000,channels=2 WHERE id='a'",(json.dumps(tags),))
        self.mora_data.update(mediaFormatNo=15,bitPerSample='16',samplingFreq=44100,channelConf='2')
        self.mora_data['trackList'][0].update(materialNo=101,distPartNo='LINKED')
        self.cache_mora()
        before=self.db_state()
        plan=self.preview()
        differences=plan['originalProductDifferences']
        self.assertEqual({d['field']:(d['original'],d['linked']) for d in differences},
                         {'bits':(24,16),'rate':(96000,44100)})
        self.assertTrue(all(d['provider']=='mora' and d['trackId']=='a' for d in differences))
        row=next(a for a in self.svc.fill_list({})['albums'] if a['albumId']=='album')
        self.assertEqual(row['originalProductDifferences'],differences)
        with patch('backend.extensions.online_metadata_manager.batch_fill.metadata_capability',return_value=None):
            without=self.preview()
        self.assertEqual(plan['writes'],without['writes'])
        self.assertEqual(plan['isrcConflicts'],without['isrcConflicts'])
        self.assertEqual(plan['signature'],without['signature'])
        with patch('backend.extensions.online_metadata_manager.batch_fill.metadata_capability',return_value=Mock(side_effect=RuntimeError('diagnostic failure'))):
            failed=self.preview()
        self.assertIn('mora',failed['originalProductErrors'])
        self.assertEqual(failed['writes'],plan['writes'])
        self.assertEqual(failed['signature'],plan['signature'])
        self.assertEqual(self.db_state(),before)
        # AAC has no comparable effective bit depth; unpaired tracks are not evidence.
        self.mora_data.update(mediaFormatNo=10,samplingFreq=96000)
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET codec='AAC' WHERE id='a'")
        self.cache_mora()
        self.assertNotIn('originalProductDifferences',self.preview())
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET source='local' WHERE id='b'")
        self.mora_data['trackList'][0].update(materialNo=999,distPartNo='DIFFERENT')
        self.mora_data['trackList'][1]['materialNo']=102;self.cache_mora()
        self.assertNotIn('originalProductDifferences',self.preview())
        for network in self.network:network.assert_not_called()

    def test_original_mora_material_identity_matches_exact_and_reports_missing(self):
        from backend.library.sources import MORA_MARKER, MORA_TRACK, MORA_PRODUCT
        from backend.extensions.catalog import mora
        from backend.extensions.online_metadata_manager import batch_fill
        tags = [(MORA_MARKER,'10006001'),(MORA_TRACK,'101'),(MORA_PRODUCT,'DFXX00001B02A')]
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET tags=?,codec='FLAC',bits=24,rate=96000,channels=2 WHERE id='a'",(json.dumps(tags),))
            c.execute("UPDATE tracks SET tags=?,codec='FLAC',bits=24,rate=96000,channels=2 WHERE id='b'",(json.dumps([(MORA_MARKER,'10006001'),(MORA_TRACK,'102')]),))
        self.mora_data.update(packageTrack=2,mediaFormatNo=12,bitPerSample=24,samplingFreq=96000,channelConf=2)
        first, second = self.mora_data['trackList']
        for track, identity, dist in ((first,101,'DFXX00001B00Z_96-S01002'),(second,102,'OTHER')):
            track.update(materialNo=identity,distPartNo=dist,mediaFormatNo=12,bitPerSample=24,samplingFreq=96000,channelConf=2)
        self.cache_mora()
        context=self.svc.metadata_context({'albumId':'album','field':'identifiers'},include_tracks=True)
        raw='moraCallback('+json.dumps(self.mora_data)+');'
        self.assertEqual(mora.candidate(self.mora,context,raw=raw)['match'],'exact')
        self.assertNotIn('originalProductDifferences',self.preview())
        # Even identical distPartNo cannot override a different materialNo.
        first.update(materialNo=999,distPartNo='DFXX00001B02A');self.cache_mora()
        before=self.db_state()
        plan=self.preview()
        expected=[dict(provider='mora',trackId='a',title='A',field='product',original='101',linked='999')]
        self.assertEqual(plan['originalProductDifferences'],expected)
        row=next(a for a in self.svc.fill_list({})['albums'] if a['albumId']=='album')
        self.assertEqual(row['originalProductDifferences'],expected)
        with patch.object(batch_fill,'metadata_capability',return_value=None):
            without=self.preview()
        self.assertEqual(plan['signature'],without['signature'])
        self.assertEqual(plan['writes'],without['writes'])
        self.assertEqual(self.db_state(),before)
        # Incomplete/ambiguous identity evidence is not a confirmed conflict.
        for bad in (None, '', 0, 999):
            second['materialNo']=bad;self.cache_mora()
            self.assertNotIn('originalProductDifferences',self.preview())
        second['materialNo']=102
        self.mora_data['packageTrack']=3;self.cache_mora()
        self.assertNotIn('originalProductDifferences',self.preview())
        self.mora_data.pop('packageTrack')
        self.mora_data['trackList']=[second,first];self.cache_mora()
        self.assertEqual(self.preview()['originalProductDifferences'],expected)
        # Invalid or conflicting original UUID evidence is not a definite identity.
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET tags=? WHERE id='a'",(json.dumps(tags+[(MORA_TRACK,'103')]),))
        self.assertNotIn('originalProductDifferences',self.preview())
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET tags=? WHERE id='a'",(json.dumps(tags),))
        # A purchased subset needs no full local album or matching track order.
        self.mora_data['trackList'].append(dict(second,materialNo=103))
        self.mora_data['packageTrack']=3;first['materialNo']=101;self.cache_mora()
        self.assertNotIn('originalProductDifferences',self.preview())
        for network in self.network:network.assert_not_called()

    def test_original_mora_diagnostic_pairs_other_editions_without_changing_match(self):
        from backend.extensions.catalog import mora
        from backend.library.sources import MORA_MARKER, MORA_TRACK
        def row(tid, title, identity):
            return dict(id=tid, title=title, source='mora', codec='FLAC', bits=24, rate=96000, channels=2,
                        duration=100.5, tags=json.dumps([(MORA_MARKER,'10006001'),(MORA_TRACK,str(identity))]))
        rows=[row('a','sky -crossroads version-',101),row('b','B',102),row('c','bonus voice',103)]
        data=dict(mediaFormatNo=15, bitPerSample=16, samplingFreq=44100, channelConf=2, packageTrack=2,
                  trackList=[dict(title='B', materialNo=202, duration=100),dict(title='sky (crossroads version)', materialNo=201,duration=100)])
        def diagnostics():
            return mora.original_product_differences({'trackRows':rows},{'raw':'moraCallback('+json.dumps(data)+');'},None)
        result=diagnostics()
        self.assertEqual({(d['trackId'],d['field']):(d['original'],d['linked']) for d in result},
                         {('a','product'):('101','201'),('a','bits'):(24,16),('a','rate'):(96000,44100),
                          ('b','product'):('102','202'),('b','bits'):(24,16),('b','rate'):(96000,44100),
                          ('c','unmatched'):('103',None)})
        data.update(mediaFormatNo=12,bitPerSample=24,samplingFreq=96000)
        self.assertEqual([d['field'] for d in diagnostics()],['product','product','unmatched'])
        # A competing local row must never be assigned the same remote ID.
        rows.append(row('d','B',104))
        result=diagnostics()
        self.assertEqual({d['trackId']:d['field'] for d in result},{'a':'product','b':'unmatched','c':'unmatched','d':'unmatched'})
        rows.pop()
        # A remote candidate already claimed by native identity is reserved.
        rows.append(row('d','Different title',202))
        self.assertEqual({d['trackId']:d['field'] for d in diagnostics()},{'a':'product','b':'unmatched','c':'unmatched'})
        rows.pop()
        data['trackList'][0]['duration']=0
        self.assertEqual({d['trackId']:d['field'] for d in diagnostics()},{'a':'product','b':'unmatched','c':'unmatched'})

    def test_original_mora_audio_uses_only_compatible_known_edition_facts(self):
        from backend.library.sources import MORA_MARKER, MORA_TRACK, MORA_PRODUCT
        tags = [(MORA_MARKER,'10006001'),(MORA_TRACK,'101'),(MORA_PRODUCT,'SAME')]
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET tags=?,codec='FLAC',bits=24,rate=96000,channels=2 WHERE id='a'",(json.dumps(tags),))
        self.mora_data.update(mediaFormatNo=15,bitPerSample='16',samplingFreq='44100',channelConf='2')
        track = self.mora_data['trackList'][0]
        track.update(materialNo=101,distPartNo='SAME',mediaFormatNo='15',bitPerSample='0',samplingFreq='0')
        self.cache_mora()
        before=self.db_state()
        # Zero is not an audio fact. A compatible package can supply missing values.
        plan=self.preview()
        self.assertEqual({d['field']:(d['original'],d['linked']) for d in plan['originalProductDifferences']},
                         {'bits':(24,16),'rate':(96000,44100)})
        self.assertEqual(self.db_state(),before)
        # An explicitly different delivery format cannot borrow package audio values.
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET codec='AAC',bits=0,rate=48000 WHERE id='a'")
        track.update(mediaFormatNo='10',bitPerSample='0')
        track.pop('samplingFreq')
        self.cache_mora()
        self.assertNotIn('originalProductDifferences',self.preview())
        # Direct track evidence still takes precedence.
        track['samplingFreq']='44100';self.cache_mora()
        differences=self.preview()['originalProductDifferences']
        self.assertEqual({d['field']:(d['original'],d['linked']) for d in differences},{'rate':(48000,44100)})
        for network in self.network:network.assert_not_called()

    def test_original_qobuz_product_and_track_maximum(self):
        import hashlib
        original='original123'
        with self.lib.database.connect() as c:
            for tid,track in [('a','12'),('b','99')]:
                tags=[('COMMENT','https://play.qobuz.com/album/'+original),('ALBUMID',original),('TRACKID',track)]
                c.execute("UPDATE tracks SET source='qobuz',tags=?,bits=24,rate=96000,channels=2 WHERE id=?",(json.dumps(tags),tid))
        adapter=self.svc.metadata.adapter('qobuz');adapter.connection.save_settings(CFG)
        data,raw,ctx=response()
        data['tracks']['items'][0].update(maximum_bit_depth=16,maximum_sampling_rate=44.1,maximum_channel_count=2)
        def cache():
            raw=json.dumps(data).encode();ctx['catalog_sha256']=hashlib.sha256(raw).hexdigest();adapter.cache.save(CFG,AID,raw,ctx)
        cache();before=self.db_state()
        differences=self.preview()['originalProductDifferences']
        self.assertEqual({d['field']:(d['original'],d['linked']) for d in differences},
                         {'product':(original,AID),'bits':(24,16),'rate':(96000,44100)})
        self.assertTrue(all(d.get('trackId')=='a' and d.get('linkedMaximum') for d in differences if d['field']!='product'))
        self.assertEqual(self.db_state(),before)
        data['tracks']['items'][0].update(maximum_bit_depth=24,maximum_sampling_rate=192)
        cache()
        self.assertEqual([d['field'] for d in self.preview()['originalProductDifferences']],['product'])
        for network in self.network:network.assert_not_called()

    def test_manual_complete_without_any_product_association(self):
        album=dict(description='Description',release_date='2020-01-01',copyright='Rights',record_label='Label',genre=['Rock'],release_type='Album')
        track=dict(composer=['C'],lyricist=['L'],arranger=['A'],producer=['P'],copyright=['Rights'],genre=['Rock'],isrc=['JPABC2512345'],release_date=['2020-01-01'],credits={'Composer':['C']})
        save_meta(self.lib,'unlinked',album,dict.fromkeys(album,'custom'))
        with self.lib.database.connect() as c:
            upsert_track(c,'c',{'meta':track,'sources':dict.fromkeys(track,'custom')})
        row=next(a for a in self.svc.fill_list({})['albums'] if a['albumId']=='unlinked')
        self.assertEqual(row['missing'],{'album':0,'track':0})
        self.assertEqual(row['counts'],{'album':0,'track':0})
        self.assertTrue(all(state=='unbound' for state in row['status'].values()))
        for network in self.network:network.assert_not_called()

    def test_list_saved_result_uses_nonempty_persisted_target_fields_only(self):
        def row():
            return next(a for a in self.svc.fill_list({})['albums'] if a['albumId']=='unlinked')
        def verify(expected):
            before=self.db_state()
            result=row()
            self.assertIs(result['hasSavedResult'],expected)
            self.assertGreater(sum(result['missing'].values()),0)
            self.assertEqual(self.db_state(),before)
            preview=self.svc.fill_preview({'albumId':'unlinked'})
            self.assertNotIn('hasSavedResult',preview)
            return result
        self.assertFalse(verify(False)['hasSavedResult'])
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?',(json.dumps([['COMPOSER','Local C'],['GENRE','Rock']]),'c'))
        verify(False)  # raw tags are not persisted results
        save_meta(self.lib,'unlinked',{}, {},[dict(id='c',meta={'genre':[]},sources={'genre':'custom'})])
        verify(False)  # explicit empty override is not a nonempty result
        save_identifiers(self.lib,'unlinked',normalize_links({'apple':'456'},self.svc.metadata.registry))
        self.assertEqual(verify(False)['status']['apple'],'bound')
        save_meta(self.lib,'unlinked',{'description':'Manual'}, {'description':'custom'},[])
        verify(True)
        save_meta(self.lib,'unlinked',{}, {},[dict(id='c',meta={'genre':['Rock']},sources={'genre':'tag'})])
        verify(True)
        save_meta(self.lib,'unlinked',{}, {},[dict(id='c',meta={'genre':['Online']},sources={'genre':'apple'})])
        verify(True)
        save_meta(self.lib,'unlinked',{}, {},[dict(id='c',meta={},sources={})])
        verify(False)
        for network in self.network:network.assert_not_called()

    def test_cache_only_list_preview_and_subset_commit(self):
        before = self.db_state()
        rows = {a['albumId']:a for a in self.svc.fill_list({})['albums']}
        self.assertEqual(rows['album']['status'],{'apple':'cached','mora':'cached','qobuz':'bound'})
        self.assertEqual(rows['unlinked']['counts'],{'album':0,'track':0})
        plan = self.preview()
        self.assertEqual(self.db_state(),before)
        values = {(w['scope'],w.get('trackId'),w['field']):w['value'] for w in plan['writes']}
        self.assertEqual(values[('album',None,'description')],'Apple description') # Qobuz has no usable cache, next configured source.
        self.assertEqual(values[('album',None,'record_label')],'Mora Label')
        self.assertEqual(values[('album',None,'release_type')],'EP')
        self.assertNotIn(('album',None,'copyright'),values)
        self.assertNotIn(('album',None,'genre'),values) # English cache missing; never query network.
        self.assertEqual(values[('track','a','arranger')],['A','B'])
        self.assertEqual(values[('track','b','lyricist')],['Remote L2'])
        self.assertEqual(values[('track','b','isrc')],['JPXYZ2512345'])
        self.assertEqual(values[('track','a','composer')],['Remote C'])
        self.assertEqual(values[('track','a','isrc')],['USABC2512345'])
        for tid,key in [('a','lyricist'),('b','arranger'),('b','composer'),('a','genre'),('b','genre')]:
            self.assertNotIn(('track',tid,key),values)
        self.assertEqual(self.apply(plan,applyFields={'album':['record_label'],'track':['arranger']})['counts'],{'album':1,'track':1})
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'album')['meta'],{'copyright':'Keep','record_label':'Mora Label'})
            self.assertEqual(saved(c,'a')['meta'],{'lyricist':[],'arranger':['A','B']})
            self.assertEqual(saved(c,'b')['meta'],{'composer':['Keep C'],'arranger':['Tag arranger']})
            self.assertEqual(links_for(c,'album', self.svc.metadata.registry),{'apple':'123','mora':self.mora,'qobuz':AID})
        self.assertEqual(self.db_state()[2:],before[2:])
        with self.assertRaises(ValueError): self.apply(plan)
        new = self.preview(); self.apply(new, confirmIsrc=True)
        self.assertEqual(self.preview()['writes'],[])
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c,'a')['meta']['composer'],['Remote C'])
            self.assertEqual(saved(c,'a')['meta']['isrc'],['USABC2512345'])
            self.assertEqual(saved(c,'a')['sources']['isrc'],'apple')
        self.assertEqual(self.lib.tracks.track('a')['track_meta']['meta']['isrc'],['USABC2512345'])
        for network in self.network: network.assert_not_called()

    def test_batch_plan_reuses_facts_across_diagnostics_and_scopes(self):
        from backend.extensions.catalog import handlers, mora as mora_provider
        from backend.extensions.catalog.product_facts import TrackMapping
        before = self.db_state()
        apple_raw = self.cache.load(*('apple','123','jp','ja'))[0].decode('utf-8')
        apple = Mock(wraps=handlers.resolve_handler('json.decode'))
        mora = Mock(wraps=handlers.resolve_handler('mora.decode'))
        with patch.dict(handlers._HANDLERS, {'json.decode': apple, 'mora.decode': mora}), \
             patch('backend.extensions.catalog.apple.json.loads', wraps=json.loads) as native_json, \
             patch.object(mora_provider,'parse_metadata',wraps=mora_provider.parse_metadata) as native_mora, \
             patch.object(TrackMapping, 'facts', autospec=True, side_effect=TrackMapping.facts) as facts:
            plan = self.preview()
            # Each cached native response is decoded once. All configured
            # consumers share its facts without repeating the native parse.
            self.assertEqual(sum(c.args and c.args[0] == apple_raw for c in native_json.call_args_list),1)
            self.assertEqual(native_mora.call_count,1)
            self.assertEqual((apple.call_count, mora.call_count, facts.call_count), (0, 0, 4))
        self.assertEqual(self.db_state(), before)
        values = {(w['scope'], w.get('trackId'), w['field']): w['value'] for w in plan['writes']}
        self.assertEqual(values[('album', None, 'record_label')], 'Mora Label')
        self.assertEqual(values[('track', 'a', 'composer')], ['Remote C'])
        self.assertTrue(any(c['provider'] == 'apple' for c in plan['isrcConflicts']))
        # A subsequent plan must see the new cached response rather than the previous facts.
        self.mora_data['labelcompanyname'] = 'Updated label'
        self.mora_data['trackList'][0]['composer'] = 'Updated composer'
        self.cache_mora()
        before = self.db_state()
        updated = self.preview()
        values = {(w['scope'], w.get('trackId'), w['field']): w['value'] for w in updated['writes']}
        self.assertEqual(values[('album', None, 'record_label')], 'Updated label')
        self.assertEqual(values[('track', 'a', 'composer')], ['Updated composer'])
        self.assertNotEqual(updated['signature'], plan['signature'])
        self.assertEqual(self.db_state(), before)
        for network in self.network: network.assert_not_called()

    def test_metadata_handler_original_signature_and_failure_classification(self):
        from backend.extensions.catalog import handlers
        from backend.extensions.catalog.product_facts import ProductFacts
        from backend.extensions.catalog.results import CatalogError
        service = self.svc.metadata
        cfg = service.registry.get('apple')
        params = dict(provider='apple', field='identifiers', url='123')
        local = self.svc.metadata_context({'albumId':'album','field':'identifiers'},include_tracks=True)
        expected = service.candidate(params, local, cache_only=True)
        native = handlers.resolve_handler('apple.metadata')
        product = ProductFacts(cfg)
        calls = []
        def custom(service, cfg, url, local, *, refresh=False, cache_only=False):
            calls.append(url)
            self.assertIs(service.product_facts(cfg), product)
            # A nested operation uses independent facts and restores the outer scope.
            mora_cfg = service.registry.get('mora')
            other = ProductFacts(mora_cfg)
            service.candidate(dict(provider='mora', field='identifiers', url=self.mora),
                              local, cache_only=True, product=other)
            self.assertIs(service.product_facts(cfg), product)
            self.assertIsNot(service.product_facts(mora_cfg), other)
            return native(service,cfg,url,local,refresh=refresh,cache_only=cache_only)
        def wrong_signature(service, cfg, url, local, *, unsupported):
            self.fail('invalid signature must not execute')
        def invalid_response(service, cfg, url, local, *, refresh=False, cache_only=False):
            raise TypeError('invalid response data')
        before = self.db_state()
        with patch.dict(handlers._HANDLERS), patch.dict(cfg['handlers']):
            for name, method in [('fixture.old_metadata',custom), ('fixture.wrong_metadata',wrong_signature),
                                 ('fixture.invalid_metadata',invalid_response)]:
                handlers.register_handler(name,method)
            cfg['handlers']['metadata'] = 'fixture.old_metadata'
            self.assertEqual(service.candidate(params,local,cache_only=True,product=product),expected)
            self.assertEqual(calls,['123'])
            self.assertEqual(product.raw,expected['raw'])
            self.assertIsNot(service.product_facts(cfg),product)
            cfg['handlers']['metadata'] = 'fixture.wrong_metadata'
            for cache_only in (True,False):
                with self.assertRaises(CatalogError) as error:
                    service.candidate(params,local,cache_only=cache_only,product=product)
                self.assertEqual(error.exception.code,'config_invalid')
                self.assertIn('fixture.wrong_metadata',str(error.exception))
                self.assertIsNot(service.product_facts(cfg),product)
            cfg['handlers']['metadata'] = 'fixture.invalid_metadata'
            with self.assertRaises(CatalogError) as error:
                service.candidate(params,local,cache_only=True,product=product)
            self.assertEqual(error.exception.code,'response_invalid')
            self.assertIsNot(service.product_facts(cfg),product)
        self.assertEqual(self.db_state(),before)
        for network in self.network: network.assert_not_called()

    def test_metadata_handler_facts_are_isolated_between_requests(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from backend.extensions.catalog import handlers
        from backend.extensions.catalog.product_facts import ProductFacts
        service = self.svc.metadata
        cfg = service.registry.get('apple')
        params = dict(provider='apple',field='identifiers',url='123')
        local = self.svc.metadata_context({'albumId':'album','field':'identifiers'},include_tracks=True)
        expected = service.candidate(params,local,cache_only=True)
        native = handlers.resolve_handler('apple.metadata')
        barrier = Barrier(2,timeout=10)
        def custom(service,cfg,url,local,*,refresh=False,cache_only=False):
            product = service.product_facts(cfg)
            barrier.wait()
            self.assertIs(service.product_facts(cfg),product)
            return native(service,cfg,url,local,refresh=refresh,cache_only=cache_only)
        def read(product):
            result = service.candidate(params,local,cache_only=True,product=product)
            self.assertIsNot(service.product_facts(cfg),product)
            self.assertEqual(product.raw,result['raw'])
            return result
        before = self.db_state()
        with patch.dict(handlers._HANDLERS), patch.dict(cfg['handlers']):
            handlers.register_handler('fixture.concurrent_metadata',custom)
            cfg['handlers']['metadata'] = 'fixture.concurrent_metadata'
            first,second = ProductFacts(cfg),ProductFacts(cfg)
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(list(pool.map(read,(first,second))),[expected,expected])
            self.assertIsNot(first.data,second.data)
            self.assertEqual(first.data,second.data)
        self.assertEqual(self.db_state(),before)
        for network in self.network: network.assert_not_called()

    def test_single_field_fetch_shares_native_match_and_isrc_facts(self):
        self.cache.save('apple','123','jp','en-US',json.dumps(self.en))
        from backend.extensions.catalog import handlers
        from backend.extensions.catalog.product_facts import TrackMapping
        before = self.db_state()
        raw = self.cache.load(*('apple','123','jp','ja'))[0].decode('utf-8')
        decoder = Mock(wraps=handlers.resolve_handler('json.decode'))
        with patch.dict(handlers._HANDLERS, {'json.decode': decoder}), \
             patch('backend.extensions.catalog.apple.json.loads', wraps=json.loads) as native_json, \
             patch.object(TrackMapping,'facts',autospec=True,side_effect=TrackMapping.facts) as facts:
            result = self.svc.fetch_metadata(dict(albumId='album',provider='apple',url='123',field='isrc'))
            self.assertEqual(sum(c.args and c.args[0] == raw for c in native_json.call_args_list),1)
            self.assertEqual((decoder.call_count,facts.call_count),(0,2))
        self.assertEqual(result['raw'],raw)
        self.assertEqual(result['cacheOrigin'],'cache')
        self.assertEqual([r['isrc'] for r in result['trackCredits']],[['USABC2512345'],['JPXYZ2512345']])
        self.assertEqual(result['isrcConflicts'],[dict(id='a',title='A',disc=1,track=1,tagIsrc='JPABC2512345',remoteIsrc='USABC2512345')])
        self.assertEqual(self.db_state(),before)
        # The returned payload remains the existing JSON wire contract.
        json.dumps(result)
        for network in self.network: network.assert_not_called()

    def test_interactive_batch_reuses_facts_for_isrc_confirmation(self):
        from backend.extensions.catalog import handlers
        from backend.extensions.catalog.product_facts import TrackMapping
        local = self.svc.metadata_context({'albumId':'album','field':'identifiers'}, include_tracks=True)
        candidate = self.svc.metadata.candidate({'provider':'apple','url':'123','field':'identifiers'},local,cache_only=True)
        profile = self.svc.policy()
        profile['track']['composer'] = profile['track']['isrc'] = ['apple']
        decoder = Mock(wraps=handlers.resolve_handler('json.decode'))
        before = self.db_state()
        with patch.object(self.svc.metadata, 'candidate', return_value=candidate) as fetch, \
             patch.dict(handlers._HANDLERS, {'json.decode': decoder}), \
             patch.object(TrackMapping, 'facts', autospec=True, side_effect=TrackMapping.facts) as facts:
            result = self.svc.batch_metadata({'albumId':'album','scope':'track'}, profile=profile, only_fields=['composer','isrc'])
            self.assertEqual((fetch.call_count, decoder.call_count, facts.call_count), (1, 1, 2))
        self.assertEqual(result['missing'], {})
        self.assertEqual(result['isrcConflicts'], [dict(id='a',title='A',disc=1,track=1,tagIsrc='JPABC2512345',remoteIsrc='USABC2512345',provider='apple')])
        self.assertEqual(self.db_state(), before)
        for network in self.network: network.assert_not_called()

    def test_bulk_fields_share_decoded_product_and_track_facts(self):
        from backend.extensions.catalog import handlers
        from backend.extensions.catalog.product_facts import TrackMapping
        local = self.svc.metadata_context({'albumId':'album','field':'identifiers'}, include_tracks=True)
        candidate = self.svc.metadata.candidate({'provider':'mora','url':self.mora,'field':'identifiers'},local,cache_only=True)
        before = self.db_state()
        decoder = handlers.resolve_handler('mora.decode')
        with patch.dict(handlers._HANDLERS, {'mora.decode': Mock(wraps=decoder)}), \
             patch.object(TrackMapping, 'facts', autospec=True, side_effect=TrackMapping.facts) as facts:
            decode = handlers._HANDLERS['mora.decode']
            result = self.svc._batch_metadata({'albumId':'album','scope':'track'}, cache_only=True,
                cached_candidates={'mora':candidate},only_fields=['composer','lyricist','producer'])
            self.assertEqual(decode.call_count,1)
            self.assertEqual(facts.call_count,2)
        self.assertEqual(result['missing'],{})
        self.assertEqual([row['composer'] for row in result['results']['composer']['trackCredits']], [['Remote C'],['Remote C2']])
        self.assertEqual([row['lyricist'] for row in result['results']['lyricist']['trackCredits']], [['Remote L'],['Remote L2']])
        self.assertEqual([row['producer'] for row in result['results']['producer']['trackCredits']], [['P','Q'],['Remote P2']])
        self.assertEqual(self.db_state(),before)
        for network in self.network: network.assert_not_called()

    def test_invalid_manifest_preserves_stored_association_and_other_cache(self):
        from backend.extensions.catalog.registry import ProviderRegistry
        registry = self.svc.metadata.registry
        path = registry.path/'apple.json'; original = path.read_bytes()
        before = self.db_state(); expected = self.svc.fill_list({})
        path.write_text('{')
        try:
            self.svc.reload_providers({})
            fresh = ProviderRegistry(registry.path)
            self.assertNotIn('apple', fresh.configs)
            with patch.object(self.svc.metadata, 'registry', fresh):
                result = self.svc.fill_list({})
                rows = {a['albumId']:a for a in result['albums']}
                album = rows['album']
                self.assertEqual(album['status'], {'apple':'error','mora':'cached','qobuz':'bound'})
                self.assertEqual(rows['unlinked']['status']['apple'], 'unbound')
                self.assertEqual(album['storedIdentifiers']['apple']['id'], '123')
                self.assertIn('apple', album['cacheErrors'])
                self.assertEqual(next(p for p in result['providerDetails'] if p['id']=='apple'),
                                 dict(id='apple',label='apple',enabled=False,storedOnly=True))
                ctx = self.svc.metadata_context({'albumId':'album','field':'identifiers'})
                self.assertIn('apple',ctx['storedOnlyProviders'])
                self.assertNotIn('apple',ctx['links'])
                self.assertEqual(ctx['identifiers']['apple'],album['storedIdentifiers']['apple'])
                self.assertEqual(self.db_state(), before)
                self.assertEqual(path.read_text(),'{')
        finally:
            path.write_bytes(original); self.svc.reload_providers({})
        self.assertEqual(self.svc.fill_list({}), expected)
        self.assertEqual(self.db_state(), before)

    def test_unconfigured_association_does_not_become_batch_source(self):
        from backend.extensions.catalog.registry import ProviderRegistry
        registry = self.svc.metadata.registry
        save_identifiers(self.lib, 'album', normalize_links({'ototoy':'1266083'}, registry))
        path = registry.path/'ototoy.json'; original = path.read_bytes()
        before = self.db_state(); expected = self.svc.fill_list({})
        path.write_text('{')
        try:
            registry.reload()
            for current in (registry, ProviderRegistry(registry.path)):
                with patch.object(self.svc.metadata, 'registry', current):
                    result = self.svc.fill_list({})
                    self.assertEqual(result['providerDetails'], expected['providerDetails'])
                    album = next(a for a in result['albums'] if a['albumId']=='album')
                    prior = next(a for a in expected['albums'] if a['albumId']=='album')
                    self.assertEqual(album['status'], prior['status'])
                    self.assertEqual(album['counts'], prior['counts'])
                    self.assertEqual(album['cacheErrors'], prior['cacheErrors'])
                    ctx = self.svc.metadata_context({'albumId':'album','field':'identifiers'})
                    self.assertIn('ototoy', ctx['storedOnlyProviders'])
                    self.assertEqual(album['storedIdentifiers']['ototoy'], ctx['identifiers']['ototoy'])
                    self.assertNotIn('ototoy', ctx['providers'])
                    self.assertEqual(self.db_state(), before)
        finally:
            path.write_bytes(original); registry.reload()
        self.assertEqual(self.svc.fill_list({}), expected)
        self.assertEqual(self.db_state(), before)

    def test_cached_isrc_capability_failure_keeps_other_sources_and_write_guard(self):
        from backend.extensions.catalog import handlers
        registry = self.svc.metadata.registry
        cfg = {'id':'fixture','label':'Fixture Catalog','enabled':True,
               'api':{'baseUrl':'https://example.invalid',
                      'search':{'path':'/search','items':'results','fields':{'catalog':'id','title':'title'}},
                      'metadata':{'path':'/albums/$id','fields':{'catalog':'id','title':'title'}}},
               'response':{'albumRoot':'$.album','tracksRoot':'$.tracks','trackAttributes':'$'},
               'mapping':{'album':{'record_label':'label'},'track':{'isrc':'isrc'}},
               'matching':{'remoteTrack':{'id':'id','title':'title','positionHandler':'qobuz.position','isrc':'isrc'}}}
        (registry.path/'fixture.json').write_text(json.dumps(cfg)); registry.reload()
        save_identifiers(self.lib,'album',normalize_links({'fixture':'r1'},registry))
        self.cache.save('fixture','r1','','',json.dumps({'album':{'id':'r1','title':'Album','label':'Fixture label'},
            'tracks':[{'id':'1','title':'A','media_number':1,'track_number':1,'isrc':'USABC2512345'}]}))
        profile = self.svc.policy(); profile['album']['record_label'].insert(0,'fixture')
        self.svc.save_settings({'profile':profile})
        before = self.db_state(); expected = self.svc.fill_list({}); normal = self.preview()
        self.assertTrue(any(w['field']=='record_label' and w['source']=='fixture' for w in normal['writes']))
        real_import = handlers.import_module
        def unavailable(module, *args, **kwargs):
            if module.endswith('qobuz_provider.product'):
                raise ModuleNotFoundError('injected optional position implementation unavailable')
            return real_import(module,*args,**kwargs)
        with patch.object(handlers,'import_module',side_effect=unavailable):
            registry.reload()
            result = self.svc.fill_list({})
            album = next(a for a in result['albums'] if a['albumId']=='album')
            # The missing Qobuz product implementation now also owns Qobuz input validation.
            self.assertEqual(album['status'], {'apple':'cached','mora':'cached','qobuz':'error','fixture':'cached'})
            self.assertEqual(set(album['cacheErrors']), {'qobuz'})
            self.assertIn('optional position implementation', album['cacheErrors']['qobuz'])
            self.assertEqual(set(album['isrcErrors']), {'fixture'})
            self.assertIn('optional position implementation',album['isrcErrors']['fixture'])
            plan = self.preview()
            self.assertEqual(plan['isrcErrors'], album['isrcErrors'])
            self.assertTrue(any(w['field']=='record_label' and w['source']=='mora' for w in plan['writes']))
            self.assertTrue(any(w['source']=='apple' for w in plan['writes']))
            self.assertFalse(any(w['source']=='fixture' for w in plan['writes']))
            self.assertEqual(plan['counts'], normal['counts'])
            self.assertTrue(any(row['provider']=='apple' for row in plan['isrcConflicts']))
            with self.assertRaisesRegex(ValueError,'重新预览'):
                self.apply(normal,confirmIsrc=True)
            with self.assertRaisesRegex(ValueError,'ISRC 不一致'):
                self.apply(plan)
            self.assertEqual(self.db_state(),before)
        self.assertEqual(self.svc.fill_list({}),expected)
        self.assertEqual(self.preview(),normal)
        self.assertEqual(self.db_state(),before)
        # The actual handler may also fail after a successful import.
        with patch('backend.extensions.qobuz_provider.product.track_pos',side_effect=RuntimeError('position execution failed')):
            album = next(a for a in self.svc.fill_list({})['albums'] if a['albumId']=='album')
            self.assertIn('position execution failed',album['isrcErrors']['fixture'])
            self.assertEqual(album['status']['fixture'],'cached')
            self.assertEqual(album['counts'],next(a for a in expected['albums'] if a['albumId']=='album')['counts'])
            self.assertEqual(self.db_state(),before)
        # A verified plan may still commit unaffected fields from a healthy source.
        with patch.object(handlers,'import_module',side_effect=unavailable):
            plan = self.preview()
            committed = self.apply(plan,applyFields={'album':['record_label'],'track':[]})
            self.assertEqual(committed['counts'], {'album':1,'track':0})
        with self.lib.database.connect() as c:
            overlay = get_meta(c,'album')
            self.assertEqual(overlay['meta']['record_label'],'Mora Label')
            self.assertEqual(overlay['sources']['record_label'],'mora')
        self.assertEqual(self.db_state()[1:], before[1:])
        for network in self.network: network.assert_not_called()

    def test_invalid_cache_is_read_failure_not_missing(self):
        from backend.extensions.qobuz_provider.catalog_cache import scope
        _, raw, ctx = response('Qobuz intro')
        adapter = self.svc.metadata.adapter('qobuz')
        adapter.connection.save_settings(CFG)
        adapter.cache.save(CFG, AID, raw, ctx)
        self.cache.save(*('apple','123','jp','ja'), '{broken')
        self.cache.save('qobuz', AID, scope(CFG), '', b'broken', ctx)
        before = self.db_state()
        album = next(a for a in self.svc.fill_list({})['albums'] if a['albumId']=='album')
        self.assertEqual(album['status'], {'apple':'error','mora':'cached','qobuz':'error'})
        self.assertEqual(set(album['cacheErrors']), {'apple','qobuz'})
        self.assertEqual(self.db_state(), before)
        for network in self.network: network.assert_not_called()

    def test_missing_shared_match_module_reports_error_and_restores_existing_cache(self):
        import os
        import shutil
        import subprocess
        import sys
        root = Path(__file__).resolve().parents[3]
        _, raw, ctx = response('Qobuz intro')
        adapter = self.svc.metadata.adapter('qobuz')
        adapter.connection.save_settings(CFG)
        adapter.cache.save(CFG, AID, raw, ctx)
        before = self.db_state()
        expected = next(a for a in self.svc.fill_list({})['albums'] if a['albumId']=='album')
        self.assertEqual(expected['status'], {p:'cached' for p in ('apple','mora','qobuz')})
        code = r"""
import json, sys
from pathlib import Path
from backend.library.service import Library
from backend.extensions.online_metadata_manager.service import MetadataManager
from unittest.mock import patch
lib = Library(Path(sys.argv[1]), Path(sys.argv[2]))
with patch('socket.create_connection', side_effect=AssertionError('network forbidden')), patch('socket.socket.connect', side_effect=AssertionError('network forbidden')), patch('socket.socket.connect_ex', side_effect=AssertionError('network forbidden')):
    rows = MetadataManager(lib).fill_list({})['albums']
    print(json.dumps(next(a for a in rows if a['albumId']=='album'), ensure_ascii=False))
"""
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            shutil.copytree(root/'backend', target/'backend', ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            shutil.copytree(root/'contracts', target/'contracts')
            module = target/'backend/extensions/catalog/release_match.py'
            original = module.read_bytes()
            def run():
                result = subprocess.run([sys.executable, '-B', '-c', code, str(self.lib.data), str(self.lib.settings.config_file)],
                                        cwd=target, env={**os.environ, 'PYTHONPATH':str(target)},
                                        capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
                return json.loads(result.stdout)
            module.unlink()
            failed = run()
            self.assertEqual(failed['status'], {p:'error' for p in ('apple','mora','qobuz')})
            self.assertTrue(all('release_match' in message for message in failed['cacheErrors'].values()))
            self.assertEqual(failed['links'], expected['links'])
            self.assertEqual(self.db_state(), before)
            module.write_bytes(original)
            self.assertEqual(run(), expected)
            self.assertEqual(self.db_state(), before)
            # A known missing implementation is visible in the batch list, not a hidden column.
            mora = module.with_name('mora.py')
            mora_original = mora.read_bytes()
            mora.unlink()
            failed = run()
            self.assertEqual(failed['status'], {'apple':'cached','mora':'error','qobuz':'cached'})
            self.assertIn('mora', failed['cacheErrors']['mora'])
            self.assertEqual(failed['links'], expected['links'])
            self.assertEqual(self.db_state(), before)
            mora.write_bytes(mora_original)
            self.assertEqual(run(), expected)

    def test_adopted_tag_values_count_as_saved_without_changing_source_policy(self):
        fields={'album':[],'track':['composer','isrc']}
        before=self.preview(fields)
        self.assertEqual({w['field']:w['value'] for w in before['writes'] if w['trackId']=='a'},
                         {'composer':['Remote C'],'isrc':['USABC2512345']})
        from backend.metadata.track import save_changes
        meta={'lyricist':[],'composer':['Tag C'],'isrc':['JPABC2512345']}
        sources={'lyricist':'custom','composer':'tag','isrc':'tag'}
        with self.lib.database.connect() as c:
            save_changes(c,'album',[dict(id='a',meta=meta,sources=sources)])
        after=self.preview(fields)
        self.assertFalse(any(w['trackId']=='a' for w in after['writes']))
        self.assertFalse(any(w.get('trackId')=='a' for w in after['skipped']))
        with self.lib.database.connect() as c:self.assertEqual(saved(c,'a')['sources'],sources)
        self.assertEqual(self.svc.policy()['track']['isrc'][0],'apple')
        self.assertEqual(self.svc.policy()['track']['composer'][0],'mora')

    def test_isrc_mismatch_uses_original_tags_and_saved_values_only(self):
        from backend.library.sources import MORA_ISRC
        from backend.metadata.track import save_changes, put
        cases = [
            ('different', [('ISRC','JPABC2512345')], ['USABC2512345'], True),
            ('mora', [(MORA_ISRC.upper(),'JP-ABC-25-12345')], ['USABC2512345'], True),
            ('same', [('ISRC','jp-abc-25-12345')], ['JPABC2512345'], False),
            ('priority', [(MORA_ISRC,'JPABC2512345'),('ISRC','USABC2512345')], ['JPABC2512345'], False),
            ('fallback', [(MORA_ISRC,'invalid'),('ISRC','JPABC2512345')], ['USABC2512345'], True),
            ('missing-tag', [], ['USABC2512345'], False),
            ('invalid-tag', [('ISRC','invalid')], ['USABC2512345'], False),
            ('ambiguous-tag', [('ISRC','JPABC2512345'),('ISRC','JPABC2512346')], ['USABC2512345'], False),
            ('missing-saved', [('ISRC','JPABC2512345')], None, False),
            ('empty-saved', [('ISRC','JPABC2512345')], [], False),
            ('invalid-saved', [('ISRC','JPABC2512345')], ['invalid'], False),
        ]
        with self.lib.database.connect() as c:
            for tid,tags,values,_ in cases:
                self.lib.indexer.index_track(c,local(tid,tid,1,tags,album=tid))
                if values is not None:
                    # Include a malformed stored value to verify the read-only filter.
                    put(c,tid,{'meta':{'isrc':values},'sources':{'isrc':'custom'}})
            self.lib.indexer.index_track(c,local('second','Second',2,[(MORA_ISRC,'JPABC2512345')],album='different'))
            save_changes(c,'different',[{'id':'second','meta':{'isrc':['USABC2512345']},'sources':{'isrc':'apple'}}])
        before=self.db_state()
        def listed():
            return {a['albumId']:a for a in self.svc.fill_list({})['albums']}
        results=listed()
        for tid,_,_,expected in cases:
            self.assertEqual(results[tid]['isrcMismatchCount'], 2 if tid=='different' else int(expected), tid)
            self.assertFalse(results[tid]['links'])
        # The differing remote candidate in the fixture is not yet saved.
        self.assertEqual(results['album']['isrcMismatchCount'],0)
        self.assertEqual(self.db_state(),before)
        with self.lib.database.connect() as c:
            save_changes(c,'different',[{'id':tid,'meta':{'isrc':['JPABC2512345']},'sources':{'isrc':'custom'}} for tid in ('different','second')])
        self.assertEqual(listed()['different']['isrcMismatchCount'],0)
        for network in self.network: network.assert_not_called()

    def test_provider_isrc_diagnostics_independent_of_tags_saved_and_policy(self):
        import hashlib
        from backend.metadata.track import save_changes
        self.svc.metadata.adapter('qobuz').connection.save_settings(CFG)
        data, _, ctx = response()
        data['tracks']['items'] = [dict(id=12,title='A',track_number=1,media_number=1,duration=100,isrc='GBABC2512345'),
                                  dict(id=13,title='B',track_number=2,media_number=1,duration=100,isrc='JP-XYZ-25-12345')]
        data['tracks_count'] = data['tracks']['total'] = 2
        def cache():
            raw=json.dumps(data).encode();ctx['catalog_sha256']=hashlib.sha256(raw).hexdigest()
            self.svc.metadata.adapter('qobuz').cache.save(CFG,AID,raw,ctx)
        def listed():
            return next(a for a in self.svc.fill_list({})['albums'] if a['albumId']=='album')
        cache()
        profile=self.svc.policy();profile['track']['isrc']=['apple']
        self.svc.save_settings({'profile':profile})
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?',('[]','a'))
        before=self.db_state()
        a=listed()
        self.assertEqual((a['isrcMismatchCount'],a['tagIsrcMismatchCount'],a['providerIsrcMismatchCount']),(1,0,1))
        self.assertNotIn('isrcDiagnostics',a)
        self.assertEqual(self.preview({'album':[],'track':[]})['isrcDiagnostics'],[dict(id='a',title='A',disc=1,track=1,tagIsrc='',savedIsrc='',savedSource=None,
             providers={'apple':'USABC2512345','qobuz':'GBABC2512345'},tagMismatch=False,providerMismatch=True)])
        self.assertEqual(self.db_state(),before)
        # One track, two conflict types: union count remains one.
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?',(json.dumps([('ISRC','GBABC2512345')]),'a'))
            save_changes(c,'album',[{'id':'a','meta':{'isrc':['USABC2512345']},'sources':{'isrc':'apple'}}])
        a=listed();self.assertEqual((a['isrcMismatchCount'],a['tagIsrcMismatchCount'],a['providerIsrcMismatchCount']),(1,1,1))
        detail=self.preview({'album':[],'track':[]})['isrcDiagnostics']
        self.assertTrue(detail[0]['tagMismatch'] and detail[0]['providerMismatch'])
        data['tracks']['items'][0]['isrc']='us-abc-25-12345';cache()
        self.assertEqual(listed()['providerIsrcMismatchCount'],0)
        data['tracks']['items'][0]['isrc']='invalid';cache()
        self.assertEqual(listed()['providerIsrcMismatchCount'],0)
        data['tracks']['items'][0].update(isrc='GBABC2512345',duration=200);cache()
        self.assertEqual(listed()['providerIsrcMismatchCount'],0)
        for network in self.network: network.assert_not_called()

    def test_registered_provider_participates_by_source_policy_and_mapping(self):
        from copy import deepcopy
        from backend.core.json_store import atomic_json
        registry=self.svc.metadata.registry
        cfg=deepcopy(registry.get('apple'));cfg.update(id='another-catalog',label='Another catalog')
        cfg['matching']['remoteTrack'].pop('isrc')
        cfg['mapping']['track']['isrc']='recordingCode'
        path=registry.path/'another-catalog.json'
        atomic_json(path,cfg);registry.reload()
        save_identifiers(self.lib,'album',normalize_links({'another-catalog':'123'}, self.svc.metadata.registry))
        data=apple_response([apple_song('1','A',1,recordingCode='GBABC2512345'),apple_song('2','B',2,recordingCode='JPXYZ2512345')])
        self.cache.save('another-catalog','123','jp','ja',json.dumps(data))
        profile=self.svc.policy();profile['track']['isrc']=['apple','another-catalog'];self.svc.save_settings({'profile':profile})
        def listed(): return next(a for a in self.svc.fill_list({})['albums'] if a['albumId']=='album')
        self.assertEqual(listed()['providerIsrcMismatchCount'],1)
        detail=self.preview({'album':[],'track':[]})['isrcDiagnostics'][0]
        self.assertEqual(detail['providers'],{'apple':'USABC2512345','another-catalog':'GBABC2512345'})
        profile=self.svc.policy();profile['track']['isrc']=['apple'];self.svc.save_settings({'profile':profile})
        self.assertEqual(listed()['providerIsrcMismatchCount'],0)
        # Source Policy limits batch diagnostics; explicit product preview remains available.
        from backend.extensions.catalog.track_credits import isrc_preview
        result={'raw':json.dumps(data),'catalogs':['123'],'url':'123'}
        with self.lib.database.connect() as c:
            from backend.metadata.track import album_rows
            self.assertEqual(isrc_preview(self.svc.metadata,'another-catalog',result,album_rows(c,'album'))['productTracks'][0]['isrc'],'GBABC2512345')
        for network in self.network: network.assert_not_called()

    def test_partial_uses_consistent_cached_core_counts_and_refreshes(self):
        def row(aid='album'):
            return next(a for a in self.svc.fill_list({})['albums'] if a['albumId']==aid)

        before = self.db_state()
        self.assertEqual((row()['partial'], row()['remoteTrackCount']), (False, 2))
        self.assertEqual((row('unlinked')['partial'], row('unlinked')['remoteTrackCount']), (False, None))
        self.assertEqual(self.db_state(), before)
        # A mismatched release is not evidence of a partial album.
        self.mora_data['trackList'].append(dict(musicId='3', title='C', trackNo=3, duration=100))
        self.cache_mora()
        self.assertEqual((row()['partial'], row()['remoteTrackCount']), (False, None))
        save_identifiers(self.lib,'album',normalize_links({'apple':None}, self.svc.metadata.registry))
        before = self.db_state()
        result = row()
        self.assertEqual((result['partial'], result['tracks'], result['remoteTrackCount']), (True, 2, 3))
        self.assertEqual(result['status'], {'apple':'unbound','mora':'cached','qobuz':'bound'})
        self.assertEqual(self.db_state(), before)
        # The same cached evidence is re-evaluated after a local rescan.
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c,local('d','D',3))
        self.assertEqual((row()['partial'],row()['remoteTrackCount']), (False,3))
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c,local('e','E',4))
        self.assertFalse(row()['partial'])
        save_identifiers(self.lib,'album',normalize_links({'mora':None}, self.svc.metadata.registry))
        self.assertEqual((row()['partial'],row()['remoteTrackCount']), (False,None))
        for network in self.network: network.assert_not_called()

    def test_partial_ignores_incomplete_and_non_policy_candidates(self):
        save_identifiers(self.lib,'album',normalize_links({'mora':None}, self.svc.metadata.registry))
        broken = apple_response([apple_song('1','A',1)])
        broken['data'][0]['attributes']['trackCount'] = 4
        broken['data'][0]['relationships']['tracks']['next'] = '/next'
        self.cache.save(*('apple','123','jp','ja'),json.dumps(broken))
        pid = '1266083'
        from backend.extensions.catalog.ototoy import BASE, MARKER
        data = {'album':{'og:url':f'{BASE}/_/default/p/{pid}', 'og:title':'Album / Artist on OTOTOY Music Store',
                         'og:description':MARKER+' description'},
                'track_response':{'result':'OK','count':3,'tracks':[
                    dict(pcode=pid,code=str(i),title=f'Song {i}',ptitle='Album',aname='Artist',track_num=str(i)) for i in range(1,4)]}}
        self.cache.save(*cache_key('ototoy',pid),json.dumps(data))
        save_meta(self.lib,'album',{}, {},identifier_changes=normalize_links({'ototoy':pid}, self.svc.metadata.registry))
        # Confirm this is a usable manual cache with a larger count.
        manual = self.svc.fetch_metadata({'albumId':'album','provider':'ototoy','field':'description','url':pid})
        self.assertEqual((manual['tracks'],manual['cacheOrigin']),(3,'cache'))
        before = self.db_state()
        result = next(a for a in self.svc.fill_list({})['albums'] if a['albumId']=='album')
        self.assertFalse(result['partial'])
        self.assertIsNone(result['remoteTrackCount'])
        self.assertEqual(result['status'],{'apple':'bound','mora':'unbound','qobuz':'bound'})
        self.assertNotIn('ototoy',result['links'])
        self.assertEqual(self.db_state(),before)
        for network in self.network: network.assert_not_called()

    def test_preview_conflicts_require_confirmation_only_for_selected_sources(self):
        from backend.library.sources import MORA_ISRC
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?', (json.dumps([(MORA_ISRC,'jp-abc-25-12345'),('ISRC','USABC2512345')]), 'a'))
        before = self.db_state()
        plan = self.preview({'album':['description','record_label'],'track':['isrc']})
        self.assertEqual([(t['id'],t['provider'],t['tagIsrc'],t['remoteIsrc']) for t in plan['isrcConflicts']], [('a','apple','JPABC2512345','USABC2512345')])
        self.assertEqual(self.db_state(),before)
        for invalid in (None,False,1,'true'):
            with self.assertRaisesRegex(ValueError,'ISRC 不一致'):
                self.apply(plan, confirmIsrc=invalid)
            self.assertEqual(self.db_state(),before)
        # A selected field sourced only from mora does not adopt Apple.
        self.assertEqual(self.apply(plan,applyFields={'album':['record_label'],'track':[]})['counts'],{'album':1,'track':0})
        plan=self.preview({'album':[],'track':['isrc']})
        self.apply(plan,confirmIsrc=True)
        with self.lib.database.connect() as c: self.assertEqual(saved(c,'a')['meta']['isrc'],['USABC2512345'])
        for network in self.network: network.assert_not_called()

    def test_qobuz_album_only_preview_checks_isrc_and_signature(self):
        import hashlib
        data,raw,ctx=response('Qobuz intro')
        data['tracks']['items'][0].update(title='A', duration=100, isrc='GBABC2512345')
        raw=json.dumps(data).encode();ctx['catalog_sha256']=hashlib.sha256(raw).hexdigest()
        self.svc.metadata.adapter('qobuz').connection.save_settings(CFG)
        self.svc.metadata.adapter('qobuz').cache.save(CFG,AID,raw,ctx)
        plan=self.preview({'album':['description'],'track':[]})
        self.assertEqual([w['source'] for w in plan['writes']],['qobuz'])
        self.assertEqual([(t['provider'],t['remoteIsrc']) for t in plan['isrcConflicts']],[('qobuz','GBABC2512345')])
        before=self.db_state()
        with self.assertRaisesRegex(ValueError,'ISRC 不一致'): self.apply(plan)
        self.assertEqual(self.db_state(),before)
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?',(json.dumps([('ISRC','GBABC2512345')]),'a'))
        with self.assertRaisesRegex(ValueError,'重新预览'): self.apply(plan,confirmIsrc=True)
        plan=self.preview({'album':['description'],'track':[]})
        self.assertEqual(plan['isrcConflicts'],[])
        self.apply(plan)
        for network in self.network: network.assert_not_called()

    def test_preview_no_conflict_for_equal_or_missing_original_isrc(self):
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?', (json.dumps([('ISRC','us-abc-25-12345')]),'a'))
        plan=self.preview({'album':[],'track':['isrc']})
        self.assertEqual(plan['isrcConflicts'],[])
        self.apply(plan)

    def test_raw_tags_do_not_skip_fill_from_configured_provider(self):
        fields={'album':[],'track':['composer','isrc']}
        self.assertNotIn('isrc',self.lib.tracks.track('a')['track_meta']['meta'])
        plan=self.preview(fields)
        self.assertEqual({(w['trackId'],w['field']):(w['value'],w['source']) for w in plan['writes']}, {
            ('a','composer'):(['Remote C'],'mora'),('a','isrc'):(['USABC2512345'],'apple'),
            ('b','isrc'):(['JPXYZ2512345'],'apple')})
        self.apply(plan, confirmIsrc=True)
        with self.lib.database.connect() as c:
            a=saved(c,'a'); b=saved(c,'b')
            self.assertEqual(a['meta']['isrc'],['USABC2512345'])
            self.assertEqual(a['sources']['isrc'],'apple')
            self.assertEqual(a['meta']['composer'],['Remote C'])
            self.assertEqual(a['sources']['composer'],'mora')
            self.assertEqual(b['meta']['composer'],['Keep C'])
        self.assertEqual(self.lib.tracks.track('a')['track_meta']['meta']['isrc'],['USABC2512345'])
        self.assertEqual(self.preview(fields)['writes'],[])
        for network in self.network: network.assert_not_called()

    def test_stale_preview_and_missing_field_scope_are_atomic(self):
        plan = self.preview()
        self.cache.save('apple','123','jp','en-US',json.dumps(self.en))
        before = self.db_state()
        with self.assertRaisesRegex(ValueError,'重新预览'): self.apply(plan)
        self.assertEqual(self.db_state(),before)
        plan = self.preview()
        with self.assertRaises(ValueError): self.apply(plan,applyFields={'album':['release_date'],'track':[]})
        self.assertEqual(self.db_state(),before)
        self.assertTrue(any(w['field']=='genre' and w['value']==['Rock'] for w in plan['writes']))
        save_identifiers(self.lib,'album',normalize_links({'mora':None}, self.svc.metadata.registry))
        before = self.db_state()
        with self.assertRaisesRegex(ValueError,'重新预览'): self.apply(plan)
        self.assertEqual(self.db_state(),before)
        for network in self.network: network.assert_not_called()

    def test_concurrent_manual_save_prevents_overwrite(self):
        plan=self.preview()
        save_meta(self.lib,'album',{'copyright':'Keep','record_label':'Manual label'},
                  {'copyright':'custom','record_label':'custom'})
        before=self.db_state()
        with self.assertRaisesRegex(ValueError,'重新预览'): self.apply(plan)
        self.assertEqual(self.db_state(),before)
        next_plan=self.preview()
        self.assertFalse(any(w['field']=='record_label' for w in next_plan['writes']))
        self.apply(next_plan, confirmIsrc=True)
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'album')['meta']['record_label'],'Manual label')

    def test_qobuz_cache_and_no_performers_extraction(self):
        data,raw,ctx=response('Qobuz intro')
        self.svc.metadata.adapter('qobuz').connection.save_settings(CFG)
        self.svc.metadata.adapter('qobuz').cache.save(CFG,AID,raw,ctx)
        plan=self.preview()
        self.assertEqual(plan['status']['qobuz'],'cached')
        self.assertEqual(next(w['value'] for w in plan['writes'] if w['field']=='description'),'Qobuz intro')
        save_identifiers(self.lib,'album',normalize_links({'mora':None}, self.svc.metadata.registry))
        plan=self.preview()
        self.assertFalse(any(w['field'] in ('composer','lyricist','arranger','record_label') for w in plan['writes']))
        from backend.extensions.catalog.track_credits import mapped_rows
        from backend.extensions.catalog.product_facts import ProductFacts
        q={'raw':json.dumps({'tracks':{'items':[{'id':1,'title':'A','performers':'X, Arranger - Y, Lyricist - Z, Producer','composer':{'name':'Z'}}]}})}
        for field in ('lyricist','arranger','producer','release_date'):
            self.assertEqual(list(mapped_rows(ProductFacts(self.svc.metadata.registry.get('qobuz'),q['raw']),[],field))[0]['values'],[])
        self.assertEqual(list(mapped_rows(ProductFacts(self.svc.metadata.registry.get('qobuz'),q['raw']),[],'composer'))[0]['values'],['Z'])
        for network in self.network: network.assert_not_called()

    def test_preferred_provider_from_active_policy_and_field_support(self):
        profile=self.svc.get_settings({})['profile'];profile['album']['description']=['mora','apple']
        self.svc.save_settings({'profile':profile})
        expected_providers = {
            field:['apple','mora','qobuz','ototoy']
            for field in ('description','track_release_date','copyright','track_copyright')
        }
        for field,expected in [('description','mora'),('track_release_date','apple'),('copyright','apple'),('track_copyright','mora')]:
            data=self.svc.metadata_context({'albumId':'album','field':field})
            self.assertEqual(data['preferredProvider'],expected)
            self.assertEqual(data['providers'],expected_providers[field])
        self.assertEqual(self.svc.get_settings({})['fieldProviders']['track']['arranger'],['mora','tag'])
        profile['track']['arranger']=['qobuz','mora']
        profile['track']['release_date']=['mora','apple','qobuz']
        self.svc.save_settings({'profile':profile})
        self.assertEqual(self.svc.metadata_context({'albumId':'album','field':'track_release_date'})['preferredProvider'],'mora')
        self.assertEqual(self.svc.metadata_context({'albumId':'album','field':'arranger'})['preferredProvider'],'mora')
        self.assertNotIn('preferredProvider',self.svc.metadata_context({'albumId':'album','field':'identifiers'}))

    def test_explicit_tag_source_without_online_providers(self):
        from backend.metadata.repository import identifiers_for
        from backend.metadata.effective import can_read_tags
        from backend.metadata.track import save_changes
        initial_profile=self.svc.policy()
        profile={scope:{field: ['tag'] if can_read_tags(scope, field) else [] for field in fields} for scope,fields in initial_profile.items()}
        self.svc.save_settings({'profile':profile})
        for path in self.svc.metadata.registry.path.glob('*.json'):
            cfg=json.loads(path.read_text());cfg['enabled']=False;path.write_text(json.dumps(cfg))
        self.svc.reload_providers({})
        tags=[('COMPOSER','Local C'),('ISRC','JPABC2512345'),('LYRICIST','Local L'),('ARRANGER','Local A'),('PRODUCER','Local P'),('GENRE','Rock')]
        with self.lib.database.connect() as c:c.execute('UPDATE tracks SET tags=? WHERE id=?',(json.dumps(tags),'c'))
        before=self.db_state()
        context=self.svc.metadata_context({'albumId':'unlinked','field':'isrc'})
        self.assertEqual(context['providers'],['tag']);self.assertEqual(context['preferredProvider'],'tag')
        self.assertTrue(next(p for p in context['providerDetails'] if p['id']=='tag')['localSource'])
        self.assertEqual(self.svc.metadata_context({'albumId':'unlinked','field':'identifiers'})['providers'],[])
        for field,key in [('track_genre','genre'),('isrc','isrc')]:
            data=self.svc.fetch_metadata({'albumId':'unlinked','field':field,'provider':'tag'})
            self.assertIsNone(data['url']);self.assertNotIn('raw',data);self.assertTrue(data['trackCredits'][0]['matched']);self.assertTrue(data['trackCredits'][0][key])
        data=self.svc.fetch_metadata({'albumId':'unlinked','field':'genre','provider':'tag'})
        self.assertEqual(data['meta'],{'genre':['Rock']})
        data=self.svc.batch_metadata({'albumId':'unlinked','scope':'track'})
        self.assertEqual(data.get('missingProviders',[]),[])
        for result in data['results'].values():
            self.assertEqual(result['source'],'tag');self.assertIsNone(result['productRef'])
        fields={'album':[],'track':['composer','isrc']}
        row=next(r for r in self.svc.fill_list({})['albums'] if r['albumId']=='unlinked')
        self.assertEqual(row['counts'],{'album':1,'track':6});self.assertEqual(row['status'],{});self.assertFalse(row['hasSavedResult'])
        plan=self.svc.fill_preview({'albumId':'unlinked','fields':fields})
        self.assertEqual({w['field']:(w['value'],w['source']) for w in plan['writes']},{'composer':(['Local C'],'tag'),'isrc':(['JPABC2512345'],'tag')})
        self.assertEqual(plan['isrcConflicts'],[]);self.assertEqual(self.db_state(),before)
        self.svc.fill_apply({'albumId':'unlinked','fields':fields,'signature':plan['signature'],
                             'applyFields':{'album':[],'track':['composer']}})
        row=next(r for r in self.svc.fill_list({})['albums'] if r['albumId']=='unlinked')
        self.assertEqual(row['counts'],{'album':1,'track':5});self.assertTrue(row['hasSavedResult'])
        plan=self.svc.fill_preview({'albumId':'unlinked','fields':fields})
        self.svc.fill_apply({'albumId':'unlinked','fields':fields,'signature':plan['signature']})
        row=next(r for r in self.svc.fill_list({})['albums'] if r['albumId']=='unlinked')
        self.assertEqual(row['counts'],{'album':1,'track':4});self.assertEqual(row['status'],{});self.assertTrue(row['hasSavedResult']);self.assertGreater(sum(row['missing'].values()),0)
        # Turning off Tag acquisition keeps saved values and missing-field classification.
        self.svc.save_settings({'profile':initial_profile})
        row=next(r for r in self.svc.fill_list({})['albums'] if r['albumId']=='unlinked')
        self.assertEqual(row['counts'],{'album':0,'track':0})
        self.svc.save_settings({'profile':profile})
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c,'c')['sources'],{'composer':'tag','isrc':'tag'});self.assertEqual(identifiers_for(c,'unlinked'),{})
        self.assertEqual(self.db_state()[2:],before[2:])
        overlay={'composer':['Local C'],'isrc':['JPABC2512345'],'lyricist':['Local L'],'arranger':['Local A'],'producer':['Local P'],'genre':['Rock']}
        sources={k:'tag' for k in overlay}
        save_meta(self.lib,'unlinked',{'genre':['Rock']},{'genre':'tag'})
        with self.lib.database.connect() as c:
            save_changes(c,'unlinked',[dict(id='c',meta=overlay,sources=sources)])
        with self.lib.database.connect() as c:c.execute('UPDATE tracks SET tags=? WHERE id=?',('[]','c'))
        save_meta(self.lib,'unlinked',{'genre':['Rock']},{'genre':'tag'})
        with self.lib.database.connect() as c:
            save_changes(c,'unlinked',[dict(id='c',meta=overlay,sources=sources)])
        with self.lib.database.connect() as c:self.assertEqual(saved(c,'c')['meta'],overlay)
        with self.assertRaises(ValueError):self.svc.fetch_metadata({'albumId':'unlinked','field':'copyright','provider':'tag'})
        with self.assertRaises(ValueError):self.svc.search_metadata({'albumId':'unlinked','field':'composer','provider':'tag'})
        with self.assertRaises(ValueError):self.svc.save_settings({'profile':{**profile,'album':{**profile['album'],'copyright':['tag']}}})
        self.assertNotIn('factoryProfile',self.svc.get_settings({}))
        for network in self.network:network.assert_not_called()

    def test_saved_tag_values_remain_valid_when_original_evidence_changes(self):
        profile={scope:{field:[] for field in fields} for scope,fields in self.svc.policy().items()}
        profile['album']['genre']=['tag'];profile['track']['composer']=['tag'];profile['track']['isrc']=['tag']
        self.svc.save_settings({'profile':profile})
        for path in self.svc.metadata.registry.path.glob('*.json'):
            cfg=json.loads(path.read_text());cfg['enabled']=False;path.write_text(json.dumps(cfg))
        self.svc.reload_providers({})
        def row():
            return next(r for r in self.svc.fill_list({})['albums'] if r['albumId']=='unlinked')
        def store(album, tracks):
            save_meta(self.lib,'unlinked',album,{k:'tag' for k in album})
            with self.lib.database.connect() as c:
                upsert_track(c,'c',{'meta':tracks,'sources':{k:'tag' for k in tracks}})
        # Legacy saves have only a source label, not proof of Tag adoption.
        store({'genre':['Invented']},{'composer':['Invented'],'isrc':['JPABC2512345']})
        before=self.db_state()
        self.assertEqual(row()['counts'],{'album':0,'track':0});self.assertGreater(row()['missing']['album']+row()['missing']['track'],0)
        self.assertEqual(self.db_state(),before)
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?',(json.dumps([['COMPOSER','Local C'],['ISRC','JPXYZ2512345'],['GENRE','Rock'],['GENRE','Pop']]),'c'))
        self.assertGreater(row()['missing']['album']+row()['missing']['track'],0)
        # A valid selected subset of actual album tags is evidence as well.
        store({'genre':['Rock']},{'composer':['Invented'],'isrc':['JPABC2512345']})
        self.assertGreater(row()['missing']['album']+row()['missing']['track'],0)
        store({}, {'composer':['Local C'],'isrc':['JPXYZ2512345']})
        self.assertGreater(row()['missing']['album']+row()['missing']['track'],0)
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?',(json.dumps([['COMPOSER','Changed'],['ISRC','USABC2512345']]),'c'))
        # A changed tag must not invalidate or erase the previously saved value.
        before=self.db_state();self.assertGreater(row()['missing']['album']+row()['missing']['track'],0)
        self.assertEqual(row()['counts'],{'album':0,'track':0});self.assertEqual(self.db_state(),before)
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c,'c'),{'meta':{'composer':['Local C'],'isrc':['JPXYZ2512345']},'sources':{'composer':'tag','isrc':'tag'}})
        for network in self.network:network.assert_not_called()

    def test_tag_order_fallback_and_missing_tag_does_not_clear(self):
        profile=self.svc.get_settings({})['profile'];profile['track']['composer']=['tag','mora'];profile['track']['isrc']=['tag','apple']
        self.svc.save_settings({'profile':profile})
        fields={'album':[],'track':['composer','isrc']}
        plan=self.preview(fields)
        self.assertEqual({(w['trackId'],w['field']):(w['value'],w['source']) for w in plan['writes']},{('a','composer'):(['Tag C'],'tag'),('a','isrc'):(['JPABC2512345'],'tag'),('b','isrc'):(['JPXYZ2512345'],'apple')})
        tag_result=self.svc.fetch_metadata({'albumId':'album','field':'composer','provider':'tag'})
        self.assertEqual(tag_result['trackCredits'][0]['composer'],['Tag C'])
        # Read actual cached product through the shared batch path.
        local_context=self.svc.metadata_context({'albumId':'album','field':'identifiers'},include_tracks=True)
        candidate=self.svc.metadata.candidate({'provider':'mora','field':'identifiers','url':self.mora},local_context,cache_only=True)
        def credits():
            result=self.svc.batch_metadata({'albumId':'album','scope':'track'},cache_only=True,cached_candidates={'mora':candidate},only_fields=['composer'])['results']['composer']
            return {r['id']:r for r in result['trackCredits']}
        rows=credits();self.assertEqual((rows['a']['source'],rows['a']['productRef']),('tag',None));self.assertEqual((rows['b']['source'],rows['b']['productRef']),('mora',self.mora))
        profile['track']['composer']=['mora','tag'];self.svc.save_settings({'profile':profile})
        self.assertEqual(credits()['a']['composer'],['Remote C'])
        self.mora_data['trackList'][0].pop('composer');self.mora_data['trackList'][1].pop('composer');self.cache_mora()
        candidate=self.svc.metadata.candidate({'provider':'mora','field':'identifiers','url':self.mora},local_context,cache_only=True)
        rows=credits();self.assertEqual((rows['a']['source'],rows['a']['composer'],rows['a']['productRef']),('tag',['Tag C'],None))
        self.assertEqual((rows['b']['source'],rows['b']['matched'],rows['b']['fieldResult']['status']),('mora',True,'missing'))
        with self.lib.database.connect() as c:self.assertEqual(saved(c,'b')['meta']['composer'],['Keep C'])
        for network in self.network:network.assert_not_called()

    def test_track_source_order_uses_cached_fallback_per_track(self):
        profile=self.svc.policy()
        profile['track']['composer']=['mora','apple']
        self.svc.save_settings({'profile':profile})
        self.mora_data['trackList'][0].pop('composer')
        self.cache_mora()
        plan=self.preview({'album':[],'track':['composer']})
        self.assertEqual([(w['trackId'],w['value'],w['source']) for w in plan['writes']], [('a',['Apple C'],'apple')])
        self.apply(plan, confirmIsrc=True)
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c,'a')['meta']['composer'],['Apple C'])
            self.assertEqual(saved(c,'a')['sources']['composer'],'apple')
            self.assertEqual(saved(c,'b')['meta']['composer'],['Keep C'])
        for network in self.network: network.assert_not_called()

    def test_configured_track_fallback_uses_per_track_source_and_active_policy(self):
        self.mora_data['trackList'][0]['composer']=''
        self.cache_mora()
        profile=self.svc.policy()
        profile['track']['composer']=['mora','apple']
        self.svc.save_settings({'profile':profile})
        fields={'album':[],'track':['composer']}
        plan=self.preview(fields)
        self.assertEqual([(w['trackId'],w['value'],w['source']) for w in plan['writes']], [('a',['Apple C'],'apple')])
        self.apply(plan, confirmIsrc=True)
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c,'a')['sources']['composer'],'apple')
            self.assertEqual(saved(c,'b')['meta']['composer'],['Keep C'])
        for network in self.network: network.assert_not_called()

    def test_producer_and_track_date_cache_fill_preserves_tags_and_saved_values(self):
        from backend.metadata.track import field_values
        from backend.metadata.effective import track_tags
        self.assertEqual(field_values('release_date',['2024/02/29']),['2024-02-29'])
        self.assertEqual(field_values('release_date',[]),[])
        for invalid in (['2024'],['2023-02-29'],['2024-01'],['2024','2025'],['0000']):
            with self.assertRaises(ValueError): field_values('release_date',invalid)
        self.assertEqual(track_tags(local('x','X',1,[('PRODUCER','P / Q')]))['producer'],['P','Q'])
        fields={'album':[],'track':['producer','release_date']}
        plan=self.preview(fields)
        self.assertEqual({(w['trackId'],w['field']):(w['value'],w['source']) for w in plan['writes']}, {
            ('a','producer'):(['P','Q'],'mora'),('b','producer'):(['Remote P2'],'mora'),
            ('a','release_date'):(['2018-09-12'],'apple')})
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?',(json.dumps([('ARRANGER','Tag arranger'),('PRODUCER','Local producer')]),'b'))
        save_meta(self.lib,'album',{'copyright':'Keep'},{'copyright':'custom'},
                  [{'id':'a','meta':{'lyricist':[],'release_date':['2017-01-02']},'sources':{'lyricist':'custom','release_date':'custom'}}])
        plan=self.preview(fields)
        self.assertEqual([(w['trackId'],w['field'],w['value']) for w in plan['writes']],[('a','producer',['P','Q']),('b','producer',['Remote P2'])])
        self.assertEqual(self.apply(plan)['counts'],{'album':0,'track':2})
        self.assertEqual(self.preview(fields)['writes'],[])
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c,'a')['meta']['release_date'],['2017-01-02'])
            self.assertEqual(saved(c,'b')['meta']['producer'],['Remote P2'])
        self.assertEqual(self.lib.tracks.track('a',True)['track_meta']['meta']['producer'],['P','Q'])
        self.assertEqual(self.lib.tracks.track('b',True)['track_meta']['meta']['producer'],['Remote P2'])
        for network in self.network: network.assert_not_called()

    def test_missing_field_details_identify_scope_track_and_actual_providers(self):
        # Check empty fields, unavailable localized cache, and mixed tag ISRC.
        self.mora_data['trackList'][0].pop('producer', None)
        self.cache_mora()
        fields={'album':['genre'],'track':['producer','genre','isrc','release_date']}
        plan=self.preview(fields)
        skipped={(w['scope'],w.get('trackId'),w['field']):w for w in plan['skipped']}
        self.assertEqual(skipped[('track','a','producer')]['attempts'],[{'provider':'mora','reason':'该商品暂无此信息','status':'missing','code':'field_empty'}])
        self.assertEqual(skipped[('track','a','producer')]['title'],'A')
        self.assertEqual(skipped[('track','a','producer')]['track'],1)
        for key in [('album',None,'genre'),('track','a','genre'),('track','b','genre')]:
            self.assertEqual(skipped[key]['attempts'][0]['provider'],'apple')
        self.assertNotIn(('track','a','isrc'),skipped)
        self.assertEqual(len(plan['skipped'])+len(plan['writes']),sum(plan['missing'].values()))
        save_identifiers(self.lib,'album',normalize_links({'apple':None}, self.svc.metadata.registry))
        plan=self.preview({'album':[],'track':['isrc']})
        self.assertEqual([(w['trackId'],w['attempts']) for w in plan['skipped']],[(tid,[{'provider':'apple','reason':'未关联商品','status':'unavailable','code':'not_linked'}]) for tid in ('a','b')])
        # All fallback attempts appear in configured order, without attributing them to a track.
        plan=self.svc.fill_preview({'albumId':'unlinked','fields':{'album':['description'],'track':[]}})
        self.assertEqual(plan['skipped'],[{'scope':'album','field':'description','attempts':[{'provider':p,'reason':'未关联商品','status':'unavailable','code':'not_linked'} for p in ('qobuz','apple','mora')]}])
        for network in self.network: network.assert_not_called()

if __name__=='__main__': unittest.main()

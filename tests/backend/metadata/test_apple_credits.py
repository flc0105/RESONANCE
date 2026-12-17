"""Apple localization is a provider capability, not a core metadata dependency."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.library.service import Library
from backend.metadata.album import save_meta
from backend.extensions.catalog.identifiers import normalize_links
from backend.metadata.track import metadata_conflicts, field_values
from backend.extensions.catalog.apple_credits import project, value
from backend.extensions.catalog.apple import CACHE_SCOPE, LOCALES
from backend.extensions.catalog.results import CatalogError
from backend.extensions.online_metadata_manager.service import MetadataManager
from metadata.test_track_meta import local, apple_song, apple_response


def localized(locale):
    ja = locale in ('ja-JP','ja')
    songs = [apple_song('1','A',1,'Index composer'), apple_song('2','B',2,'Index composer')]
    for song in songs:
        tid = song['id']
        group = tid+'-1'
        people = [
            {'id': group+'-a', 'type':'credit-artists', 'attributes':{'name':'鎖那' if ja else 'Sana','roleNames':['作曲者','歌詞','ソングライター'] if ja else ['Composer','Lyrics','Songwriter']}},
            {'id': group+'-b', 'type':'credit-artists', 'attributes':{'name':'Earth, Wind & Fire','roleNames':['アダプタ'] if ja else ['Adapter']}}]
        if ja: people.reverse()
        song['relationships']={'credits':{'data':[{'id':group,'type':'role-categories','attributes':{'kind':'composer-and-lyrics'},'relationships':{'credit-artists':{'data':people}}}]}}
    if ja: songs.reverse()
    return apple_response(songs)


EXPECTED={'Composer':['鎖那'],'Lyrics':['鎖那'],'Songwriter':['鎖那'],'Adapter':['Earth, Wind & Fire']}


class AppleCreditsTests(unittest.TestCase):
    def test_identity_join_not_order_and_preserve_names(self):
        ja,en=localized('ja-JP'),localized('en-US')
        before=copy.deepcopy((ja,en))
        result=project('123',ja,en)
        self.assertEqual((ja,en),before)
        for song in result['data'][0]['relationships']['tracks']['data']:
            self.assertEqual(value(song['attributes']),EXPECTED)
        # No Composer inference from outer composerName or Songwriter.
        for data in (ja,en):
            for song in data['data'][0]['relationships']['tracks']['data']:
                for person in song['relationships']['credits']['data'][0]['relationships']['credit-artists']['data']:
                    if person['id'].endswith('-a'): person['attributes']['roleNames']=['ソングライター' if data is ja else 'Songwriter']
        result=project('123',ja,en)
        self.assertEqual(value(result['data'][0]['relationships']['tracks']['data'][0]['attributes']),{k:v for k,v in EXPECTED.items() if k not in ('Composer','Lyrics')})

    def test_absent_and_empty_relationships_have_the_same_field_value(self):
        for flag in (True, False, None):
            ja,en=localized('ja'),localized('en-US')
            for song in ja['data'][0]['relationships']['tracks']['data']:
                song.pop('relationships')
                song['attributes']['hasCredits']=flag
            for song in en['data'][0]['relationships']['tracks']['data']:
                song['relationships']['credits']['data']=[]
            for row in project('123',ja,en)['data'][0]['relationships']['tracks']['data']:
                self.assertEqual(value(row['attributes']),{})

    def test_identity_mismatch_does_not_guess_or_discard_other_track(self):
        ja,en=localized('ja-JP'),localized('en-US')
        ja['data'][0]['relationships']['tracks']['data'][0]['relationships']['credits']['data'][0]['relationships']['credit-artists']['data'][0]['id']='different'
        rows={r['id']:r['attributes'] for r in project('123',ja,en)['data'][0]['relationships']['tracks']['data']}
        with self.assertRaises(CatalogError): value(rows['2'])
        self.assertEqual(value(rows['1']),EXPECTED)

    def test_combined_track_view_preserves_english_fields_and_isolates_missing_credits(self):
        ja,en=localized('ja'),localized('en-US')
        en['data'][0]['attributes']['genreNames']=['Anime']
        rows=en['data'][0]['relationships']['tracks']['data']
        for row, genre in zip(rows, ('Rock','J-Pop')):
            row['attributes']['genreNames']=[genre]
        ja['data'][0]['relationships']['tracks']['data'].pop(0)
        before=copy.deepcopy((ja,en))
        projected=project('123',ja,en)
        self.assertEqual((ja,en),before)
        self.assertEqual(projected['data'][0]['attributes'],en['data'][0]['attributes'])
        out=projected['data'][0]['relationships']['tracks']['data']
        self.assertEqual([r['attributes']['genreNames'] for r in out],[['Rock'],['J-Pop']])
        self.assertEqual(value(out[0]['attributes']),EXPECTED)
        with self.assertRaises(CatalogError): value(out[1]['attributes'])

    def test_core_shape_and_conflict(self):
        self.assertEqual(field_values('credits',EXPECTED),EXPECTED)
        for invalid in ([],{'Composer':'A'},{'Composer':[]},{'Composer':['']},{' ':['A']}):
            with self.assertRaises(ValueError): field_values('credits',invalid)
        def overlay(name): return {'meta':{'credits':{'Composer':[name]}},'sources':{'credits':'custom'}}
        self.assertEqual(metadata_conflicts(overlay('A'),overlay('B')),['credits'])
        self.assertEqual(metadata_conflicts(overlay('A'),overlay('A')),[])

    def test_fetch_cache_save_and_independence(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);lib=Library(p/'data',p/'config.json')
            with lib.database.connect() as c:
                c.execute('INSERT INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)',('root','root',str(p/'root')))
                lib.indexer.index_track(c,local('a','A',1,[('COMPOSER','Tag composer')]))
                lib.indexer.index_track(c,local('b','B',2))
            svc=MetadataManager(lib);self.addCleanup(svc.close)
            registry=svc.metadata.registry
            self.assertTrue(registry.supports('apple','track','credits'))
            cfg=registry.get('apple')
            self.assertEqual(cfg['handlers']['resources'],{'album_en':'apple.album_en','tracks_en':'apple.tracks_en'})
            self.assertTrue(cfg['identity']['managedCache'])
            self.assertEqual(cfg['mapping']['track']['credits']['resource'],'tracks_en')
            self.assertTrue(registry.supports('mora','track','credits'))
            self.assertTrue(registry.supports('qobuz','track','credits'))
            params={'albumId':'album','provider':'apple','url':'123','field':'credits'}
            # Missing optional fields do not alter cache identity or trigger acquisition.
            for locale in ('ja', 'en-US'):
                svc.metadata.cache.save('apple','123','jp',locale,json.dumps(apple_response([apple_song('1','A',1),apple_song('2','B',2)])))
            with svc.metadata.cache.db() as c:
                initial = [tuple(r) for r in c.execute("SELECT * FROM metadata_cache ORDER BY locale")]
            def catalog(region,path,deadline):
                self.assertEqual(region,'jp')
                self.assertIn('include%5Bsongs%5D=credits',path)
                return localized('en-US' if 'l=en-US' in path else 'ja-JP')
            with patch.object(svc.metadata.adapter('apple').client,'catalog',side_effect=catalog) as fetch:
                association=svc.fetch_metadata(dict(params,field='identifiers'))
                self.assertEqual(association['cacheOrigin'],'cache')
                self.assertEqual(fetch.call_count,0)
                old=svc.fetch_metadata(params)
                self.assertEqual(old['fieldResult']['status'],'missing')
                self.assertTrue(all(r['fieldResult']['status']=='missing' and r['fieldResult']['reason']=='field_empty' for r in old['trackCredits']))
                # Association identity is independent of the cached field values.
                save_meta(lib,'album',{}, {},identifier_changes=normalize_links({'apple':'123'},registry))
                self.assertEqual(svc.metadata_context(params)['links']['apple'],'123')
                with patch.object(svc.metadata.adapter('apple'),'search',side_effect=AssertionError('search forbidden')):
                    self.assertEqual(svc.fetch_metadata(dict(params,url=svc.metadata_context(params)['links']['apple'],field='composer'))['cacheOrigin'],'cache')
                self.assertEqual(fetch.call_count,0)
                svc.fetch_metadata(dict(params,field='genre'))
                svc.fetch_metadata(dict(params,field='track_genre'))
                svc.fetch_metadata(dict(params,field='composer'))
                self.assertEqual(fetch.call_count,0)
                with svc.metadata.cache.db() as c:
                    self.assertEqual([tuple(r) for r in c.execute("SELECT * FROM metadata_cache ORDER BY locale")], initial)
                # Refresh the already-linked product through the association dialog, then confirm the same ID.
                refreshed=svc.fetch_metadata(dict(params,field='identifiers',refresh=True))
                self.assertEqual(refreshed['cacheOrigin'],'online')
                self.assertEqual(refreshed['productRef'],'123')
                snapshot=svc.metadata_context(params)['identifiers']
                saved=svc.associate_metadata({'albumId':'album','links':{'apple':'123'},'expectedIdentifiers':snapshot})
                self.assertTrue(saved['association'])
                self.assertEqual(saved['identifiers'],snapshot)
                self.assertEqual(fetch.call_count,2)
                result=svc.fetch_metadata(params)
                second=svc.fetch_metadata(params)
                svc.fetch_metadata(dict(params,field='genre'))
                svc.fetch_metadata(dict(params,field='track_genre'))
                svc.fetch_metadata(dict(params,field='composer'))
                self.assertEqual(fetch.call_count,2)
                svc.fetch_metadata(dict(params,field='identifiers',refresh=True))
                self.assertEqual(fetch.call_count,4)
                svc.fetch_metadata(dict(params,refresh=True))
                self.assertEqual(fetch.call_count,6)
            with svc.metadata.cache.db() as c:
                self.assertEqual({tuple(r) for r in c.execute("SELECT scope,locale FROM metadata_cache WHERE provider='apple'")},
                                 {(CACHE_SCOPE,locale) for locale in LOCALES})
            # New online responses are compact without losing JSON content.
            for locale in LOCALES:
                raw, _ = svc.metadata.cache.load('apple','123',CACHE_SCOPE,locale)
                self.assertEqual(raw, json.dumps(json.loads(raw),ensure_ascii=False,separators=(',', ':')).encode())
            before=[svc.metadata.cache.load('apple','123',CACHE_SCOPE,locale) for locale in LOCALES]
            with patch.object(svc.metadata.adapter('apple').client,'catalog',side_effect=[localized('ja-JP'),ValueError('English failed')]):
                with self.assertRaises(ValueError): svc.fetch_metadata(dict(params,refresh=True))
            self.assertEqual([svc.metadata.cache.load('apple','123',CACHE_SCOPE,locale) for locale in LOCALES],before)
            self.assertEqual(result['trackCredits'][0]['credits'],EXPECTED)
            self.assertEqual(second['cacheOrigin'],'cache')
            for locale in LOCALES:
                raw,context=svc.metadata.cache.load('apple','123',CACHE_SCOPE,locale)
                self.assertEqual(context,{})
                self.assertEqual(json.loads(raw),localized(locale))
            self.assertNotIn('credits',lib.tracks.track('a')['track_meta']['meta'])
            row={'id':'a','meta':{'composer':['Independent'],'credits':EXPECTED},'sources':{'composer':'mora','credits':'apple'}}
            # Use the actual online field-save endpoint, not just the lower-level storage helper.
            svc.save_metadata({'albumId':'album','meta':{},'sources':{},'track_changes':[row],
                               'links':{'apple':'123'},'expected_identifiers':{'apple':snapshot['apple']}})
            self.assertEqual(lib.tracks.track('a',True)['track_meta']['meta'],row['meta'])
            self.assertEqual(lib.tracks.track('a',True)['credits']['composer'],['鎖那'])
            self.assertEqual(lib.tracks.track('a')['track_meta']['sources'],row['sources'])
            with self.assertRaises(ValueError): save_meta(lib,'album',{}, {},[dict(row,sources={'composer':'mora','credits':['apple','mora']})])
            self.assertEqual(lib.tracks.track('a')['track_meta']['meta'],row['meta'])
            save_meta(lib,'album',{}, {},identifier_changes=normalize_links({'apple':'123'},registry))
            fields={'album':[],'track':['credits']}
            with patch.object(svc.metadata.adapter('apple').client,'catalog',side_effect=AssertionError('network forbidden')):
                plan=svc.fill_preview({'albumId':'album','fields':fields})
                self.assertEqual([(w['trackId'],w['value'],w['source']) for w in plan['writes']],[('b',EXPECTED,'apple')])
                svc.fill_apply({'albumId':'album','fields':fields,'signature':plan['signature']})
            self.assertEqual(lib.tracks.track('b')['track_meta']['meta'],{'credits':EXPECTED})

    def test_core_save_and_read_without_extensions_directory(self):
        import os
        import shutil
        import subprocess
        import sys
        root=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            shutil.copytree(root/'backend',target/'backend',ignore=shutil.ignore_patterns('__pycache__','*.pyc','extensions'))
            shutil.copytree(root/'contracts',target/'contracts')
            code = """from pathlib import Path
import json
from backend.library.service import Library
from backend.metadata.album import save_meta
lib=Library(Path('data'),Path('config.json'))
with lib.database.connect() as c:
    c.execute('INSERT INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)',('root','root',str(Path('music').resolve())))
    lib.indexer.index_track(c,dict(id='a',library_id='root',rel='a.flac',album_id='album',artist='Artist',albumartist='Artist',album='Album',title='A',disc=1,track=1,duration=100,source='mora',codec='FLAC',available=1,tags='[]',search='A'))
meta={'composer':['Index'],'credits':{'Composer':['原名'],'Adapter':['別名']}}
source={'composer':'custom','credits':'apple'}
save_meta(lib,'album',{}, {},[dict(id='a',meta=meta,sources=source)])
assert lib.tracks.track('a',True)['track_meta']==dict(meta=meta,sources=source)
assert lib.tracks.track('a',True)['credits']['composer']==['原名']
"""
            run=subprocess.run([sys.executable,'-c',code],cwd=target,env={**os.environ,'PYTHONPATH':str(target)},capture_output=True,text=True,timeout=15)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)

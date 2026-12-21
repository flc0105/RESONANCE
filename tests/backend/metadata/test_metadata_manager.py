import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.extensions.catalog.registry import registry_for
from backend.extensions.catalog.identifiers import normalize_links
from backend.library.service import Library
from backend.metadata.album import save_meta, relocate_meta
from backend.metadata.repository import get_meta, identifiers_for
from backend.extensions.online_metadata_manager.service import MetadataManager
from metadata.test_support import manager_for
from backend.extensions.metadata_cache import MetadataCache


class MetadataManagerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)/'data'
        self.lib = Library(self.data, self.data/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c, dict(id='t', library_id='r', rel='t.flac', album_id='a', artist='A', albumartist='A', album='Album', title='T', disc=1, track=1, available=1, duration=1, tags='[]', search='T'))
        self.svc = manager_for(self.lib)
        self.initial_profile = self.svc.policy()

    def test_missing_source_policy_is_not_defaulted(self):
        missing = self.svc.policy_path.with_name('missing-source-policy.json')
        manager = MetadataManager(self.lib, policy_path=missing, registry=self.svc.metadata.registry)
        with self.assertRaises(FileNotFoundError):
            manager.get_settings({})
        self.assertFalse(missing.exists())

    def test_association_search_context_preserves_album_identity(self):
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c, dict(id='earlier', library_id='r', rel='earlier.flac', album_id='a', artist='Guest', albumartist='A', album='Album', title='Opening', disc=1, track=0, available=1, duration=1, tags='[]', search='Opening'))
            self.lib.indexer.index_track(c, dict(id='offline', library_id='r', rel='offline.flac', album_id='a', artist='Other', albumartist='A', album='Album', title='Offline', disc=0, track=0, available=0, duration=1, tags='[]', search='Offline'))
        result = self.svc.metadata_context({'albumId':'a','field':'identifiers'})
        self.assertEqual((result['album'], result['artist']), ('Album', 'A'))
        self.assertNotIn('trackTitle', result)
        self.assertNotIn('trackArtist', result)
        self.assertNotIn('trackTitle', self.svc.metadata_context({'albumId':'a','field':'description'}))

    def test_disabled_library_identifiers_are_not_exposed(self):
        save_meta(self.lib,'a',{}, {}, [], identifier_changes=normalize_links({'apple':'123'},self.svc.metadata.registry))
        self.assertTrue(self.svc.metadata_context({'albumId':'a','field':'identifiers'})['identifiers'])
        with self.lib.database.connect() as c: c.execute("UPDATE library SET enabled=0 WHERE id='r'")
        with self.assertRaises(KeyError): self.svc.metadata_context({'albumId':'a','field':'identifiers'})

    def test_profile_is_server_owned_persisted_and_validated(self):
        info = self.svc.get_settings({})
        self.assertEqual(info['profile'], self.svc.policy())
        self.assertEqual(self.svc.metadata_context({'albumId':'a','field':'composer'})['preferredProvider'], 'mora')
        with self.assertRaises(ValueError):
            self.svc.metadata_context({'albumId':'a','field':'undeclared_field'})
        profile = info['profile']; profile['album']['release_date'] = ['qobuz','mora']
        self.svc.save_settings({'profile':profile})
        self.assertEqual(manager_for(self.lib).get_settings({})['profile']['album']['release_date'], ['qobuz','mora'])
        self.assertEqual(info['fieldProviders']['track']['composer'], ['apple','mora','qobuz','tag'])
        self.assertEqual(info['fieldProviders']['track']['lyricist'], ['mora','tag'])
        self.assertNotIn('defaults', info)
        self.assertNotIn('capabilities', info)
        self.assertNotIn('factoryProfile', info)
        self.assertFalse((self.data/'extensions/metadata-manager/source-policy.json').exists())
        self.assertEqual(self.svc.policy_path, self.svc.policy_path.resolve())
        for invalid in (['mora','mora'], ['tag'], ['custom'], [None], [{}], ['bad id']):
            profile = self.svc.get_settings({})['profile']; profile['album']['description'] = invalid
            with self.assertRaises(ValueError): self.svc.save_settings({'profile':profile})
        for old in ({'allowed':self.initial_profile,'defaults':self.initial_profile}, {'profile':self.initial_profile}):
            with self.assertRaises(ValueError): self.svc.save_settings({'profile':old})
        profile = self.svc.get_settings({})['profile']; profile['album']['description'] = []
        self.svc.save_settings({'profile':profile})
        self.assertEqual(manager_for(self.lib).get_settings({})['profile']['album']['description'],[])
        context=self.svc.metadata_context({'albumId':'a','field':'description'})
        self.assertEqual(context['preferredProvider'],'')
        self.assertTrue(context['providers'])
        with patch.object(self.svc.metadata,'candidate') as fetch:
            batch=self.svc.batch_metadata({'albumId':'a','scope':'album'},only_fields=['description'])
            self.assertNotIn('description',batch['results'])
            fetch.assert_not_called()
        # Only the active source-policy file determines preferences.
        legacy = self.svc.policy_path.with_name('settings.json')
        profile = self.svc.get_settings({})['profile']; profile['track']['composer'] = ['qobuz','mora']
        legacy.write_text(json.dumps(profile))
        self.assertEqual(self.svc.get_settings({})['profile']['track']['composer'], ['mora'])
        self.assertEqual(self.svc.get_settings({})['profile']['album']['release_date'], ['qobuz','mora'])
        policy = json.loads(self.svc.policy_path.read_text())
        policy['album']['release_date'] = ['mora','apple']
        self.svc.policy_path.write_text(json.dumps(policy))
        self.assertEqual(self.svc.metadata_context({'albumId':'a','field':'release_date'})['preferredProvider'],'mora')
        self.assertEqual(self.svc.get_settings({})['profile']['album']['release_date'],['mora','apple'])
        self.assertEqual(self.svc.metadata_context({'albumId':'a','field':'identifiers'})['providers'], ['apple','mora'])
        policy['track']['isrc'] = ['apple','mora']
        self.svc.save_settings({'profile':policy})
        self.assertEqual(json.loads(self.svc.policy_path.read_text()),policy)
        self.assertEqual(self.svc.metadata_context({'albumId':'a','field':'isrc'})['preferredProvider'],'apple')
        self.svc.policy_path.write_text(json.dumps({'defaults':policy}))
        with self.assertRaises(ValueError): self.svc.policy()

    def test_manual_tag_sources_use_contract_and_policy_sets_preferred_provider(self):
        profile = self.svc.get_settings({})['profile']
        profile['track']['isrc'] = ['apple']
        self.svc.save_settings({'profile': profile})

        self.assertIn('tag', self.svc.providers({'field': 'isrc'}))
        context = self.svc.metadata_context({'albumId': 'a', 'field': 'isrc'})
        self.assertIn('tag', context['providers'])
        self.assertEqual(context['preferredProvider'], 'apple')
        self.assertTrue(next(item for item in context['providerDetails'] if item['id'] == 'tag')['supportsField'])

        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET codec='FLAC', tags=? WHERE id=?", (json.dumps([('ISRC', 'JPABC2512345')]), 't'))
        candidates = self.svc.field_candidates({'albumId': 'a', 'scope': 'track', 'field': 'isrc'})
        self.assertEqual(candidates['candidates']['tag'], {'t': ['JPABC2512345']})

        for order, preferred in ((['tag', 'apple'], 'tag'), (['apple'], 'apple'), ([], '')):
            with self.subTest(order=order):
                profile['track']['isrc'] = order
                self.svc.save_settings({'profile': profile})
                context = self.svc.metadata_context({'albumId': 'a', 'field': 'isrc'})
                self.assertEqual(context['providers'], self.svc.metadata.registry.ids() + ['tag'])
                self.assertEqual(context['preferredProvider'], preferred)
                value = self.svc.fetch_metadata({'albumId': 'a', 'field': 'isrc', 'provider': 'tag'})
                self.assertEqual(value['trackCredits'][0]['isrc'], ['JPABC2512345'])
                batch = self.svc.batch_metadata({'albumId': 'a', 'scope': 'track'}, only_fields=['isrc'])
                self.assertEqual('isrc' in batch['results'], 'tag' in order)

        from backend.metadata import contract
        spec = contract.field('track', 'isrc')
        without_tags = {key: value for key, value in spec.items() if key != 'tagFields'}
        with patch.dict(spec, without_tags, clear=True):
            context = self.svc.metadata_context({'albumId': 'a', 'field': 'isrc'})
            self.assertNotIn('tag', context['providers'])
            self.assertFalse(any(item['id'] == 'tag' for item in context['providerDetails']))
            candidates = self.svc.field_candidates({'albumId': 'a', 'scope': 'track', 'field': 'isrc'})
            self.assertNotIn('tag', candidates['candidates'])
            with self.assertRaises(ValueError):
                self.svc.fetch_metadata({'albumId': 'a', 'field': 'isrc', 'provider': 'tag'})

    def test_manual_field_sources_follow_declared_provider_and_tag_capabilities(self):
        from backend.metadata.contract import catalog

        profile = self.svc.policy()
        for fields in profile.values():
            for key in fields:
                fields[key] = []
        self.svc.save_settings({'profile': profile})
        for scope in ('album', 'track'):
            for field in catalog()[scope]:
                with self.subTest(scope=scope, field=field['key']):
                    context = self.svc.metadata_context({'albumId': 'a', 'field': field['action']})
                    supported = [p['id'] for p in context['providerDetails']
                                 if p['id'] in context['providers'] and p['supportsField']]
                    self.assertEqual('tag' in supported, bool(field.get('tagFields')))
                    self.assertEqual(supported, self.svc.get_settings({})['fieldProviders'][scope][field['key']])
                    self.assertEqual(context['preferredProvider'], '')
                    if not field.get('tagFields'):
                        with self.assertRaises(ValueError):
                            self.svc.fetch_metadata({'albumId': 'a', 'field': field['action'], 'provider': 'tag'})

    def test_manual_search_and_fetch_ignore_profile_for_every_field(self):
        from backend.extensions.catalog import mora
        from backend.extensions.catalog.track_credits import TRACK_FIELDS
        providers = ('apple','mora','qobuz')
        profile = self.svc.get_settings({})['profile']
        profile['album']['description'] = ['apple']
        profile['album']['release_date'] = ['apple']
        self.svc.save_settings({'profile':profile})
        apple = {'data':[{'id':'123','type':'albums','attributes':{'url':'https://music.apple.com/jp/album/a/123','name':'Album','artistName':'A','trackCount':1,'copyright':'Apple rights','recordLabel':'Apple label','genreNames':['Rock']},'relationships':{'tracks':{'data':[{'id':'1','type':'songs','attributes':{'name':'T','discNumber':1,'trackNumber':1,'durationInMillis':1000,'composerName':'Apple Composer','releaseDate':'2022-01-12','isrc':'JPABC2512345','genreNames':['Rock']}}]}}}]}
        mora_data = {'title':'Album','artistName':'A','packageId':'CAT','master':'mora rights','labelcompanyname':'mora label','trackList':[{'musicId':'1','title':'T','trackNo':1,'duration':1,'composer':'mora Composer','lyrics':'mora Writer','arranger':'mora Arranger','producer':'mora Producer','master':'mora track rights','startDate':'2022-01-12'}]}
        qobuz_data = {'id':'qid','title':'Album','artist':{'name':'A'},'copyright':'Qobuz rights','label':{'name':'Qobuz label'},'genre':{'name':'Rock'},'tracks':{'items':[{'id':1,'title':'T','media_number':1,'track_number':1,'duration':1,'composer':{'name':'Qobuz Composer'},'performers':'Qobuz Composer, Composer, Lyricist','copyright':'Qobuz track rights','isrc':'USABC2512345','release_date_original':'2022-01-12'}]}}
        from backend.library.sources import MORA_ISRC
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?', (json.dumps([(MORA_ISRC,'JP-ABC-25-12345'),('ISRC','USABC2512345')]),'t'))
        refs = {'apple':'123','mora':'https://mora.jp/package/123/CAT/','qobuz':'qid'}
        fields = ('description','release_date','copyright','genre','record_label','release_type',*TRACK_FIELDS,'identifiers')
        with patch.object(self.svc.metadata.adapter('apple'),'search',return_value=[{'url':'123'}]) as apple_search, \
             patch.object(mora,'search',return_value=[{'url':refs['mora']}]) as mora_search, \
             patch.object(self.svc.metadata.adapter('qobuz'),'search',return_value=[{'url':'qid'}]) as qobuz_search, \
             patch.object(self.svc.metadata.adapter('apple').client,'catalog',return_value=apple), \
             patch.object(mora,'metadata',return_value=(mora_data,'moraCallback('+json.dumps(mora_data)+');')), \
             patch.object(self.svc.metadata.adapter('qobuz').cache,'load',return_value=(qobuz_data,json.dumps(qobuz_data).encode(),{},'cache')):
            expected_calls = {'apple':0,'mora':0,'qobuz':0}
            for field in fields:
                field_providers = self.svc.providers({'field':field})
                self.assertEqual(self.svc.metadata_context({'albumId':'a','field':field})['providers'], field_providers)
                for provider in (provider for provider in field_providers if provider in refs):
                    expected_calls[provider] += 1
                    with self.subTest(field=field,provider=provider):
                        params = {'albumId':'a','field':field,'provider':provider,'url':refs[provider],'keyword':' A Album '}
                        self.assertTrue(self.svc.search_metadata(params))
                        result = self.svc.fetch_metadata(params)
                        self.assertTrue(result['raw'])
                        if provider == 'mora':
                            self.assertNotIn('productTracks',result)
                            self.assertNotIn('isrcConflicts',result)
                        else:
                            online = 'JPABC2512345' if provider == 'apple' else 'USABC2512345'
                            self.assertEqual(result['productTracks'],[{'title':'T','isrc':online}])
                            self.assertEqual(result['isrcConflicts'],[] if provider == 'apple' else [dict(id='t',title='T',disc=1,track=1,tagIsrc='JPABC2512345',remoteIsrc=online)])
                        if field == 'copyright': self.assertEqual(result['meta']['copyright'], {'apple':'Apple rights','mora':'mora rights','qobuz':'Qobuz rights'}[provider])
                        if field == 'record_label': self.assertEqual(result['meta']['record_label'], {'apple':'Apple label','mora':'mora label','qobuz':'Qobuz label'}[provider])
                        if field == 'release_type': self.assertEqual(result['meta'].get('release_type'), 'Album' if provider=='apple' else None)
                        if field in TRACK_FIELDS:
                            key = TRACK_FIELDS[field]
                            supported = self.svc.metadata.registry.supports(provider,"track",key)
                            self.assertEqual(result['trackFieldSupported'],supported)
                            self.assertTrue(result['trackCredits'][0]['matched'])
                            expected = {'composer':[provider.replace('apple','Apple').replace('qobuz','Qobuz')+' Composer'],'lyricist':['mora Writer'],'arranger':['mora Arranger'],'producer':['mora Producer'],'release_date':['2022-01-12'],'genre':['Rock'],'credits':{'Composer':['mora Composer'],'Lyricist':['mora Writer'],'Arranger':['mora Arranger'],'Producer':['mora Producer']} if provider=='mora' else {'Composer':['Qobuz Composer'],'Lyricist':['Qobuz Composer']} if provider=='qobuz' else {},'copyright':[provider.replace('qobuz','Qobuz')+' track rights'],'isrc':['JPABC2512345' if provider=='apple' else 'USABC2512345']}[key] if supported else ({} if key=='credits' else [])
                            self.assertEqual(result['trackCredits'][0][key],expected)
            for provider,search in (('apple',apple_search),('mora',mora_search),('qobuz',qobuz_search)):
                self.assertEqual(search.call_count,expected_calls[provider])
            for search in (apple_search,mora_search,qobuz_search):
                if search.call_count:
                    self.assertEqual(search.call_args.args,('A Album',))
                    self.assertEqual(search.call_args.kwargs['local']['trackRows'][0]['title'],'T')
            # One-click acquisition checks actual adopted providers in both scopes.
            for scope, field in (('album','copyright'), ('track','isrc')):
                for order in (['qobuz','apple'], ['apple','qobuz']):
                    policy = self.svc.get_settings({})['profile']
                    policy[scope][field] = order
                    pending={p:v for p,v in refs.items() if p in self.svc.source_policy.association_targets(policy)}
                    batch = self.svc.batch_metadata({'albumId':'a','scope':scope,'pendingLinks':pending},
                                                     profile=policy, only_fields=[field])
                    self.assertEqual(batch['results'][field]['source'], order[0])
                    expected = [dict(id='t',title='T',disc=1,track=1,tagIsrc='JPABC2512345',remoteIsrc='USABC2512345',provider='qobuz')] if order[0]=='qobuz' else []
                    self.assertEqual(batch['isrcConflicts'],expected)
            with self.lib.database.connect() as c:
                c.execute("UPDATE tracks SET tags='[]' WHERE id='t'")
            policy['track']['isrc']=['qobuz']
            pending={p:v for p,v in refs.items() if p in self.svc.source_policy.association_targets(policy)}
            batch=self.svc.batch_metadata({'albumId':'a','scope':'track','pendingLinks':pending},profile=policy,only_fields=['isrc'])
            self.assertEqual(batch['isrcConflicts'],[])
            with self.lib.database.connect() as c:
                c.execute('UPDATE tracks SET tags=? WHERE id=?', (json.dumps([('ISRC','USABC2512345')]),'t'))
            policy['track']['isrc']=['apple']
            pending={p:v for p,v in refs.items() if p in self.svc.source_policy.association_targets(policy)}
            batch=self.svc.batch_metadata({'albumId':'a','scope':'track','pendingLinks':pending},profile=policy,only_fields=['isrc'])
            self.assertEqual(batch['isrcConflicts'],[dict(id='t',title='T',disc=1,track=1,tagIsrc='USABC2512345',remoteIsrc='JPABC2512345',provider='apple')])
        for params in ({'field':'unknown','provider':'apple'},{'field':'copyright','provider':'unknown'}):
            with self.assertRaises(ValueError): self.svc.search_metadata(dict(params,albumId='a',keyword='A'))
            with self.assertRaises(ValueError): self.svc.fetch_metadata(dict(params,albumId='a',url='123'))
        self.assertEqual(self.svc.get_settings({})['profile'],profile)
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'a'),{'meta':{},'sources':{}})
            self.assertEqual(identifiers_for(c,'a'),{})

    def test_identifiers_only_and_cache_independence(self):
        save_meta(self.lib, 'a', {}, {}, identifier_changes=normalize_links({'apple':'123','mora':'https://mora.jp/package/123/CAT/'}, self.svc.metadata.registry))
        with self.lib.database.connect() as c:
            self.assertEqual(identifiers_for(c,'a'), {'apple':{'id':'123','storefront':'jp'},'mora':{'url':'https://mora.jp/package/123/CAT/'}})
            self.assertEqual(get_meta(c,'a'), {'meta':{},'sources':{}})
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='album_metadata_links'").fetchone())
        payload = {'data':[{'id':'123','type':'albums','attributes':{'url':'https://music.apple.com/jp/album/a/123','name':'Album','artistName':'A','trackCount':1,'copyright':'℗ Label'},'relationships':{'tracks':{'data':[{'id':'1','type':'songs','attributes':{'name':'T'}}]}}}]}
        params = {'albumId':'a','field':'copyright','provider':'apple','url':self.svc.metadata_context({'albumId':'a','field':'copyright'})['links']['apple']}
        with patch.object(self.svc.metadata.adapter('apple').client,'catalog',return_value=payload) as network:
            self.assertEqual(self.svc.fetch_metadata(params)['cacheOrigin'],'online')
            self.assertEqual(self.svc.fetch_metadata(params)['cacheOrigin'],'cache')
            self.assertEqual(network.call_count,2)
            with self.svc.metadata.cache.db() as c:c.execute('DELETE FROM metadata_cache')
            self.assertEqual(self.svc.fetch_metadata(params)['cacheOrigin'],'online')
            self.assertEqual(network.call_count,4)
            self.assertEqual([call.args[1].split('l=')[-1] for call in network.call_args_list],['ja','en-US']*2)
        save_meta(self.lib,'a',{'copyright':'℗ Label'},{'copyright':'apple'},identifier_changes=normalize_links({'apple':None}, self.svc.metadata.registry))
        with self.lib.database.connect() as c:
            self.assertEqual(identifiers_for(c,'a'),{'mora':{'url':'https://mora.jp/package/123/CAT/'}})
            self.assertEqual(get_meta(c,'a')['sources'],{'copyright':'apple'})
        save_meta(self.lib,'a',{}, {})
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET album_id='b' WHERE id='t'")
            relocate_meta(c,{'a':{'b'}})
            self.assertEqual(identifiers_for(c,'a'),{})
            self.assertEqual(identifiers_for(c,'b'),{'mora':{'url':'https://mora.jp/package/123/CAT/'}})
        save_meta(self.lib,'b',{}, {},identifier_changes=normalize_links({'mora':None}, self.svc.metadata.registry))
        with self.lib.database.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM album_meta').fetchone()[0],0)

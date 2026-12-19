import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.extensions.catalog.registry import registry_for
from backend.extensions.catalog.identifiers import links_for, normalize_links
from backend.library.service import Library
from backend.metadata.album import save_meta, relocate_meta, save_identifiers
from backend.metadata.repository import identifiers_for
from backend.extensions.online_metadata_manager.service import MetadataManager

MORA_URL = 'https://mora.jp/package/43000074/TCJPR0000393903/'
APPLE_URL = 'https://music.apple.com/jp/album/test/123'


def apple_raw():
    return json.dumps({'data':[{'id':'123','type':'albums','attributes':{'url':APPLE_URL,'name':'Album','artistName':'Artist','trackCount':1,'copyright':'℗ 2025 Label'},'relationships':{'tracks':{'data':[{'id':'321','type':'songs','attributes':{'name':'Song','composerName':'鎖那 & 岸田勇気','discNumber':1,'trackNumber':1,'durationInMillis':100000}}]}}}]},ensure_ascii=False).encode()



class MetadataAssociationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.data=Path(temp.name)/'data'
        self.lib=Library(self.data,self.data/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c,dict(id='song',library_id='root', rel='song.flac',album_id='local',artist='Artist',albumartist='Artist',album='Album',title='Song',disc=1,track=1,available=1,duration=100,tags='[]',search='Song'))

    def test_links_are_confirmed_atomic_reused_after_restart_and_relocated(self):
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        raw=apple_raw()
        params={'albumId':'local','provider':'apple','url':APPLE_URL,'field':'copyright'}
        with patch.object(svc.metadata.adapter('apple').client,'catalog',return_value=json.loads(raw)) as network:
            candidate=svc.fetch_metadata(params)
            self.assertEqual(network.call_count,2)
            self.assertEqual([call.args[1].split('l=')[-1] for call in network.call_args_list],['ja','en-US'])
        self.assertEqual(svc.metadata_context(params)['links'],{})
        self.assertEqual(svc.fetch_metadata(dict(params,field='identifiers'))['productRef'],'123')
        save_meta(self.lib,'local',candidate['meta'],{'copyright':'apple'},identifier_changes=normalize_links({'apple':candidate['url'],'mora':MORA_URL+'?test=1'}, registry_for(self.lib.data)))
        self.lib=Library(self.data,self.data/'config.json');svc2=MetadataManager(self.lib);self.addCleanup(svc2.close)
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        links=svc2.metadata_context(params)['links'];self.assertEqual(links,{'apple':'123','mora':MORA_URL})
        with patch.object(svc2.metadata.adapter('apple').client,'catalog',side_effect=AssertionError('network forbidden')):
            again=svc2.fetch_metadata(dict(params,url=links['apple']))
            self.assertEqual(again['cacheOrigin'],'cache');self.assertEqual(again['meta']['copyright'],'℗ 2025 Label')
        with self.assertRaises(ValueError):save_meta(self.lib,'local',{}, {},identifier_changes=normalize_links({'apple':'456','mora':'https://evil.test/package/a/b/'}, registry_for(self.lib.data)))
        with self.lib.database.connect() as c:self.assertEqual(links_for(c,'local', registry_for(self.lib.data)),links)
        save_meta(self.lib,'local',{}, {}) # clear metadata but not links
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET album_id='new' WHERE id='song'");relocate_meta(c,{'local':{'new'}})
            self.assertEqual(links_for(c,'local', registry_for(self.lib.data)),{});self.assertEqual(links_for(c,'new', registry_for(self.lib.data)),links)

    def test_explicit_associations_persist_independently_and_preflight_recognizes_all_three(self):
        from backend.metadata.repository import get_meta
        svc=MetadataManager(self.lib)
        save_meta(self.lib,'local',{'copyright':'Keep'},{'copyright':'apple'},identifier_changes=normalize_links({'apple':'123'}, registry_for(self.lib.data)))
        result=svc.actions['metadata.associate']({'albumId':'local','links':{'mora':MORA_URL,'qobuz':'https://play.qobuz.com/album/q1'}})
        self.assertEqual(result,{'association':True,'links':{'mora':MORA_URL,'qobuz':'q1'},'identifiers':{'apple':{'id':'123','storefront':'jp'},'mora':{'url':MORA_URL},'qobuz':{'id':'q1'}}})
        # Closing the editor without saving, then reopening or restarting.
        svc=MetadataManager(Library(self.data,self.data/'config.json'))
        expected={'apple':'123','mora':MORA_URL,'qobuz':'q1'}
        for field in ('identifiers','credits','isrc','description','copyright'):
            self.assertEqual(svc.metadata_context({'albumId':'local','field':field})['links'],expected)
        with patch.object(svc.metadata,'candidate',side_effect=ValueError('offline')) as fetch, patch.object(svc.metadata,'search') as search:
            result=svc.batch_metadata({'albumId':'local','scope':'album'})
            svc.batch_metadata({'albumId':'local','scope':'track'})
            self.assertNotIn('missingProviders',result)
            self.assertEqual({call.args[0]['provider']:call.args[0]['url'] for call in fetch.call_args_list},expected)
            search.assert_not_called()
        with svc.library.database.connect() as c:
            self.assertEqual(get_meta(c,'local'),{'meta':{'copyright':'Keep'},'sources':{'copyright':'apple'}})
        save_meta(svc.library,'local',{'copyright':'Edited'},{'copyright':'apple'})
        with svc.library.database.connect() as c:self.assertEqual(links_for(c,'local', registry_for(self.lib.data)),expected)
        with self.assertRaises(ValueError):svc.associate_metadata({'albumId':'local','links':{'apple':'456','mora':'https://evil.test/package/a/b/'}})
        with svc.library.database.connect() as c:self.assertEqual(links_for(c,'local', registry_for(self.lib.data)),expected)
        svc.associate_metadata({'albumId':'local','links':{'mora':None}})
        with patch.object(svc.metadata,'candidate',side_effect=ValueError('offline')) as fetch:
            partial=svc.batch_metadata({'albumId':'local','scope':'track'})
            self.assertNotIn('missingProviders',partial)
            self.assertIn('未关联',partial['missing']['track_copyright'])
            self.assertEqual({call.args[0]['provider'] for call in fetch.call_args_list},{'apple'})
        with svc.library.database.connect() as c:
            self.assertEqual(links_for(c,'local', registry_for(self.lib.data)),{'apple':'123','qobuz':'q1'})
            self.assertEqual(get_meta(c,'local')['meta'],{'copyright':'Edited'})

    def test_unlink_pending_only_known_provider_is_a_noop(self):
        svc=MetadataManager(self.lib)
        result=svc.associate_metadata({'albumId':'local','links':{'apple':None},'expectedIdentifiers':{}})
        self.assertEqual(result,{'association':True,'links':{'apple':None},'identifiers':{}})
        with self.lib.database.connect() as c:
            self.assertEqual(identifiers_for(c,'local'),{})

    def test_plugin_save_is_atomic_and_allows_product_replacement(self):
        from backend.metadata.repository import get_meta
        svc=MetadataManager(self.lib)
        params={'albumId':'local','links':{'apple':'123'},'meta':{'copyright':'Original'},'sources':{'copyright':'apple'},'expected_identifiers':{}}
        bad=dict(params,track_changes=[{'id':'missing','meta':{'composer':['A']},'sources':{'composer':'apple'}}])
        with self.assertRaises((ValueError,KeyError)): svc.actions['metadata.save'](bad)
        with self.lib.database.connect() as c:
            self.assertEqual(identifiers_for(c,'local'),{})
            self.assertEqual(get_meta(c,'local')['meta'],{})
        result=svc.actions['metadata.save'](params)
        self.assertEqual(result['identifiers'],{'apple':{'id':'123','storefront':'jp'}})
        with self.assertRaises(ValueError): svc.actions['metadata.save'](params)
        new=dict(params,links={'apple':'456'},expected_identifiers=result['identifiers'],meta={'copyright':'New'})
        updated=svc.actions['metadata.save'](new)
        with self.lib.database.connect() as c:
            self.assertEqual(identifiers_for(c,'local'),updated['identifiers'])
            self.assertEqual(get_meta(c,'local'),{'meta':{'copyright':'New'},'sources':{'copyright':'apple'}})

    def test_mora_downloaded_metadata_can_replace_product_and_keep_other_fields(self):
        from backend.metadata.repository import get_meta
        from backend.metadata.repository import saved
        svc=MetadataManager(self.lib); self.addCleanup(svc.close)
        old_url='https://mora.jp/package/43000074/OLD/'
        old=normalize_links({'mora':old_url},registry_for(self.lib.data))
        track={'id':'song','meta':{'copyright':['Old rights'],'credits':{'Lyricist':['Keep lyricist']}},'sources':{'copyright':'mora','credits':'mora'}}
        save_meta(self.lib,'local',{'description':'Keep description','record_label':'Old label'},{'description':'mora','record_label':'mora'},[track],old)
        params={'albumId':'local','links':{'mora':MORA_URL},'meta':{'description':'Keep description','record_label':'New label'},'sources':{'description':'mora','record_label':'mora'},'track_changes':[{'id':'song','meta':{'copyright':['New rights'],'credits':{'Lyricist':['Keep lyricist']}},'sources':track['sources']}],'expected_identifiers':old}
        result=svc.actions['metadata.save'](params)
        expected=normalize_links({'mora':MORA_URL},registry_for(self.lib.data))
        self.assertEqual(result['identifiers'],expected)
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'local'),{'meta':params['meta'],'sources':params['sources']})
            self.assertEqual(saved(c,'song'),{k:params['track_changes'][0][k] for k in ('meta','sources')})
        result=svc.actions['metadata.associate']({'albumId':'local','links':{'mora':old_url},'expectedIdentifiers':expected})
        self.assertEqual(result['identifiers'],old)
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'local'),{'meta':params['meta'],'sources':params['sources']})
            self.assertEqual(saved(c,'song')['meta'],params['track_changes'][0]['meta'])

    def test_old_album_association_uses_same_action_without_network(self):
        from backend.metadata.repository import get_meta
        svc=MetadataManager(self.lib)
        records={'apple':{'id':'123','storefront':'jp'},'unknown':{'id':'old'}}
        save_meta(self.lib,'local',{'copyright':'Keep'},{'copyright':'apple'},identifier_changes=records)
        with self.lib.database.connect() as c: c.execute("UPDATE tracks SET available=0 WHERE id='song'")
        params={'albumId':'local','field':'identifiers'}
        context=svc.actions['metadata.context'](params)
        self.assertEqual(context['providers'],[])
        self.assertEqual(set(context['storedOnlyProviders']),set(records))
        self.assertEqual(context['identifiers'],records)
        with self.assertRaises((ValueError,KeyError)): svc.search_metadata(dict(params,provider='apple',keyword='Song'))
        with self.assertRaises((ValueError,KeyError)): svc.associate_metadata(dict(params,links={'apple':'456'}))
        with self.assertRaises(ValueError): svc.associate_metadata(dict(params,links={'unknown':None},expectedIdentifiers={}))
        result=svc.associate_metadata(dict(params,links={'unknown':None,'apple':None},expectedIdentifiers=records))
        self.assertEqual(result['identifiers'],{})
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'local'),{'meta':{'copyright':'Keep'},'sources':{'copyright':'apple'}})

    def test_standard_storage_ignores_invalid_provider_config(self):
        # Storage is usable with no Catalog setup, then with a broken manifest.
        saved = {'unknown-provider': {'opaque_key': 'release', 'extra': {'market': 'JP'}}}
        save_meta(self.lib,'local',{'copyright':'Initial'},{},identifier_changes=saved)
        path=self.data/'extensions/catalog/providers'
        self.assertFalse(path.exists())
        path.mkdir(parents=True)
        (path/'broken.json').write_text('{')
        with patch('backend.extensions.catalog.registry.registry_for',side_effect=AssertionError('registry forbidden')):
            save_meta(self.lib,'local',{'copyright':'Manual'},{},identifier_changes={})
            save_identifiers(self.lib,'local',{'another':{'key':'value'}})
            with self.lib.database.connect() as c:
                self.assertEqual(identifiers_for(c,'local'),{**saved,'another':{'key':'value'}})
            with self.assertRaises(ValueError): save_meta(self.lib,'local',{}, {},identifier_changes={'unknown-provider':'raw reference'})
            with self.lib.database.connect() as c:
                self.assertEqual(identifiers_for(c,'local'),{**saved,'another':{'key':'value'}})
                self.assertEqual(c.execute("SELECT json_extract(meta, '$.copyright') FROM album_meta WHERE album_id=?",('local',)).fetchone()[0],'Manual')

    def test_link_lookup_uses_explicit_registry_even_for_memory_database(self):
        import sqlite3
        from backend.extensions.catalog.registry import ProviderRegistry
        registry=ProviderRegistry(self.data)
        path=registry.path/'mora.json'
        cfg=json.loads(path.read_text());cfg['identity']['storageKey']='fixture_key';path.write_text(json.dumps(cfg));registry.reload()
        c=sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.execute('CREATE TABLE album_meta(album_id TEXT,identifiers TEXT)')
        records=normalize_links({'mora':MORA_URL},registry)
        self.assertEqual(records,{'mora':{'fixture_key':MORA_URL}})
        c.execute('INSERT INTO album_meta VALUES(?,?)',('local',json.dumps(records)))
        statements=[];c.set_trace_callback(statements.append)
        self.assertEqual(links_for(c,'local',registry),{'mora':MORA_URL})
        self.assertFalse(any('PRAGMA' in statement.upper() for statement in statements))

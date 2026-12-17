import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.extensions.catalog.registry import registry_for
from backend.extensions.catalog.identifiers import links_for, normalize_links, cache_key
from backend.extensions.metadata_cache import MetadataCache
from backend.extensions.catalog.results import CatalogError
from backend.library.service import Library
from backend.metadata.album import save_meta, relocate_meta

from backend.extensions.online_metadata_manager.service import MetadataManager


MORA_URL = 'https://mora.jp/package/43000074/TCJPR0000393903/'
APPLE_URL = 'https://music.apple.com/jp/album/test/123'


def apple_raw():
    return json.dumps({'data':[{'id':'123','type':'albums','attributes':{'url':APPLE_URL,'name':'Album','artistName':'Artist','trackCount':1,'copyright':'℗ 2025 Label'},'relationships':{'tracks':{'data':[{'id':'321','type':'songs','attributes':{'name':'Song','composerName':'鎖那 & 岸田勇気','discNumber':1,'trackNumber':1,'durationInMillis':100000}}]}}}]},ensure_ascii=False).encode()


class PersistedAssociationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.data=Path(temp.name)/'data'
        self.lib=Library(self.data,self.data/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c,dict(id='song',library_id='root', rel='song.flac',album_id='local',artist='Artist',albumartist='Artist',album='Album',title='Song',disc=1,track=1,available=1,duration=100,tags='[]',search='Song'))

    def test_cache_table_belongs_to_extension_consumer_and_survives_restart(self):
        with self.lib.database.connect() as c:
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='metadata_cache'").fetchone())
        cache=MetadataCache(self.data)
        cache.save('apple','123','catalog','jp',b'{"test":1}')
        reopened=Library(self.data,self.data/'config.json')
        with reopened.database.connect() as c:
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='metadata_cache'").fetchone())
        self.assertEqual(cache.path, self.data/'metadata_cache.sqlite3')
        with cache.db() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM metadata_cache').fetchone()[0],1)
            self.assertEqual({r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")},{'metadata_cache'})
        self.assertEqual(MetadataCache(self.data).load('apple','123','catalog','jp')[0],b'{"test":1}')

    def test_old_main_cache_schema_is_rejected_without_migration(self):
        import sqlite3
        from backend.extensions.cache_schema import METADATA_SCHEMA
        with self.lib.database.connect() as c:
            c.execute(METADATA_SCHEMA)
            c.execute("INSERT INTO metadata_cache VALUES('apple','old','jp','ja',X'7B7D','{}','old')")
        with self.assertRaisesRegex(sqlite3.OperationalError, 'Obsolete library schema'):
            Library(self.data,self.data/'config.json')
        self.assertFalse((self.data/'metadata_cache.sqlite3').exists())
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT product_ref FROM metadata_cache').fetchone()[0],'old')

    def test_cache_cleanup_rollback_and_library_write_reservation(self):
        import sqlite3
        from backend.extensions import cache_repository
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        cache=svc.metadata.cache
        for ref in ('a','b'):
            cache.save('retired',ref,'','',b'{}')
        rows=svc.cache_list({})['products']
        selection={'products':[{k:r[k] for k in ('provider','ref','signature')} for r in rows]}
        original=cache_repository.delete_product
        calls=[]
        def delete(c, provider, ref):
            with sqlite3.connect(self.lib.database.path,timeout=0) as other:
                with self.assertRaisesRegex(sqlite3.OperationalError,'locked'):
                    other.execute('BEGIN IMMEDIATE')
            calls.append(ref)
            if len(calls)==2: raise RuntimeError('injected second delete failure')
            return original(c,provider,ref)
        with patch.object(cache_repository,'delete_product',side_effect=delete):
            with self.assertRaisesRegex(RuntimeError,'injected'):
                svc.cache_clean(selection)
        self.assertEqual(len(calls),2)
        self.assertEqual(len(svc.cache_list({})['products']),2)
        self.assertEqual(svc.cache_clean(selection)['snapshots'],2)

    def test_obsolete_file_cache_is_never_loaded_or_migrated(self):
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        legacy=self.data/'metadata_cache/apple/jp/123.json'
        legacy.parent.mkdir(parents=True); raw=apple_raw(); legacy.write_bytes(raw)
        key=('apple','123','jp','ja')
        with self.assertRaises(FileNotFoundError):MetadataCache(self.data).load(*key)
        params={'provider':'apple','url':APPLE_URL,'field':'copyright'}
        with patch.object(svc.metadata.adapter('apple').client,'catalog',side_effect=AssertionError('network forbidden')):
            with self.assertRaises(CatalogError) as err:svc.metadata.candidate(params,{},cache_only=True)
            self.assertEqual(err.exception.code,'cache_missing')
        self.assertEqual(legacy.read_bytes(),raw)
        with svc.metadata.cache.db() as c:self.assertEqual(c.execute('SELECT count(*) FROM metadata_cache').fetchone()[0],0)

    def test_links_are_confirmed_atomic_reused_after_restart_and_relocated(self):
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        raw=apple_raw()
        params={'albumId':'local','provider':'apple','url':APPLE_URL,'field':'copyright'}
        with patch.object(svc.metadata.adapter('apple').client,'catalog',return_value=json.loads(raw)) as network:
            candidate=svc.fetch_metadata(params);self.assertEqual(network.call_count,2)
        self.assertEqual(svc.metadata_context(params)['links'],{})
        save_meta(self.lib,'local',candidate['meta'],{'copyright':'apple'},identifier_changes=normalize_links({'apple':candidate['url'],'mora':MORA_URL+'?test=1'}, registry_for(self.lib.data)))
        self.lib=Library(self.data,self.data/'config.json');svc2=MetadataManager(self.lib);self.addCleanup(svc2.close)
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        links=svc2.metadata_context(params)['links'];self.assertEqual(links,{'apple':'123','mora':MORA_URL})
        profile=svc2.get_settings({})['profile'];profile['track']['composer']=['apple'];svc2.save_settings({'profile':profile})
        with patch.object(svc2.metadata.adapter('apple').client,'catalog',side_effect=AssertionError('network forbidden')):
            again=svc2.fetch_metadata(dict(params,url=links['apple'],field='composer'))
            self.assertEqual(again['cacheOrigin'],'cache');self.assertEqual(again['trackCredits'][0]['composer'],['鎖那','岸田勇気'])
        with self.assertRaises(ValueError):save_meta(self.lib,'local',{}, {},identifier_changes=normalize_links({'apple':'456','mora':'https://evil.test/package/a/b/'}, registry_for(self.lib.data)))
        with self.lib.database.connect() as c:self.assertEqual(links_for(c,'local', registry_for(self.lib.data)),links)
        save_meta(self.lib,'local',{}, {}) # clear metadata but not links
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET album_id='new' WHERE id='song'");relocate_meta(c,{'local':{'new'}})
            self.assertEqual(links_for(c,'local', registry_for(self.lib.data)),{});self.assertEqual(links_for(c,'new', registry_for(self.lib.data)),links)

    def test_unassociated_cache_cleanup_protects_native_shared_and_orphan_references(self):
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        cache=svc.metadata.cache
        def put(ref,locale='ja'):
            raw=apple_raw().replace(b'/123',('/'+ref).encode()).replace(b'"123"',('"'+ref+'"').encode())
            cache.save('apple',ref,'jp',locale,raw)
        for ref in ('123','124','125','126','127','128'):put(ref)
        put('128','en')
        save_meta(self.lib,'local',{'copyright':'Rights'},{'copyright':'apple'},identifier_changes={'apple':{'id':'123'}})
        with self.lib.database.connect() as c:
            c.execute("INSERT INTO album_meta(album_id,identifiers,meta,sources) VALUES(?,?,'{}','{}')",('orphan',json.dumps({'apple':{'id':'124'}})))
            c.execute("UPDATE tracks SET tags=?,source=?,available=0 WHERE id='song'",(json.dumps([['ALBUMID','125']]),'apple music'))
        cache.save('apple','129','jp','ja',b'{}');cache.save('unknown','1','','',b'{}')
        with cache.using('apple','126'):
            result=svc.cache_list({});self.assertEqual({r['ref'] for r in result['products']},{'127','128','129','1'});self.assertEqual(result['unverified'],[])
            rows={r['ref']:r for r in result['products']};self.assertEqual(rows['128']['snapshotCount'],2)
            self.assertTrue(rows['129']['reason']);self.assertTrue(rows['1']['reason'])
            selection=lambda *refs: {'products':[{k:rows[r][k] for k in ('provider','ref','signature')} for r in refs]}
            put('127','en')
            with self.assertRaises(ValueError):svc.cache_clean(selection('127','128'))
            self.assertEqual(cache.load('apple','128','jp','ja')[0],apple_raw().replace(b'/123',b'/128').replace(b'"123"',b'"128"'))
            # A newly saved association invalidates a previously selected group.
            with self.lib.database.connect() as c:c.execute("UPDATE album_meta SET identifiers=? WHERE album_id='local'",(json.dumps({'apple':{'id':'128'}}),))
            with self.assertRaises(ValueError):svc.cache_clean(selection('128'))
            rows={r['ref']:r for r in svc.cache_list({})['products']};self.assertEqual(svc.cache_clean(selection('127','129','1'))['snapshots'],4)
        with cache.db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM metadata_cache WHERE product_ref='127'").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT count(*) FROM metadata_cache WHERE product_ref='128'").fetchone()[0],2)
            self.assertEqual(c.execute("SELECT count(*) FROM metadata_cache WHERE product_ref IN ('129','1')").fetchone()[0],0)
        with self.lib.database.connect() as c:
            self.assertEqual(json.loads(c.execute("SELECT meta FROM album_meta WHERE album_id='local'").fetchone()[0])['copyright'],'Rights')

    def test_pending_qobuz_and_mora_native_product_remain_protected(self):
        from metadata.test_qobuz_metadata import response, AID
        svc=MetadataManager(self.lib);self.addCleanup(svc.close);cache=svc.metadata.cache
        _,raw,ctx=response();cache.save('qobuz',AID,'history','',raw,ctx)
        path=self.data/'extensions'/'qobuz'/'tasks'/'pending'/'task.json';path.parent.mkdir(parents=True)
        path.write_text(json.dumps({'id':'pending','state':'paused','album':{'id':AID}}))
        key=cache_key('mora',MORA_URL,svc.metadata.registry)
        cache.save(*key,('moraCallback('+json.dumps({'title':'Album','artistName':'Artist','trackList':[{'distPartNo':'native-release'}]})+');').encode())
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET tags=? WHERE id='song'",(json.dumps([['8e90f26b-372a-5c8c-bb05-1ec0f36ee60c','native-release']]),))
        self.assertEqual(svc.cache_list({})['products'],[])
        path.write_text(json.dumps({'id':'pending','state':'completed','album':{'id':AID}}))
        result=svc.cache_list({});self.assertEqual([r['provider'] for r in result['products']],['qobuz'])
        chosen={k:result['products'][0][k] for k in ('provider','ref','signature')}
        path.write_text(json.dumps({'id':'pending','state':'paused','album':{'id':AID}}))
        with self.assertRaises(ValueError):svc.cache_clean({'products':[chosen]})

    def test_missing_source_cleanup_is_blocked_if_real_reference_appears(self):
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        cache=svc.metadata.cache
        cache.save('retired','demo-1','','',b'{}')
        row=svc.cache_list({})['products'][0]
        selection={'products':[{k:row[k] for k in ('provider','ref','signature')}]}
        with self.lib.database.connect() as c:
            c.execute("INSERT INTO album_meta(album_id,identifiers,meta,sources) VALUES(?,?,'{}','{}')",('local',json.dumps({'retired':{'id':'demo-1'}})))
        result=svc.cache_list({});self.assertEqual(result['products'],[]);self.assertEqual(result['unverified'][0]['ref'],'demo-1')
        with self.assertRaises(ValueError):svc.cache_clean(selection)
        with self.lib.database.connect() as c:c.execute("UPDATE album_meta SET identifiers='{}' WHERE album_id='local'")
        self.assertEqual(svc.cache_clean(selection)['snapshots'],1)

    def test_corrupt_snapshot_does_not_hide_valid_native_evidence(self):
        svc=MetadataManager(self.lib);self.addCleanup(svc.close);cache=svc.metadata.cache
        key=cache_key('mora',MORA_URL,svc.metadata.registry)
        cache.save(*key,('moraCallback('+json.dumps({'title':'Album','artistName':'Artist','trackList':[{'distPartNo':'native-release'}]})+');').encode())
        cache.save(key[0],key[1],'bad','',b'{}')
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET tags=? WHERE id='song'",(json.dumps([['8e90f26b-372a-5c8c-bb05-1ec0f36ee60c','native-release']]),))
        self.assertEqual(svc.cache_list({})['products'],[])
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET tags='[]' WHERE id='song'")
        row=svc.cache_list({})['products'][0];self.assertTrue(row['reason']);self.assertEqual(row['title'],'Album')
        self.assertEqual(svc.cache_clean({'products':[{k:row[k] for k in ('provider','ref','signature')} ]})['snapshots'],2)

"""Provider configuration, real local HTTP adapter and result-state regressions."""
import copy
import gzip
import io
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from backend.extensions.catalog.identifiers import links_for, normalize_links
from backend.library.service import Library
from backend.core.json_store import atomic_json
from backend.extensions.catalog.registry import validate, ProviderRegistry, registry_for
from backend.extensions.catalog.mapping import album_fields, extract, path_value
from backend.extensions.catalog.metadata import HttpJsonProvider, OnlineMetadata
from backend.extensions.catalog import handlers
from backend.extensions.catalog.contracts import FieldStatus, MetadataAction
from backend.extensions.catalog.results import FieldResult, field_result, wire_results
from backend.metadata.contract import ReleaseType
from backend.extensions.contracts import SettingsAction
from backend.extensions.catalog import ototoy
from backend.extensions.catalog.identifiers import cache_key
from backend.extensions.catalog.results import CatalogError
from backend.extensions.online_metadata_manager.service import MetadataManager
from metadata.test_support import manager_for, project_for_tests
from backend.metadata.album import save_meta
from backend.metadata.repository import get_meta, identifiers_for
from backend.metadata.repository import saved
from metadata.test_track_meta import local


class RegistryTests(unittest.TestCase):
    def test_registered_adapter_is_lazy_independent_and_constructed_once(self):
        made=[]
        def factory(data_dir):
            instance=object(); made.append((data_dir,instance)); return instance
        with patch.dict(handlers._ADAPTERS,{},clear=True):
            handlers.register_adapter('fixture',factory)
            first=OnlineMetadata(); second=OnlineMetadata()
            self.assertEqual(made,[])
            self.assertFalse(hasattr(first,'apple')); self.assertFalse(hasattr(first,'qobuz'))
            found=[]
            threads=[threading.Thread(target=lambda:found.append(first.adapter('fixture'))) for _ in range(8)]
            for thread in threads: thread.start()
            for thread in threads: thread.join()
            self.assertEqual(len(made),1)
            self.assertTrue(all(value is made[0][1] for value in found))
            self.assertIsNot(first.adapter('fixture'),second.adapter('fixture'))
            with self.assertRaises(ValueError): handlers.register_adapter('fixture',factory)

    def test_removed_provider_modules_do_not_block_other_sources_or_native_tags(self):
        import os
        import shutil
        import subprocess
        import sys

        root = Path(__file__).resolve().parents[3]
        # Leave the persisted manifests in place and actually remove provider code.
        # A fresh process rules out accidentally passing through cached imports.
        code = r"""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from backend.library.service import Library
from backend.library.sources import MORA_MARKER, MORA_TRACK, MORA_ISRC, detect_source
from backend.metadata.track import isrc_tags
from backend.extensions.catalog.contracts import MetadataAction
from backend.extensions.catalog.results import CatalogError
from backend.extensions.catalog.product_facts import local_row
from backend.extensions.online_metadata_manager.service import MetadataManager
from backend.extensions.album_organizer.service import AlbumOrganizer

provider = sys.argv[1]
with tempfile.TemporaryDirectory() as temp:
    base = Path(temp)
    library = Library(base/'data', base/'config.json')
    with library.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(library.data.parent / 'fixture-r')))
    row = dict(id='q', library_id='r', rel='q.flac', album_id='a', artist='Artist', albumartist='Artist',
               album='Album', title='Song', disc=1, track=1, source='Qobuz', codec='FLAC', available=1,
               duration=100, tags=json.dumps([('COMMENT','https://play.qobuz.com/album/abc'),
                                             ('ALBUMID','abc'),('TRACKID','42')]), search='Song')
    with library.database.connect() as c:
        library.indexer.index_track(c,row)
    service = MetadataManager(library)
    organizer = AlbumOrganizer(library)
    assert service.metadata_context({'albumId':'a','field':'identifiers'})['native']['qobuzId']=='abc'
    settings=service.get_settings({})
    assert settings['fieldProviders']['track']['composer']==['apple','mora','qobuz','tag']
    registry = service.metadata.registry
    assert provider in registry.ids()
    descriptor=next(p for p in settings['providerDetails'] if p['id']==provider)
    assert descriptor['enabled']  # Valid manifest; actual requested operation diagnoses missing code.
    assert local_row(row, registry.get('qobuz'), ['abc'])['provider_id']=='42'
    m = dict(row, source='mora', tags=json.dumps([(MORA_MARKER,'10006001'),(MORA_TRACK,'123'),(MORA_ISRC,'JPABC2300001')]))
    assert local_row(m, registry.get('mora'), [])['provider_id']=='123'
    assert isrc_tags(m)==['JPABC2300001']
    assert detect_source({MORA_MARKER:['10006001']},'Album/q.flac')=='mora'
    assert 'qobuz' not in service.metadata._adapters
    if provider=='qobuz':
        action = lambda: service.actions[MetadataAction.PROVIDER_SETTINGS]({'provider':'qobuz','action':'settings.get','params':{}})
    else:
        action = lambda: service.search_metadata({'provider':provider,'albumId':'a','field':'description','keyword':'Album'})
    try:
        action()
    except CatalogError as exc:
        assert exc.code=='config_invalid', (exc.code,str(exc))
    else:
        raise AssertionError('missing provider must report its own failure')
    with patch.object(service.metadata.adapter('apple'),'search',return_value=[{'url':'123'}]) as search:
        assert service.search_metadata({'provider':'apple','albumId':'a','field':'identifiers','keyword':'Album'})==[{'url':'123'}]
        search.assert_called_once()
    assert service.metadata_context({'albumId':'a','field':'identifiers'})['native']['qobuzId']=='abc'
    organizer.close()
"""
        for provider in ('mora','qobuz','ototoy'):
            with self.subTest(provider=provider), tempfile.TemporaryDirectory() as temp:
                target = Path(temp)
                shutil.copytree(root/'backend',target/'backend',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
                shutil.copytree(root/'contracts',target/'contracts')
                (target/'backend/extensions/catalog'/f'{provider}.py').unlink()
                if provider=='qobuz':
                    shutil.rmtree(target/'backend/extensions/qobuz_provider')
                run = subprocess.run([sys.executable,'-c',code,provider],cwd=target,
                                     env={**os.environ,'PYTHONPATH':str(target)},capture_output=True,text=True,timeout=30)
                self.assertEqual(run.returncode,0,run.stdout+run.stderr)

    def test_provider_import_failure_stays_local_and_is_not_a_cache_miss(self):
        import os
        import shutil
        import subprocess
        import sys
        root=Path(__file__).resolve().parents[3]
        code=r"""
import json, sys, tempfile
from pathlib import Path
from unittest.mock import patch
from backend.library.service import Library
from backend.extensions.catalog.metadata import OnlineMetadata
from backend.extensions.catalog.identifiers import cache_key
from backend.extensions.catalog.results import CatalogError
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp); library=Library(base/'data',base/'config.json')
    with library.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(library.data.parent / 'fixture-r')))
    svc=OnlineMetadata(library.data)
    assert 'backend.extensions.catalog.mora' not in sys.modules
    url='https://mora.jp/package/123/ABC/'
    # Use the actual stored raw response; key is based on the known correct normalized URL.
    from backend.core.identity import ident
    svc.cache.save('mora', ident('/package/123/ABC'), '', '', 'moraCallback({});')
    for op in (lambda:svc.search({'provider':'mora','keyword':'Album'}),
               lambda:svc.candidate({'provider':'mora','field':'identifiers','url':url},{},cache_only=True)):
        try: op()
        except CatalogError as exc: assert exc.code=='config_invalid',(exc.code,str(exc))
        else: raise AssertionError('broken provider must report an error')
    with patch.object(svc.adapter('apple'),'search',return_value=[{'url':'123'}]):
        assert svc.search({'provider':'apple','keyword':'Album'})==[{'url':'123'}]
"""
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            shutil.copytree(root/'backend',target/'backend',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            shutil.copytree(root/'contracts',target/'contracts')
            (target/'backend/extensions/catalog/mora.py').write_text('raise RuntimeError("broken optional module")\n')
            run=subprocess.run([sys.executable,'-c',code],cwd=target,env={**os.environ,'PYTHONPATH':str(target)},capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)

    def test_independent_json_provider_survives_missing_apple_and_optional_capability(self):
        import os, shutil, subprocess, sys
        root=Path(__file__).resolve().parents[3]
        code=r"""
import json,tempfile
from pathlib import Path
from unittest.mock import patch
from backend.library.service import Library
from backend.extensions.catalog.metadata import OnlineMetadata,HttpJsonProvider
from backend.extensions.catalog.identifiers import product_ref
from backend.metadata.album import FIELDS as AF
from backend.metadata.track import FIELDS as TF
with tempfile.TemporaryDirectory() as d:
 p=Path(d); lib=Library(p/'data',p/'config.json'); svc=OnlineMetadata(lib.data); reg=svc.registry
 with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(lib.data.parent / 'fixture-root')))
 cfg={'id':'fixture','label':'Fixture Catalog','enabled':True,'api':{'baseUrl':'https://example.invalid','search':{'path':'/search','items':'results','fields':{'catalog':'id','title':'title'}},'metadata':{'path':'/albums/$id','fields':{'catalog':'id','title':'title'}}},'response':{'albumRoot':'$.album','tracksRoot':'$.tracks','trackAttributes':'$'},'mapping':{'album':{k:None for k in AF},'track':{k:None for k in TF}},'matching':{'remoteTrack':{'id':'id','title':'title'}}}
 cfg['mapping']['album']['release_type']={'handler':'release_type_from_title','inputs':{'title':'title','compilation':'compilation'}}
 cfg['mapping']['album']['description']={'handler':'ototoy.description'}
 (reg.path/'fixture.json').write_text(json.dumps(cfg)); reg.reload()
 assert 'fixture' in reg.ids(),reg.errors
 assert product_ref('apple','123',reg)=='123'
 with patch.object(HttpJsonProvider,'request',return_value=json.dumps({'results':[{'id':'r1','title':'Album'}]})) as req:
  assert len(svc.search({'provider':'fixture','keyword':'Album'}))==1
  req.assert_called_once()
 with patch.object(HttpJsonProvider,'request',return_value=json.dumps({'album':{'id':'r1','title':'Album - EP','compilation':False},'tracks':[]})) as req:
  result=svc.candidate({'provider':'fixture','field':'identifiers','url':'r1'}, {})
  assert result['meta']['release_type']=='EP',result
  assert result['albumFieldResults']['description'].reason=='config_invalid',result
  req.assert_called_once()
"""
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            shutil.copytree(root/'backend',target/'backend',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            shutil.copytree(root/'contracts',target/'contracts')
            for name in ('apple','ototoy'):
                (target/f'backend/extensions/catalog/{name}.py').unlink()
            run=subprocess.run([sys.executable,'-c',code],cwd=target,env={**os.environ,'PYTHONPATH':str(target)},capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)

    def test_invalid_manifest_is_quarantined_without_affecting_other_providers(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            lib=Library(base/'data',base/'config.json')
            with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(lib.data.parent / 'fixture-root')))
            service=manager_for(lib)
            registry=service.metadata.registry
            path=registry.path/'mora.json'
            original=path.read_bytes()
            before=registry.signature()
            path.write_text('{',encoding='utf-8')
            settings=service.reload_providers({})
            self.assertEqual(registry.ids(),['apple','qobuz','ototoy'])
            self.assertIn(path.name,settings['providerErrors'])
            self.assertNotEqual(before,registry.signature())
            self.assertEqual(path.read_text(),'{')
            fresh=ProviderRegistry(registry.path)
            self.assertEqual(fresh.ids(),registry.ids())
            self.assertEqual(fresh.errors,registry.errors)
            with patch.object(service.metadata.adapter('apple'),'search',return_value=[{'url':'123'}]):
                self.assertEqual(service.metadata.search({'provider':'apple','keyword':'Album'}),[{'url':'123'}])
            path.write_bytes(original)
            self.assertEqual(service.reload_providers({})['providerErrors'],{})
            self.assertEqual(registry.ids(),['apple','mora','qobuz','ototoy'])
            self.assertEqual(registry.signature(),before)
            duplicate=registry.path/'duplicate.json'
            duplicate.write_bytes(original)
            settings=service.reload_providers({})
            self.assertEqual(set(settings['providerErrors']),{path.name,duplicate.name})
            self.assertEqual(registry.ids(),['apple','qobuz','ototoy'])
            duplicate.unlink()
            self.assertEqual(service.reload_providers({})['providerErrors'],{})
            self.assertEqual(registry.signature(),before)

    def test_qobuz_settings_actions_construct_adapter_only_on_request(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            library=Library(base/'data',base/'config.json')
            with library.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(library.data.parent / 'fixture-r')))
            service=manager_for(library)
            self.assertNotIn('qobuz',service.metadata._adapters)
            service.get_settings({})
            self.assertNotIn('qobuz',service.metadata._adapters)
            connection=Mock()
            with patch.dict(handlers._ADAPTERS,{'qobuz':Mock(return_value=SimpleNamespace(connection=connection))}):
                factory=handlers._ADAPTERS['qobuz']
                for action,method in ((SettingsAction.GET,'get_settings'),
                                      (SettingsAction.SAVE,'save_settings'),
                                      (SettingsAction.DISCOVER,'discover'),
                                      (SettingsAction.TEST,'test_connection')):
                    params={'fixture':method}
                    expected=getattr(connection,method).return_value
                    self.assertIs(service.actions[MetadataAction.PROVIDER_SETTINGS]({'provider':'qobuz','action':action,'params':params}),expected)
                    getattr(connection,method).assert_called_once_with(params)
                factory.assert_called_once_with(library.data)

    def test_field_result_has_enum_and_explicit_wire_boundary(self):
        cfg=registry_for().get('apple')
        result=extract(cfg,'album','release_type',{'name':'Foo - EP','isCompilation':False})
        self.assertIsInstance(result,FieldResult)
        self.assertIs(result.status,FieldStatus.AVAILABLE)
        self.assertEqual(result.value,ReleaseType.EP.value)
        self.assertEqual(wire_results({'rows':[result]}),{'rows':[{'status':'available','value':'EP','reason':None,'message':None}]})
        with self.assertRaises(TypeError):field_result('available')
        self.assertIs(extract(cfg,'track','lyricist',{}).status,FieldStatus.UNSUPPORTED)
        self.assertEqual(SettingsAction.GET,'settings.get')
        self.assertEqual(MetadataAction.BATCH,'metadata.batch')

    def test_fixed_mapping_matrix_and_roots(self):
        r = registry_for()
        expected = {
            'apple': (['editorialNotes.standard','releaseDate','copyright',{'path':'genreNames','resource':'album_en'},'recordLabel',{'handler':'release_type_from_title','inputs':{'title':'name','compilation':'isCompilation'}}],
                      ['composerName',None,None,None,{'handler':'apple.credits_value','resource':'tracks_en','joinBy':'track_id'},{'path':'genreNames','resource':'tracks_en','joinBy':'track_id'},None,'isrc','releaseDate']),
            'mora': (['packageComment','dispStartDate','master',None,'labelcompanyname',None], ['composer','lyrics','arranger','producer',{'handler':'mora.credits_value'},None,'master',None,'startDate']),
            'qobuz': (['description','release_date_original','copyright',None,'label.name',None], ['composer.name',None,None,None,{'handler':'qobuz.credits_value'},None,'copyright','isrc','release_date_original'])}
        ak='description release_date copyright genre record_label release_type'.split()
        tk='composer lyricist arranger producer credits genre copyright isrc release_date'.split()
        for p,(a,t) in expected.items():
            self.assertEqual(r.get(p)['mapping'],{'album':dict(zip(ak,a)),'track':dict(zip(tk,t))})
        apple=r.get('apple'); mora=r.get('mora'); q=r.get('qobuz')
        self.assertEqual(apple['response']['albumRoot'],'$.data[0].attributes')
        self.assertEqual(mora['response']['tracksRoot'],'$.trackList')
        self.assertEqual(q['response']['tracksRoot'],'$.tracks.items')
        self.assertEqual(path_value({'data':[{'attributes':{'name':'Album'}}]},'$.data[0].attributes.name'),'Album')
        self.assertEqual(album_fields(mora,{'packageComment':'','metaDescription':'No','dispStartDate':'2022/01/01 00:00:00','startDate':'2026/01/01 00:00:00'})[0],{'release_date':'2022-01-01'})
        self.assertEqual(extract(apple,'album','description',{'editorialNotes':{'short':'No'}}).status,'missing')
        self.assertEqual(extract(apple,'track','lyricist',{'lyricistName':'No'}).status,'unsupported')
        self.assertEqual(extract(mora,'track','producer',{}).status,'missing')
        self.assertEqual(extract(q,'track','composer',{'composer':'invalid'}).status,'unavailable')
        self.assertEqual(extract(apple,'album','genre',{'genreNames':['Japanese']}).status,'unavailable')
        self.assertEqual(extract(apple,'album','release_type',{'name':'Foo - EP','isCompilation':False}).value,'EP')
        with self.assertRaises(CatalogError): album_fields(apple,{'bad':{}})

    def test_provider_directory_is_authoritative_and_identifiers_are_provider_owned(self):
        with tempfile.TemporaryDirectory() as temp:
            registry, policy_path = project_for_tests(temp)
            lib=Library(Path(temp)/'data',Path(temp)/'config.json')
            service=MetadataManager(lib,policy_path=policy_path,registry=registry)
            self.assertEqual(registry.path,Path(temp)/'project-config/providers')
            self.assertFalse((lib.data/'extensions/catalog/providers').exists())
            self.assertNotIn('role',registry.get('ototoy'))
            self.assertEqual(registry.ids(),['apple','mora','qobuz','ototoy'])
            self.assertEqual(service.providers({'field':'identifiers'}),['apple','mora','qobuz'])
            self.assertIn('ototoy',service.providers({'field':'description'}))

            from backend.extensions.catalog.identifiers import links_from_identifiers, product_ref
            url='https://mora.jp/package/43000074/TCJPR0000393903/'
            ototoy_url='https://ototoy.jp/_/default/p/123/'
            identifiers={'mora':{'url':url},'ototoy':{'id':'123'}}
            links=links_from_identifiers(identifiers,registry)
            self.assertEqual(links,{'mora':url,'ototoy':'123'})
            self.assertEqual(product_ref('mora',url,registry),url)
            expected_identity={'mora':{'url':url},'ototoy':{'id':'123'}}
            self.assertEqual(normalize_links({'mora':url,'ototoy':ototoy_url},registry),expected_identity)
            with self.assertRaises(ValueError): normalize_links({'unknown_provider':url},registry)

            with patch('backend.extensions.online_metadata_manager.service.save_meta',return_value='saved') as save:
                result=service.save_metadata({'albumId':'album','links':{'mora':url},'meta':{'track':{'composer':['Name']}},'sources':{}})
            self.assertEqual(result,'saved')
            self.assertEqual(save.call_args.args[5],{'mora':{'url':url}})

            profile=service.policy()
            profile['album']['description'].append('ototoy')
            service.save_settings({'profile':profile})
            self.assertIn('ototoy',service.providers({'field':'identifiers'}))
            self.assertIn('ototoy',service.source_policy.association_targets())
            for fields in profile.values():
                for field, providers in fields.items():
                    fields[field]=[provider for provider in providers if provider!='mora']
            profile['track']['composer']=['unknown_provider']
            service.save_settings({'profile':profile})
            self.assertEqual(service.providers({'field':'identifiers'}),['apple','qobuz','ototoy'])
            self.assertEqual(service.source_policy.association_targets(),['apple','qobuz','ototoy'])
            self.assertNotIn('unknown_provider',service.providers({'field':'identifiers'}))

    def test_release_date_requires_complete_calendar_date_for_all_providers(self):
        registry=registry_for()
        for provider,album_key,track_key in (('apple','releaseDate','releaseDate'),('mora','dispStartDate','startDate'),('qobuz','release_date_original','release_date_original')):
            cfg=registry.get(provider)
            for scope,key in (('album',album_key),('track',track_key)):
                for invalid in ('2024','2024-02','2023-02-29','0000-01-01'):
                    with self.subTest(provider=provider,scope=scope,value=invalid):
                        self.assertEqual(extract(cfg,scope,'release_date',{key:invalid}).reason,'value_invalid')
                result=extract(cfg,scope,'release_date',{key:'2024-02-29'})
                self.assertEqual(result.status,'available')
                self.assertEqual(result.value,'2024-02-29' if scope=='album' else ['2024-02-29'])

    def test_custom_http_registry_end_to_end(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        lib=Library(Path(temp.name)/'data',Path(temp.name)/'config.json'); svc=manager_for(lib)
        with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(lib.data.parent / 'fixture-root')))
        with lib.database.connect() as c:
            lib.indexer.index_track(c,local('a','Song',1))
            lib.indexer.index_track(c,local('b','Other',2))
        remote={'album':{'id':'r1','title':'Album','artist':'Artist','about':'Text'},'tracks':[
            {'id':'t1','title':'Song','disc':1,'number':1,'duration':100,'credits':{'composer':['Artist A'],'alternate':['Artist B']}},
            {'id':'t2','title':'Other','disc':1,'number':2,'duration':100,'credits':{}}]}
        calls=[]
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                calls.append(self.path)
                if self.path.startswith('/search?'):
                    body={'results':[remote['album']]}
                elif self.path=='/albums/r1': body=remote
                else: self.send_error(404); return
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(body).encode())
            def log_message(self,*args): pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        cfg={'id':'fixture','label':'Fixture Catalog','enabled':True,
             'api':{'baseUrl':f'http://127.0.0.1:{server.server_port}','allowHttp':True,
                    'search':{'path':'/search','params':{'q':'$keyword'},'items':'results','fields':{'catalog':'id','title':'title','artist':'artist'}},
                    'metadata':{'path':'/albums/$id','fields':{'catalog':'id','title':'title','artist':'artist'}}},
             'response':{'albumRoot':'$.album','tracksRoot':'$.tracks','trackAttributes':'$'},
             'mapping':{scope:{k:None for k in fields} for scope,fields in svc.metadata.registry.get('apple')['mapping'].items()},
             'matching':{'remoteTrack':{'id':'id','title':'title','disc':'disc','track':'number','duration':'duration'}}}
        cfg['mapping']['album']['description']='about'; cfg['mapping']['track']['genre']='credits.composer'
        path=svc.metadata.registry.path/'fixture.json'; atomic_json(path,cfg)
        settings=svc.reload_providers({}); self.assertEqual(settings['profile']['track']['genre'],['apple'])
        self.assertIn('fixture',svc.metadata.registry.ids())
        base={'albumId':'album','provider':'fixture','field':'track_genre'}
        context=svc.metadata_context(base);self.assertEqual(context['preferredProvider'],'apple')
        self.assertTrue(next(x for x in context['providerDetails'] if x['id']=='fixture')['supportsField'])
        hit=svc.search_metadata(dict(base,keyword='A & B'))[0];self.assertEqual(hit['url'],'r1');self.assertIn('q=A+%26+B',calls[0])
        data=svc.fetch_metadata(dict(base,url='r1'));self.assertEqual(data['trackCredits'][0]['genre'],['Artist A']);self.assertEqual(data['trackCredits'][1]['fieldResult']['status'],'missing')
        # Policy-only preflight includes a newly configured provider in the canonical field order.
        policy=svc.policy();policy['track']['release_date']=['apple'];policy['track']['genre']=['fixture'];atomic_json(svc.policy_path,policy)
        preflight=svc.batch_metadata({'albumId':'album','scope':'track'})
        self.assertEqual(preflight['missingProviders'],['apple','mora','fixture'])
        svc.associate_metadata({'albumId':'album','links':{'fixture':'r1'}})
        with lib.database.connect() as c: self.assertEqual(links_for(c,'album', svc.metadata.registry)['fixture'],'r1')
        with self.assertRaises(CatalogError) as err: svc.fetch_metadata(dict(base,url='unknown'))
        self.assertEqual(err.exception.code,'product_not_found')
        policy=svc.policy();policy['track']['genre']=['fixture'];atomic_json(svc.policy_path,policy)
        fields={'album':[],'track':['genre']}; before=len(calls)
        with patch.object(HttpJsonProvider,'request',side_effect=AssertionError('network forbidden')):
            plan=svc.fill_preview({'albumId':'album','fields':fields});self.assertEqual(plan['writes'][0]['value'],['Artist A'])
            cfg['mapping']['track']['genre']='credits.alternate';atomic_json(path,cfg);svc.reload_providers({})
            with self.assertRaisesRegex(ValueError,'重新预览'): svc.fill_apply({'albumId':'album','fields':fields,'signature':plan['signature']})
            plan=svc.fill_preview({'albumId':'album','fields':fields});self.assertEqual(plan['writes'][0]['value'],['Artist B'])
            svc.fill_apply({'albumId':'album','fields':fields,'signature':plan['signature']})
            self.assertFalse(svc.fill_preview({'albumId':'album','fields':fields})['writes'])
        self.assertEqual(len(calls),before)
        with lib.database.connect() as c: self.assertEqual(saved(c,'a')['sources']['genre'],'fixture')
        signature=svc.metadata.registry.signature();bad=copy.deepcopy(cfg);bad['mapping']['track']['genre']={'handler':'unknown'};atomic_json(path,bad)
        settings=svc.reload_providers({})
        self.assertIn(path.name,settings['providerErrors'])
        self.assertNotEqual(signature,svc.metadata.registry.signature())
        self.assertNotIn('fixture',svc.metadata.registry.ids())
        self.assertEqual(svc.metadata.registry.ids(),['apple','mora','qobuz','ototoy'])
        atomic_json(path,cfg);svc.reload_providers({})
        self.assertEqual(svc.metadata.registry.get('fixture')['mapping']['track']['genre'],'credits.alternate')


class OtotoyProviderTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.lib=Library(Path(temp.name)/'data',Path(temp.name)/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        self.svc=manager_for(self.lib)
        self.registry=self.svc.metadata.registry
        self.pid='1266083'; self.url=ototoy.BASE+'/_/default/p/'+self.pid
        self.base={'albumId':'album','provider':'ototoy','field':'description'}
        with self.lib.database.connect() as c: self.lib.indexer.index_track(c,local('a','Song',1))
        self.og={'og:url':self.url,'og:locale':'ja_JP','og:title':'Album / Artist on OTOTOY Music Store',
                 'og:description':'SEO '+ototoy.MARKER+' TV アニメ ED &quot;テーマ&quot;\n\n第二段落',
                 'og:type':'music.album','og:image':'https://imgs.ototoy.jp/cover.jpg'}
        self.tracks={'result':'OK','count':1,'tracks':[dict(pcode=self.pid,code='1',title='Song',ptitle='Album',aname='Artist',
                       track_num='1',disc_num=None,duration='100',bit_depth='24',freq='48000')]}

    def test_sparse_mapping_and_field_capability_contexts(self):
        cfg=self.registry.get('ototoy'); self.assertNotIn('role',cfg)
        self.assertEqual([k for k,v in cfg['mapping']['album'].items() if v is not None],['description'])
        self.assertFalse(any(cfg['mapping']['track'].values()))
        sparse=copy.deepcopy(cfg); sparse['mapping']={'album':{},'track':{}}
        self.assertFalse(any(validate(sparse)['mapping']['album'].values()))
        sparse['mapping']['album']['typo']='no'
        self.assertNotIn('typo', validate(sparse)['mapping']['album'])
        self.assertEqual(self.registry.ids(),['apple','mora','qobuz','ototoy'])
        self.assertEqual(self.registry.association_targets(self.registry.ids()),self.registry.ids())
        from backend.extensions.catalog.track_credits import TRACK_FIELDS
        for field in ('identifiers',*cfg['mapping']['album'],*TRACK_FIELDS):
            ctx=self.svc.metadata_context(dict(self.base,field=field))
            self.assertEqual('ototoy' in ctx['providers'],field!='identifiers')
            detail=next((p for p in ctx['providerDetails'] if p['id']=='ototoy'),None)
            self.assertEqual(detail is not None,field!='identifiers')
            if detail is not None:
                self.assertEqual(detail['supportsField'],field=='description')
            self.assertNotEqual(ctx.get('preferredProvider'),'ototoy')
        with patch.object(ototoy,'read_album',return_value=self.og), patch.object(ototoy,'read_response',return_value=(json.dumps(self.tracks).encode(),{})):
            unsupported=self.svc.fetch_metadata(dict(self.base,field='composer',url=self.url))
        self.assertFalse(unsupported['trackFieldSupported'])
        with self.assertRaises(ValueError): self.svc.associate_metadata({'albumId':'album','links':{'ototoy':self.pid}})
        self.assertEqual(self.svc.metadata.provider(dict(provider='ototoy')),'ototoy')
        settings=self.svc.get_settings({})
        self.assertIn('ototoy',settings['fieldProviders']['album']['description'])
        self.assertNotIn('role',next(p for p in settings['providerDetails'] if p['id']=='ototoy'))
        self.assertEqual(next(p for p in settings['providerDetails'] if p['id']=='ototoy')['supported'],1)

    def test_stored_association_details_use_cache_and_saved_field_usage_without_network(self):
        with patch.object(ototoy,'read_album',return_value=self.og), patch.object(ototoy,'read_response',return_value=(json.dumps(self.tracks).encode(),{})):
            result=self.svc.fetch_metadata(dict(self.base,url=self.url))
        save_meta(self.lib,'album',result['meta'],{'description':'ototoy'},identifier_changes=normalize_links({'ototoy':self.pid},self.registry))
        params=dict(self.base,field='identifiers')
        with patch.object(ototoy,'open_response',side_effect=AssertionError('network forbidden')):
            ctx=self.svc.metadata_context(params)
            self.assertEqual(ctx['storedOnlyDetails']['ototoy'],dict(title='Album',artist='Artist',fields=['description']))
            self.assertNotIn('ototoy',ctx['providers'])
            save_meta(self.lib,'album',{'description':'Manual'},{'description':'custom'})
            self.assertEqual(self.svc.metadata_context(params)['storedOnlyDetails']['ototoy'],dict(title='Album',artist='Artist',fields=[]))
            with self.svc.metadata.cache.db() as c:
                c.execute('DELETE FROM metadata_cache WHERE provider=?',('ototoy',))
            self.assertEqual(self.svc.metadata_context(params)['storedOnlyDetails']['ototoy'],dict(fields=[]))
            self.assertEqual(self.svc.metadata_context(params)['identifiers'],{'ototoy':{'id':self.pid}})
            self.svc.associate_metadata({'albumId':'album','links':{'ototoy':None},'expectedIdentifiers':{'ototoy':{'id':self.pid}}})
            self.assertNotIn('ototoy',self.svc.metadata_context(params)['identifiers'])

    def test_cache_provenance_and_automatic_isolation(self):
        with patch.object(ototoy,'read_album',return_value=self.og), patch.object(ototoy,'read_response',return_value=(json.dumps(self.tracks).encode(),{})):
            result=self.svc.fetch_metadata(dict(self.base,url=self.url))
        self.assertEqual(result['meta'],{'description':'TV アニメ ED "テーマ"\n\n第二段落'})
        self.assertEqual(result['url'],self.pid); self.assertEqual(result['trackTitles'],['Song'])
        self.assertEqual(result['cacheOrigin'],'online'); self.assertEqual(result['format'],'json')
        self.assertEqual(json.loads(result['raw']),{'album':self.og,'track_response':self.tracks})
        self.assertNotIn('<html',result['raw'])
        with self.lib.database.connect() as c: self.assertEqual(identifiers_for(c,'album'),{})
        # A manual preview caches only structured data; adopting/saving the value writes its identity.
        save_meta(self.lib,'album',result['meta'],{'description':'ototoy'},identifier_changes=normalize_links({'ototoy':result['url']}, self.registry))
        with self.lib.database.connect() as c:
            self.assertEqual(identifiers_for(c,'album'),{'ototoy':{'id':self.pid}})
            self.assertEqual(get_meta(c,'album')['sources'],{'description':'ototoy'})
        self.assertEqual(self.svc.metadata_context(self.base)['links'],{'ototoy':self.pid})
        self.assertIn('ototoy',self.svc.metadata_context(dict(self.base,field='identifiers'))['links'])
        # Source Policy is the only control for automatic use and association search.
        profile=self.svc.policy(); profile['album']['description']=['ototoy','apple']
        self.svc.save_settings({'profile':profile})
        self.assertEqual(self.svc.policy()['album']['description'],['ototoy','apple'])
        self.assertIn('ototoy',self.svc.providers({'field':'identifiers'}))
        save_meta(self.lib,'album',{}, {}, identifier_changes=None)  # keep identifier and cache, clear field
        with patch.object(ototoy,'open_response',side_effect=AssertionError('network forbidden')):
            cached=self.svc.fetch_metadata(dict(self.base,url=self.pid))
            self.assertEqual(cached['cacheOrigin'],'cache')
            data=self.svc.fill_list({}); row=data['albums'][0]
            self.assertEqual(row['status'],{'apple':'unbound','mora':'unbound','ototoy':'cached'})
            self.assertIn('ototoy',row['links']); self.assertEqual(row['counts'],{'album':1,'track':0})
            self.assertIn('ototoy', [p['id'] for p in data['providerDetails']])
            plan=self.svc.fill_preview({'albumId':'album','fields':{'album':['description'],'track':[]}})
            self.assertTrue(any(w['field']=='description' and w['source']=='ototoy' for w in plan['writes']))
            batch=self.svc.batch_metadata({'albumId':'album','scope':'album','pendingLinks':{'ototoy':self.pid}},profile=profile)
            self.assertEqual(batch['results']['description']['source'],'ototoy'); self.assertNotIn('ototoy',batch.get('missingProviders',[]))
            # Source Policy explicitly places OTOTOY after mora, so an empty mora field falls through to OTOTOY.
            mora='https://mora.jp/package/123/CAT/'
            save_meta(self.lib,'album',{}, {},identifier_changes=normalize_links({'mora':mora}, self.registry))
            mora_data={'title':'Album','artistName':'Artist','packageId':'CAT','packageComment':'','trackList':[{'musicId':'1','title':'Song','trackNo':1}]}
            self.svc.metadata.cache.save(*cache_key('mora',mora),'moraCallback('+json.dumps(mora_data)+');')
            profile['album']['description']=['mora','ototoy']
            atomic_json(self.svc.policy_path,profile)
            plan=self.svc.fill_preview({'albumId':'album','fields':{'album':['description'],'track':[]}})
            self.assertEqual(plan['status']['mora'],'cached')
            self.assertTrue(any(w['field']=='description' and w['source']=='ototoy' for w in plan['writes']))
            with patch('backend.extensions.catalog.mora.metadata',return_value=(mora_data,'moraCallback('+json.dumps(mora_data)+');')):
                batch=self.svc.batch_metadata({'albumId':'album','scope':'album'},only_fields=['description'])
            self.assertEqual(batch['results']['description']['source'],'ototoy')
        self.assertEqual(json.loads(self.svc.metadata.cache.load(*cache_key('ototoy',self.pid))[0]),{'album':self.og,'track_response':self.tracks})

    def test_search_gzip_and_scope_validation(self):
        def item(pid,title,bit):
            return f'''<div class="find-candidates album detail"><figure><a href="/_/default/p/{pid}" title="{title}"><img/></a>
              <span><button trackcode="1" title="Song"></button></span></figure><div class="album-name-box">
              <div class="album-name title"><a href="/_/default/p/{pid}" title="{title}">{title}</a></div>
              <div class="album-name artist"><span><a title="Artist">Artist</a></span></div>
              <div class="album-info"><span class="date">2022/01/26</span><span class="badge">{bit}bit/44.1kHz</span></div>
              </div></div>'''
        fragment=('<a href="/_/default/p/999">unrelated</a>'+item('1266083','Album',24)+item('1266082','Album',16)).encode()
        class Response(io.BytesIO):
            def __init__(self, raw, header): super().__init__(raw); self.headers=header
        with patch.object(ototoy,'open_response',return_value=Response(gzip.compress(fragment),{'Content-Encoding':'gzip','X-OTOTOY-Search':'20 Results'})) as request:
            hits=self.svc.search_metadata(dict(self.base,keyword='Album & Artist'))
        url, headers=request.call_args.args
        self.assertIn('q=Album+%26+Artist',url); self.assertIn('limit=10',url)
        self.assertEqual(headers['Referer'],ototoy.BASE+'/find/?q=Album%20%26%20Artist')
        self.assertEqual(headers['Accept-Encoding'],'gzip')
        self.assertEqual([(x['catalog'],x['title'],x['artist'],x['bits'],x['tracks']) for x in hits], [('1266083','Album','Artist',24,1),('1266082','Album','Artist',16,1)])
        self.assertEqual(hits[0]['rate'],44100)
        with patch.object(ototoy,'read_response',return_value=(b'<div>No Results</div>',{'X-OTOTOY-Search':'No Results'})):
            self.assertEqual(self.svc.search_metadata(dict(self.base,keyword='missing')),[])
        with patch.object(ototoy,'read_response',return_value=(b'<html>error</html>',{'X-OTOTOY-Search':'20 Results'})):
            with self.assertRaises(CatalogError): self.svc.search_metadata(dict(self.base,keyword='bad'))

    def test_og_head_stream_duplicates_and_invalid_products(self):
        from html import escape
        head=('<html><head>'+''.join(f'<meta property="{k}" content="{escape(v,quote=True)}">' for k,v in self.og.items())+
              '<meta property="og:image" content="second"></head>').encode()
        class Stream(io.BytesIO):
            def __exit__(self,*args): self.read_count=self.tell(); super().__exit__(*args)
        stream=Stream(head+b'<body>'+b'x'*1000000+b'</body>')
        with patch.object(ototoy,'open_response',return_value=stream):
            og=ototoy.read_album(self.pid)
        self.assertLessEqual(stream.read_count,4096)
        self.assertEqual(og['og:image'],[self.og['og:image'],'second'])
        self.assertEqual(og['og:description'],self.og['og:description'])
        cfg=self.registry.get('ototoy')
        for value,status in ((ototoy.MARKER,'missing'),('bad marker','unavailable')):
            obj=dict(self.og,**{'og:description':value})
            self.assertEqual(extract(cfg,'album','description',obj).status,status)
        bad=copy.deepcopy(self.tracks); bad['count']=2
        for og,tracks in ((self.og,bad),(dict(self.og,**{'og:url':ototoy.BASE+'/_/default/p/999'}),self.tracks)):
            with patch.object(ototoy,'read_album',return_value=og),patch.object(ototoy,'read_response',return_value=(json.dumps(tracks).encode(),{})):
                with self.assertRaises(CatalogError): self.svc.fetch_metadata(dict(self.base,url=self.pid,refresh=True))
        with self.assertRaises(FileNotFoundError): self.svc.metadata.cache.load(*cache_key('ototoy',self.pid))

    def test_disable_and_remove_manifest_preserves_saved_data(self):
        save_meta(self.lib,'album',{'description':'Saved'},{'description':'ototoy'},identifier_changes=normalize_links({'ototoy':self.pid}, self.registry))
        path=self.registry.path/'ototoy.json'; cfg=json.loads(path.read_text()); cfg['enabled']=False
        atomic_json(path,cfg); self.registry.reload()
        self.assertNotIn('ototoy',self.svc.metadata_context(self.base)['providers'])
        with self.assertRaises(ValueError): self.svc.fetch_metadata(dict(self.base,url=self.pid))
        path.unlink(); self.registry.reload()
        self.assertEqual(self.registry.ids(),['apple','mora','qobuz'])
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'album')['meta'],{'description':'Saved'})
            self.assertEqual(get_meta(c,'album')['sources'],{'description':'ototoy'})
            self.assertEqual(identifiers_for(c,'album'),{'ototoy':{'id':self.pid}})

"""Provider configuration, real local HTTP adapter and result-state regressions."""
import copy
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from backend.library import Library, atomic_json
from backend.extensions.catalog.registry import preset_registry
from backend.extensions.catalog.mapping import album_fields, extract, path_value
from backend.extensions.catalog.metadata import HttpJsonProvider
from backend.extensions.catalog.results import CatalogError
from backend.extensions.metadata_manager.service import MetadataManager
from backend.album_meta import links_for
from backend.track_meta import saved
from test_track_meta import local


class RegistryTests(unittest.TestCase):
    def test_fixed_mapping_matrix_and_roots(self):
        r = preset_registry()
        expected = {
            'apple': (['editorialNotes.standard','releaseDate','copyright',{'path':'genreNames','resource':'album_en'},'recordLabel',{'handler':'release_type_from_title','inputs':{'title':'name','compilation':'isCompilation'}}],
                      ['composerName',None,None,None,{'path':'genreNames','resource':'tracks_en','joinBy':'track_id'},None,'isrc','releaseDate']),
            'mora': (['packageComment','dispStartDate','master',None,'labelcompanyname',None], ['composer','lyrics','arranger','producer',None,'master',None,'startDate']),
            'qobuz': (['description','release_date_original','copyright',None,'label.name',None], ['composer.name',None,None,None,None,'copyright','isrc','release_date_original'])}
        ak='description release_date copyright genre record_label release_type'.split()
        tk='composer lyricist arranger producer genre copyright isrc release_date'.split()
        for p,(a,t) in expected.items():
            self.assertEqual(r.get(p)['mapping'],{'album':dict(zip(ak,a)),'track':dict(zip(tk,t))})
        apple=r.get('apple'); mora=r.get('mora'); q=r.get('qobuz')
        self.assertEqual(apple['response']['albumRoot'],'$.data[0].attributes')
        self.assertEqual(mora['response']['tracksRoot'],'$.trackList')
        self.assertEqual(q['response']['tracksRoot'],'$.tracks.items')
        self.assertEqual(path_value({'data':[{'attributes':{'name':'Album'}}]},'$.data[0].attributes.name'),'Album')
        self.assertEqual(album_fields(mora,{'packageComment':'','metaDescription':'No','dispStartDate':'2022/01/01 00:00:00','startDate':'2026/01/01 00:00:00'})[0],{'release_date':'2022-01-01'})
        self.assertEqual(extract(apple,'album','description',{'editorialNotes':{'short':'No'}})['status'],'missing')
        self.assertEqual(extract(apple,'track','lyricist',{'lyricistName':'No'})['status'],'unsupported')
        self.assertEqual(extract(mora,'track','producer',{})['status'],'missing')
        self.assertEqual(extract(q,'track','composer',{'composer':'invalid'})['status'],'unavailable')
        self.assertEqual(extract(apple,'album','genre',{'genreNames':['Japanese']})['status'],'unavailable')
        self.assertEqual(extract(apple,'album','release_type',{'name':'Foo - EP','isCompilation':False})['value'],'EP')
        with self.assertRaises(CatalogError): album_fields(apple,{'bad':{}})

    def test_release_date_requires_complete_calendar_date_for_all_providers(self):
        registry=preset_registry()
        for provider,album_key,track_key in (('apple','releaseDate','releaseDate'),('mora','dispStartDate','startDate'),('qobuz','release_date_original','release_date_original')):
            cfg=registry.get(provider)
            for scope,key in (('album',album_key),('track',track_key)):
                for invalid in ('2024','2024-02','2023-02-29','0000-01-01'):
                    with self.subTest(provider=provider,scope=scope,value=invalid):
                        self.assertEqual(extract(cfg,scope,'release_date',{key:invalid})['reason'],'value_invalid')
                result=extract(cfg,scope,'release_date',{key:'2024-02-29'})
                self.assertEqual(result['status'],'available')
                self.assertEqual(result['value'],'2024-02-29' if scope=='album' else ['2024-02-29'])

    def test_custom_http_registry_end_to_end(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        lib=Library(Path(temp.name)/'data',Path(temp.name)/'config.json'); svc=MetadataManager(lib)
        with lib.db() as c:
            lib.index_track(c,local('a','Song',1))
            lib.index_track(c,local('b','Other',2))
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
        cfg['mapping']['album']['description']='about'; cfg['mapping']['track']['composer']='credits.composer'
        path=svc.metadata.registry.path/'fixture.json'; atomic_json(path,cfg)
        settings=svc.reload_providers({}); self.assertEqual(settings['profile']['track']['composer'],['mora'])
        self.assertIn('fixture',svc.metadata.registry.ids())
        base={'albumId':'album','provider':'fixture','field':'composer'}
        context=svc.metadata_context(base);self.assertEqual(context['preferredProvider'],'mora')
        self.assertTrue(next(x for x in context['providerDetails'] if x['id']=='fixture')['supportsField'])
        hit=svc.search_metadata(dict(base,keyword='A & B'))[0];self.assertEqual(hit['url'],'r1');self.assertIn('q=A+%26+B',calls[0])
        data=svc.fetch_metadata(dict(base,url='r1'));self.assertEqual(data['trackCredits'][0]['composer'],['Artist A']);self.assertEqual(data['trackCredits'][1]['fieldResult']['status'],'missing')
        # Policy-only preflight includes a newly configured provider in the canonical field order.
        policy=svc.policy();policy['track']['release_date']=['apple'];policy['track']['composer']=['fixture'];atomic_json(svc.policy_path,policy)
        preflight=svc.batch_metadata({'albumId':'album','scope':'track'})
        self.assertEqual(preflight['missingProviders'],['apple','mora','fixture'])
        svc.associate_metadata({'albumId':'album','links':{'fixture':'r1'}})
        with lib.db() as c: self.assertEqual(links_for(c,'album')['fixture'],'r1')
        with self.assertRaises(CatalogError) as err: svc.fetch_metadata(dict(base,url='unknown'))
        self.assertEqual(err.exception.code,'product_not_found')
        policy=svc.policy();policy['track']['composer']=['fixture'];atomic_json(svc.policy_path,policy)
        fields={'album':[],'track':['composer']}; before=len(calls)
        with patch.object(HttpJsonProvider,'request',side_effect=AssertionError('network forbidden')):
            plan=svc.fill_preview({'albumId':'album','fields':fields});self.assertEqual(plan['writes'][0]['value'],['Artist A'])
            cfg['mapping']['track']['composer']='credits.alternate';atomic_json(path,cfg);svc.reload_providers({})
            with self.assertRaisesRegex(ValueError,'重新预览'): svc.fill_apply({'albumId':'album','fields':fields,'signature':plan['signature']})
            plan=svc.fill_preview({'albumId':'album','fields':fields});self.assertEqual(plan['writes'][0]['value'],['Artist B'])
            svc.fill_apply({'albumId':'album','fields':fields,'signature':plan['signature']})
            self.assertFalse(svc.fill_preview({'albumId':'album','fields':fields})['writes'])
        self.assertEqual(len(calls),before)
        with lib.db() as c: self.assertEqual(saved(c,'a')['sources']['composer'],'fixture')
        signature=svc.metadata.registry.signature();bad=copy.deepcopy(cfg);bad['mapping']['track']['composer']={'handler':'unknown'};atomic_json(path,bad)
        with self.assertRaises(ValueError): svc.reload_providers({})
        self.assertEqual(signature,svc.metadata.registry.signature())
        atomic_json(path,cfg);svc.reload_providers({})
        self.assertEqual(svc.metadata.registry.get('fixture')['mapping']['track']['composer'],'credits.alternate')

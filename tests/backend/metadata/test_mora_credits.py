"""The mora Credits capability is local to mora and uses the existing field lifecycle."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.extensions.catalog.identifiers import cache_key
from backend.extensions.catalog.mapping import extract
from backend.extensions.catalog.registry import registry_for
from backend.extensions.catalog.track_credits import match
from backend.extensions.online_metadata_manager.service import MetadataManager
from metadata.test_support import manager_for
from backend.library.service import Library
from backend.metadata.album import save_meta
from metadata.test_track_meta import local


class MoraCreditsTests(unittest.TestCase):
    def test_native_roles_names_and_status(self):
        cfg = registry_for().get('mora')
        row = {'composer': 'MYTH & ROID / TK,Not Applicable', 'lyrics': 'Not Applicable',
               'arranger': 'A、B', 'producer': 'Giga,TeddyLoid', 'performers': 'unrelated'}
        before = copy.deepcopy(row)
        result = extract(cfg, 'track', 'credits', row, ['MYTH & ROID'])
        self.assertEqual(result.status, 'available')
        self.assertEqual(result.value, {'Composer': ['MYTH & ROID','TK'], 'Arranger': ['A','B'],
                                        'Producer': ['Giga','TeddyLoid']})
        self.assertEqual(row, before)
        self.assertEqual(extract(cfg,'track','composer',row,['MYTH & ROID']).value,
                         ['MYTH & ROID','TK','Not Applicable'])
        for row in ({}, {'lyrics': 'Not Applicable', 'producer': None}, {'composer': '  '}):
            self.assertEqual(extract(cfg,'track','credits',row).status,'missing')
        self.assertEqual(extract(cfg,'track','credits',{'composer':{'name':'invalid'}}).status,'unavailable')
        self.assertEqual(extract(cfg,'track','credits',{'lyrics':['Earth, Wind & Fire']}).value,
                         {'Lyricist':['Earth, Wind & Fire']})
        raw='moraCallback('+json.dumps({'trackList':[dict(title='A',trackNo=1,duration=100,composer='MYTH & ROID / TK') ]})+');'
        rows=match('mora',{'raw':raw,'catalogs':[]},[local('a','A',1),local('b','B',2)],['MYTH & ROID'],field='credits')
        self.assertEqual(rows[0]['credits'],{'Composer':['MYTH & ROID','TK']})
        self.assertFalse(rows[1]['matched'])
        self.assertEqual(rows[1]['credits'],{})

    def test_manual_cached_adoption_and_default_policy_are_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); lib=Library(base/'data',base/'config.json')
            with lib.database.connect() as c:
                c.execute('INSERT INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)',('root','root',str(base/'music')))
                lib.indexer.index_track(c,local('a','A',1,[('COMPOSER','Tag C')]))
            svc=manager_for(lib)
            policy_before=svc.policy_path.read_bytes()
            url='https://mora.jp/package/123/CAT/'
            raw='moraCallback('+json.dumps({'title':'Album','artistName':'Artist','trackList':[dict(title='A',trackNo=1,duration=100,composer='C',lyrics='L',arranger='A',producer='P')]})+');'
            svc.metadata.cache.save(*cache_key('mora',url),raw)
            expected={'Composer':['C'],'Lyricist':['L'],'Arranger':['A'],'Producer':['P']}
            old={'composer':['Old C'],'lyricist':['Old L'],'arranger':['Old A'],'producer':['Old P'],'credits':{'Vocals':['Old AM']}}
            sources={k:'mora' if k!='credits' else 'apple' for k in old}
            save_meta(lib,'album',{}, {},[dict(id='a',meta=old,sources=sources)])
            params={'albumId':'album','provider':'mora','url':url,'field':'credits'}
            self.assertEqual(svc.metadata_context(params)['providers'],['apple','mora','qobuz','ototoy'])
            self.assertEqual(svc.metadata_context(params)['preferredProvider'],'apple')
            self.assertEqual(svc.get_settings({})['profile'],svc.policy())
            self.assertEqual(svc.get_settings({})['fieldProviders']['track']['credits'],['apple','mora','qobuz'])
            with patch('backend.extensions.catalog.mora.metadata',side_effect=AssertionError('network forbidden')), \
                 patch.object(svc.metadata,'adapter',side_effect=AssertionError('other provider adapter forbidden')):
                result=svc.fetch_metadata(params)
                self.assertEqual(result['cacheOrigin'],'cache')
                self.assertEqual(result['trackCredits'][0]['credits'],expected)
                self.assertEqual(lib.tracks.track('a')['track_meta']['meta']['credits'],old['credits'])
                svc.save_metadata({'albumId':'album','meta':{},'sources':{},'links':{'mora':url},
                                   'track_changes':[dict(id='a',meta=dict(old,credits=expected),sources=dict(sources,credits='mora'))]})
                detail=lib.tracks.track('a',True)
                self.assertEqual(detail['track_meta']['meta'],dict(old,credits=expected))
                self.assertEqual(detail['track_meta']['sources'],dict(sources,credits='mora'))
                self.assertEqual(detail['credits']['composer'],['C'])
                self.assertEqual([x['name'] for x in lib.artist_queries.facets('composer')],['C'])
                self.assertEqual(svc.metadata.cache.load(*cache_key('mora',url))[0],raw.encode())
            with patch.object(svc.metadata,'candidate',side_effect=AssertionError('automatic mora fetch forbidden')) as fetch:
                batch=svc.batch_metadata({'albumId':'album','scope':'track'},only_fields=['credits'])
                self.assertEqual(batch['results'],{})
                self.assertEqual(batch['missingProviders'],['apple'])
                fetch.assert_not_called()
            self.assertEqual(svc.policy_path.read_bytes(),policy_before)
            self.assertEqual(svc.policy()['track']['credits'],['apple'])

    def test_mora_capability_without_other_provider_implementations(self):
        import os
        import shutil
        import subprocess
        import sys
        root=Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            shutil.copytree(root/'backend',target/'backend',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            shutil.copytree(root/'contracts',target/'contracts')
            for name in ('apple.py','apple_credits.py','qobuz.py','ototoy.py'):
                (target/'backend/extensions/catalog'/name).unlink()
            (target/'backend/extensions/apple_catalog.py').unlink()
            shutil.rmtree(target/'backend/extensions/qobuz_provider')
            code = """from backend.extensions.catalog.registry import registry_for
from backend.extensions.catalog.mapping import extract
from backend.extensions.catalog.track_credits import match
import json, sys
registry=registry_for()
assert registry.supports('mora','track','credits')
assert extract(registry.get('mora'),'track','credits',{'composer':'C','lyrics':'L'}).value=={'Composer':['C'],'Lyricist':['L']}
raw='moraCallback('+json.dumps({'trackList':[{'title':'Song','trackNo':1,'duration':100,'composer':'C'}]})+');'
row=dict(id='t',title='Song',disc=1,track=1,duration=100,tags='[]',codec='FLAC')
assert match('mora',{'raw':raw,'catalogs':[]},[row],field='credits',registry=registry)[0]['credits']=={'Composer':['C']}
assert 'backend.extensions.catalog.apple' not in sys.modules
assert 'backend.extensions.catalog.apple_credits' not in sys.modules
assert 'backend.extensions.catalog.qobuz' not in sys.modules
"""
            run=subprocess.run([sys.executable,'-c',code],cwd=target,env={**os.environ,'PYTHONPATH':str(target)},capture_output=True,text=True,timeout=15)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)

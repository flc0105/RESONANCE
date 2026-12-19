"""The standard library and generic host do not require installed extensions."""
import os
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from backend.extensions.registry import discover_extensions


class ExtensionDiscoveryTests(unittest.TestCase):
    def test_physical_removal_leaves_no_registered_extensions(self):
        root = Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            shutil.copytree(root/'backend',target/'backend',ignore=shutil.ignore_patterns('__pycache__'))
            shutil.copytree(root/'contracts',target/'contracts')
            plugins = target/'backend/extensions'
            installed = discover_extensions(plugins)
            self.assertTrue(installed)
            (plugins/'demo/service.py').unlink()
            self.assertNotIn('demo',discover_extensions(plugins))
            for path in plugins.iterdir():
                if path.name in ('registry.py','state.py','contracts.py','api.py'): continue
                if path.is_dir(): shutil.rmtree(path)
                else: path.unlink()
            self.assertEqual(discover_extensions(plugins),{})
            code = '''
import json
from pathlib import Path
from backend.extensions.registry import discover_extensions
from backend.extensions.state import ExtensionState
from backend.library.service import Library
from backend.metadata.album import save_meta
from backend.metadata.repository import get_meta
from backend.metadata.repository import saved
lib=Library(Path('data'),Path('config.json'))
with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(lib.data.parent / 'fixture-r')))
state=ExtensionState(lib.data/'extensions.json',discover_extensions(),lib)
assert state.available()==[] and state.items()==[] and not state.errors
row=dict(id='t1',library_id='r', rel='t1.flac',album_id='album',artist='Artist',albumartist='Artist',album='Album',title='Song',disc=1,track=1,duration=100,source='mora',codec='FLAC',available=1,search='Song',tags=json.dumps([('COMPOSER','Tag C'),('ISRC','JPABC2512345')]))
with lib.database.connect() as c:lib.indexer.index_track(c,row)
save_meta(lib,'album',{'record_label':'Manual label'},{'record_label':'custom'},[{'id':'t1','meta':{'isrc':['JPABC2512345']},'sources':{'isrc':'tag'}}])
with lib.database.connect() as c:
 assert saved(c,'t1')['meta']['isrc']==['JPABC2512345']
 assert 'metadata_cache' not in {r[0] for r in c.execute("select name from sqlite_master where type='table'")}
'''
            run=subprocess.run([sys.executable,'-c',code],cwd=target,env={**os.environ,'PYTHONPATH':str(target)},capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            # A new local declaration requires no change to the central registry.
            (plugins/'fresh').mkdir()
            (plugins/'fresh/service.py').write_text('def create(library): return library\n')
            (plugins/'fresh/extension.json').write_text('{"id":"fresh","name":"Fresh"}')
            self.assertEqual(list(discover_extensions(plugins)),['fresh'])

    def test_fixed_ids_and_rename_display_names_keep_real_services_and_persisted_choices(self):
        root = Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            shutil.copytree(root/'backend',target/'backend',ignore=shutil.ignore_patterns('__pycache__'))
            shutil.copytree(root/'contracts',target/'contracts')
            code = r"""
import json
from pathlib import Path
from backend.extensions.registry import discover_extensions
from backend.extensions.state import ExtensionState
from backend.library.service import Library
lib=Library(Path('data'),Path('config.json'))
with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(lib.data.parent / 'fixture-r')))
path=lib.data/'extensions.json'
plugins=Path('backend/extensions')
paths=sorted(plugins.glob('*/extension.json'))
original=ExtensionState(path,discover_extensions(),lib)
assert len(original.available())==len(paths)==12, original.errors
# Compare actual harmless actions and all action/limit contracts across renames.
probes={'demo':('library.list',{}),'online_metadata_manager':('settings.get',{}),'album_organizer':('settings.get',{}),'qobuz_downloader':('settings.get',{})}
expected={id:original.dispatch(id,*probe) for id,probe in probes.items()}
actions={id:tuple(service.actions) for id,service in original.services.items()}
limits={id:dict(getattr(service,'action_limits',{})) for id,service in original.services.items()}
# Preserve a disabled plugin and all service data files without using old ID aliases.
original.set_enabled('demo',False)
assert json.loads(path.read_text())=={'disabled':['demo']}
for service in original.services.values(): service.close()
before={p.relative_to(lib.data):p.read_bytes() for p in lib.data.rglob('*.json')}
for manifest in paths:
    spec=json.loads(manifest.read_text())
    assert spec['id']==manifest.parent.name and set(spec)=={'id','name','order'}
    spec['name']='Renamed '+spec['name']
    manifest.write_text(json.dumps(spec,ensure_ascii=False))
state=ExtensionState(path,discover_extensions(),lib)
assert not state.errors and set(state.available())==set(actions)-{'demo'},state.errors
assert next(x for x in state.items() if x['id']=='demo')['state']=='disabled'
assert before=={p.relative_to(lib.data):p.read_bytes() for p in lib.data.rglob('*.json')}
state.set_enabled('demo',True)
assert set(state.available())==set(actions)
for identifier in actions:
    assert tuple(state.services[identifier].actions)==actions[identifier]
    assert dict(getattr(state.services[identifier],'action_limits',{}))==limits[identifier]
for identifier,probe in probes.items(): assert state.dispatch(identifier,*probe)==expected[identifier], identifier
assert state.request_limit('flac_manager','preview',1)==32*1024*1024
state.set_enabled('online_metadata_manager',False)
assert json.loads(path.read_text())=={'disabled':['online_metadata_manager']}
for service in state.services.values(): service.close()
restart=ExtensionState(path,discover_extensions(),lib)
assert not restart.errors and 'online_metadata_manager' not in restart.available()
restart.set_enabled('online_metadata_manager',True)
assert restart.dispatch('online_metadata_manager','settings.get',{})==expected['online_metadata_manager']
for service in restart.services.values(): service.close()
# A changed manifest ID cannot redirect a fixed implementation or hijack another ID.
manifest=plugins/'online_metadata_manager/extension.json';spec=json.loads(manifest.read_text());spec['id']='demo';manifest.write_text(json.dumps(spec))
state=ExtensionState(path,discover_extensions(),lib)
assert 'online_metadata_manager' in state.errors and 'online_metadata_manager' not in state.available()
assert 'demo' in state.available() and 'qobuz_downloader' in state.available()
for service in state.services.values(): service.close()
"""
            run=subprocess.run([sys.executable,'-c',code],cwd=target,env={**os.environ,'PYTHONPATH':str(target)},capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)

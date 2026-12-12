"""The standard library and generic host do not require installed extensions."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from backend.extensions.registry import discover_extensions


class ExtensionDiscoveryTests(unittest.TestCase):
    def test_physical_removal_leaves_no_registered_extensions(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            shutil.copytree(root/'backend',target/'backend',ignore=shutil.ignore_patterns('__pycache__'))
            shutil.copytree(root/'contracts',target/'contracts')
            plugins = target/'backend/extensions'
            installed = discover_extensions(plugins)
            self.assertTrue(installed)
            (plugins/'demo.py').unlink()
            self.assertNotIn('demo',discover_extensions(plugins))
            for path in plugins.iterdir():
                if path.name in ('registry.py','state.py','contracts.py'): continue
                if path.is_dir(): shutil.rmtree(path)
                else: path.unlink()
            self.assertEqual(discover_extensions(plugins),{})
            code = '''
import json
from pathlib import Path
from backend.extensions.registry import discover_extensions
from backend.extensions.state import ExtensionState
from backend.library import Library
from backend.album_meta import save_meta, get_meta
from backend.track_meta import saved
lib=Library(Path('data'),Path('config.json'))
state=ExtensionState(lib.data/'extensions.json',discover_extensions(),lib)
assert state.available()==[] and state.items()==[] and not state.errors
row=dict(id='t1',root='r',rel='t1.flac',album_id='album',artist='Artist',albumartist='Artist',album='Album',title='Song',disc=1,track=1,duration=100,source='mora',codec='FLAC',available=1,search='Song',tags=json.dumps([('COMPOSER','Tag C'),('ISRC','JPABC2512345')]))
with lib.db() as c:lib.index_track(c,row)
save_meta(lib,'album',{'record_label':'Manual label'},{'record_label':'custom'},[{'id':'t1','meta':{'composer':['Tag C']},'sources':{'composer':'tag'}}])
with lib.db() as c:
 assert saved(c,'t1')['meta']['composer']==['Tag C']
 assert 'metadata_cache' not in {r[0] for r in c.execute("select name from sqlite_master where type='table'")}
'''
            run=subprocess.run([sys.executable,'-c',code],cwd=target,env={**os.environ,'PYTHONPATH':str(target)},capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            # A new local declaration requires no change to the central registry.
            (plugins/'fresh.py').write_text('def create(library): return library\n')
            (plugins/'fresh.extension.json').write_text('{"id":"fresh","module":".fresh","factory":"create"}')
            self.assertEqual(list(discover_extensions(plugins)),['fresh'])

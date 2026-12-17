import hashlib
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from mutagen.flac import FLAC
from backend.extensions.duplicate_audio_finder import evidence as ev
from backend.extensions.duplicate_audio_finder.service import DuplicateFinder
from backend.extensions.state import ExtensionState
from backend.library.service import Library
from backend.library.sources import MORA_ISRC
from backend.metadata.repository import upsert_track


@unittest.skipUnless(shutil.which('flac'), 'FLAC CLI required for audio fixtures')
class DuplicateTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name); self.music=self.root/'music'; self.music.mkdir()
        self.lib=Library(self.root/'data',self.root/'config.json')
        self.lib.settings.set_config({'libraries':[{'name':'Music','path':str(self.music)}],'lyrics':{}})
        self.scanner=DuplicateFinder(self.lib); self.addCleanup(self.scanner.close)
        self.raw=b''.join(struct.pack('<h',v%2000-1000) for v in range(4000))

    def make(self,name,artist,title,isrc=None,rate=44100,raw=None,bits=16,zero=False,level=5):
        path=self.music/name; path.parent.mkdir(exist_ok=True,parents=True)
        raw=self.raw if raw is None else raw
        subprocess.run(['flac','-s',f'-{level}','--force-raw-format','--endian=little','--sign=signed','--channels=1',f'--bps={bits}',f'--sample-rate={rate}','-o',str(path),'-'],input=raw,check=True)
        a=FLAC(path); a['artist']=artist; a['title']=title; a['album']='Fixture';
        if isrc:a['isrc']=isrc
        a.save()
        if zero:
            with path.open('r+b') as f:f.seek(26);f.write(bytes(16))
        return path

    def index(self):
        self.lib.scanner.scan()
        with self.lib.database.connect() as c:
            return {r['rel']:r['id'] for r in c.execute('SELECT id,rel FROM tracks')}

    def snapshot(self):
        with self.lib.database.connect() as c:return list(c.iterdump())

    def wait(self, scan, kind='identity', q='', offset=0):
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            result=self.scanner.report(dict(scanId=scan['id'],kind=kind,q=q,offset=offset))
            if result['state']!='running':
                self.assertNotEqual(result['state'],'failed',result['error'])
                return result
            time.sleep(.01)
        self.fail('scan not finished')

    def test_independent_groups_actual_audio_and_no_writes(self):
        a=self.make('a.flac','A','Song','JPABC2512345',level=0)
        b=self.make('sub/b.flac','A','Song','JPABC2512346',level=8)
        c=self.make('c.flac','C','Different','JPABC2512346',rate=48000)
        d=self.make('d.flac','D','Unrelated',zero=True)
        e=self.make('e.flac','E','Else',raw=b'\x01\x00'*4000)
        f=self.make('f.flac','F','24 bit',raw=b'\x02\x00\x00'*4000,bits=24)
        g=self.make('g.flac','G','24 bit other',raw=b'\x02\x00\x00'*4000,bits=24,level=0)
        ids=self.index()
        with self.lib.database.connect() as conn:
            upsert_track(conn,ids['c.flac'],{'meta':{'isrc':['JPABC2512345']},'sources':{'isrc':'custom'}})
        before=self.snapshot(); files={p:p.read_bytes() for p in (a,b,c,d,e,f,g)}
        s=self.scanner.start({'checks':list(ev.KINDS)})
        r=self.wait(s)
        self.assertEqual(r['track_total'],7)
        self.assertEqual(r['counts'],{'identity':{'groups':1,'tracks':2},'isrc':{'groups':2,'tracks':3},'streaminfo':{'groups':2,'tracks':4},'pcm':{'groups':2,'tracks':5}})
        self.assertEqual({m['track']['id'] for m in r['items'][0]['members']},{ids['a.flac'],ids['sub/b.flac']})
        self.assertEqual(r['items'][0]['summary']['isrc'],'different')
        isrc=self.wait(s,'isrc'); self.assertEqual(len(isrc['items']),2)
        self.assertTrue(all(len(x['members'])==2 for x in isrc['items']))
        pcm=self.wait(s,'pcm'); self.assertEqual(pcm['pcm_coverage'],'full')
        same=next(g for g in pcm['items'] if g['key'][0]==hashlib.md5(self.raw).hexdigest())
        self.assertEqual({m['track']['id'] for m in same['members']},{ids['a.flac'],ids['sub/b.flac'],ids['d.flac']})
        self.assertEqual(same['summary']['streaminfo'],'partial')
        self.assertEqual(pcm['checked']['pcm'],7)
        self.assertEqual(self.snapshot(),before);self.assertEqual({p:p.read_bytes() for p in files},files)
        self.assertNotEqual(hashlib.sha256(files[a]).hexdigest(),hashlib.sha256(files[b]).hexdigest())
        self.assertEqual(self.wait(s,'pcm','Unrelated')['result_total'],1)
        self.assertEqual(self.wait(s,'pcm','no matches')['result_total'],0)
        self.scanner.clear({'scanId':s['id']}); self.assertIsNone(self.scanner.current_report({}))

    def test_group_verify_reuses_results_and_rejects_deleted_track(self):
        a=self.make('a.flac','A','Song'); b=self.make('b.flac','A','Song');ids=self.index()
        s=self.scanner.start({}); r=self.wait(s); group=r['items'][0]['id']
        with patch('backend.extensions.duplicate_audio_finder.service.decode_pcm',wraps=ev.decode_pcm) as decode:
            self.scanner.verify({'scanId':s['id'],'groupId':group});r=self.wait(s,'pcm')
            self.assertEqual((r['pcm_coverage'],r['counts']['pcm']['groups'],decode.call_count),('partial',1,2))
            self.scanner.verify({'scanId':s['id'],'groupId':group});self.wait(s);self.assertEqual(decode.call_count,2)
            with self.lib.database.connect() as c:c.execute('DELETE FROM tracks WHERE id=?',(ids['b.flac'],))
            self.scanner.verify({'scanId':s['id'],'groupId':group});r=self.wait(s,'pcm')
            self.assertEqual(r['counts']['pcm']['groups'],0)
            self.assertTrue(any(m['stale'] for m in self.wait(s,'problems')['items']))
            self.assertEqual(decode.call_count,2)

    def test_scope_disabled_library_and_missing_file(self):
        a=self.make('a.flac','A','Song');b=self.make('sub/b.flac','A','Song'); ids=self.index()
        libid=self.scanner.scopes({})['libraries'][0]['id']
        s=self.scanner.start({'selection':{'library_id':libid,'path':'sub'}});self.assertEqual(self.wait(s)['track_total'],1)
        a.unlink();s=self.scanner.start({});r=self.wait(s,'problems')
        self.assertEqual(r['counts']['identity']['groups'],1)
        bad=next(x for x in r['items'] if x['track']['id']==ids['a.flac'])
        self.assertEqual(bad['checks']['streaminfo']['state'],'failed')
        with self.lib.database.connect() as c:c.execute('UPDATE library SET enabled=0 WHERE id=?',(libid,))
        s=self.scanner.start({}); self.assertEqual(self.wait(s)['track_total'],0)
        with self.assertRaises(KeyError):self.scanner.start({'selection':{'library_id':libid}})

    def test_decode_failed_and_file_change_do_not_publish_digest(self):
        a=self.make('a.flac','A','Song'); b=self.make('b.flac','A','Song')
        with b.open('r+b') as f:f.seek(26);f.write(b'\xff'*16)
        ids=self.index(); s=self.scanner.start({'checks':['pcm','streaminfo']});r=self.wait(s,'problems')
        bad=next(x for x in r['items'] if x['track']['id']==ids['b.flac'])
        self.assertEqual(bad['checks']['streaminfo']['state'],'valid');self.assertEqual(bad['checks']['pcm']['state'],'failed');self.assertIsNone(bad['pcm_md5'])
        self.assertEqual(r['counts']['pcm']['groups'],0)
        a.write_bytes(a.read_bytes()+b'x');s=self.scanner.start({'checks':['streaminfo']});r=self.wait(s,'problems')
        self.assertEqual(next(x for x in r['items'] if x['track']['id']==ids['a.flac'])['checks']['streaminfo']['state'],'stale')

    def test_cli_unavailable_keeps_header_and_disable_cancels_child(self):
        self.make('a.flac','A','Song');self.make('b.flac','A','Song');self.index()
        with patch('backend.extensions.duplicate_audio_finder.service.shutil.which',return_value=None):
            s=self.scanner.start({'checks':list(ev.KINDS)});r=self.wait(s,'problems')
            self.assertEqual(r['counts']['streaminfo']['groups'],1);self.assertEqual(r['counts']['pcm']['groups'],0)
            self.assertTrue(all(x['checks']['pcm']['state']=='unsupported' for x in r['items']))
        launched=threading.Event();children=[];popen=subprocess.Popen
        def launch(*args,**kwargs):
            p=popen([sys.executable,'-c','import time;time.sleep(60)'],**kwargs);children.append(p);launched.set();return p
        state=ExtensionState(self.root/'ext.json',{'duplicate_audio_finder':DuplicateFinder},self.lib)
        with patch.object(ev.subprocess,'Popen',side_effect=launch):
            state.dispatch('duplicate_audio_finder','scan.start',{'checks':['pcm']})
            self.assertTrue(launched.wait(3));worker=state.services['duplicate_audio_finder'].worker
            begin=time.monotonic();state.set_enabled('duplicate_audio_finder',False)
            self.assertLess(time.monotonic()-begin,3);self.assertFalse(worker.is_alive());self.assertIsNotNone(children[0].poll())
        state.set_enabled('duplicate_audio_finder',True)
        self.assertIsNone(state.dispatch('duplicate_audio_finder','scan.current',{}));state.set_enabled('duplicate_audio_finder',False)

    def test_mora_and_external_isrc_source_conflicts(self):
        a=self.make('a.flac','A','Song','JPABC2512345');b=self.make('b.flac','B','Other')
        f=FLAC(b);f[MORA_ISRC]='JP-ABC-25-12345';f.save();ids=self.index()
        with self.lib.database.connect() as c:upsert_track(c,ids['b.flac'],{'meta':{'isrc':['JPABC2512346']},'sources':{'isrc':'custom'}})
        s=self.scanner.start({'checks':['isrc']});r=self.wait(s,'isrc');self.assertEqual(r['counts']['isrc']['groups'],1)
        e=next(x for x in r['items'][0]['members'] if x['track']['id']==ids['b.flac'])
        self.assertEqual(e['checks']['isrc']['state'],'conflict');self.assertEqual(e['isrc'],[{'source':'mora','value':'JPABC2512345'},{'source':'external','value':'JPABC2512346'}])

    def test_invalid_requests_do_not_start_and_pcm_only_is_independent(self):
        self.make('a.flac','A','Song');self.make('b.flac','B','Different');self.index()
        for params in ({'kind':'bad'},{'offset':-1},{'checks':[]},{'checks':['unknown']},{'checks':['identity','identity']},{'selection':{'path':'../'}}):
            with self.assertRaises(ValueError):self.scanner.start(params)
        self.assertIsNone(self.scanner.current_report({}))
        s=self.scanner.start({'checks':['pcm'],'kind':'pcm'});r=self.wait(s,'pcm')
        self.assertEqual(r['counts']['pcm']['groups'],1);self.assertEqual(r['counts']['streaminfo']['groups'],0)
        self.assertEqual(r['checked']['identity'],0);self.assertEqual(r['checked']['isrc'],0)
        self.assertTrue(all(x['streaminfo_md5'] for x in r['items'][0]['members']))
        with self.assertRaises(ValueError):self.scanner.verify({'scanId':s['id'],'groupId':r['items'][0]['id'],'offset':-1})
        self.assertEqual(self.scanner.current_report({})['state'],'complete')

    def test_non_flac_and_zero_total_samples(self):
        a=self.make('a.flac','A','Song'); b=self.make('b.flac','A','Song')
        with b.open('r+b') as f:
            f.seek(18);packed=int.from_bytes(f.read(8),'big');f.seek(18);f.write((packed & ~((1<<36)-1)).to_bytes(8,'big'))
        ids=self.index()
        s=self.scanner.start({'checks':['streaminfo','pcm']});r=self.wait(s,'pcm')
        self.assertEqual(r['counts']['streaminfo']['groups'],0);self.assertEqual(r['counts']['pcm']['groups'],1)
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET codec='AAC' WHERE id=?",(ids['a.flac'],))
        s=self.scanner.start({});r=self.wait(s,'problems');self.assertEqual(r['counts']['identity']['groups'],1)
        self.assertEqual(next(x for x in r['items'] if x['track']['id']==ids['a.flac'])['checks']['streaminfo']['state'],'unsupported')

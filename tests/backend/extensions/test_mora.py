from types import SimpleNamespace
import hashlib
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.extensions.mora_tag_validator.service import MoraScanner, scan_track
from backend.extensions.scan import Scan
from backend.extensions.state import ExtensionState
from backend.media.flac.reader import track_snapshot
from backend.media.flac.reader import Block, read, read_metadata
from backend.extensions.mora_tag_validator.validators import MARKER, ORDER_A, ORDER_B, BASES, validate_mora, padding_lengths
from mutagen.flac import VCFLACDict


def fixture(keys=ORDER_A, padding=8294, layout=(0,4,6,1), marker=True, samples=30*48000):
    packed=(48000<<44)|(1<<41)|(15<<36)|samples
    stream=b'\0'*10+packed.to_bytes(8,'big')+b'\0'*16
    tags=VCFLACDict(); tags.vendor='Original vendor'; tags.extend((k,'10006001' if k.lower()==MARKER and marker else '') for k in keys)
    data={0:stream,4:tags.write(),6:b'x'*1024,1:b'\0'*padding,3:b'\0'*18}
    return [Block(c,data.get(c,b'')) for c in layout]


def serialize(blocks):
    return b'fLaC'+b''.join(bytes([b.code|(128 if i==len(blocks)-1 else 0)])+len(b.data).to_bytes(3,'big')+b.data for i,b in enumerate(blocks))


class MoraTests(unittest.TestCase):
    def test_two_exact_templates_and_independent_padding_bases(self):
        for keys in (ORDER_A,ORDER_B):
            for length in padding_lengths(30*48000,48000):
                result=validate_mora(fixture(keys,padding=length))
                self.assertTrue(result['passed']); self.assertEqual(len(result['checks']),3)
        self.assertEqual(padding_lengths(30*48000-1,48000),padding_lengths(30*48000,48000))
        self.assertEqual(padding_lengths(30*48000,48000)[1:], [b+36 for b in BASES])
        self.assertEqual(padding_lengths(30*48000+1,48000)[1:], [b+54 for b in BASES])

    def test_arbitrary_extra_missing_case_order_and_duplicates(self):
        variants=(ORDER_A+('arbitrary user field',),ORDER_A[1:],ORDER_A[:1]+ORDER_A[:1]+ORDER_A[2:],('artist',)+ORDER_A[1:],ORDER_A[1:2]+ORDER_A[:1]+ORDER_A[2:])
        for keys in variants:
            result=validate_mora(fixture(keys))
            self.assertFalse(result['passed']); self.assertFalse(result['checks'][0]['passed'])
        self.assertEqual(validate_mora(fixture(variants[0]))['checks'][0]['extra'],['arbitrary user field'])
        self.assertEqual(validate_mora(fixture(variants[1]))['checks'][0]['missing'],['ARTIST'])
        self.assertEqual(validate_mora(fixture(ORDER_A,marker=False)),{'applicable':False})
        self.assertEqual(validate_mora(fixture(('ARTIST','TITLE'))),{'applicable':False})

    def test_exact_layout_and_real_padding_length(self):
        for layout in ((0,4,6,1,3),(0,4,6,1,1),(0,4,1),(0,6,4,1),(0,4,6),(0,4,4,6,1)):
            result=validate_mora(fixture(layout=layout));self.assertFalse(result['passed']);self.assertFalse(result['checks'][2]['passed'])
        self.assertIsNone(validate_mora(fixture(layout=(0,4,6,1,1)))['checks'][1]['passed'])
        self.assertIsNone(validate_mora(fixture(layout=(0,4,4,6,1)))['checks'][0]['passed'])
        self.assertIsNone(validate_mora(fixture(samples=0))['passed'])
        self.assertTrue(validate_mora(fixture(samples=0,padding=40))['passed'])
        self.assertTrue(validate_mora(fixture(layout=(0,4,6,1,3)))['checks'][1]['passed'])
        self.assertFalse(validate_mora(fixture(padding=8192))['passed'])

    def test_reader_skips_payloads_preserves_editing_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'sample.flac'; payload=serialize(fixture()); path.write_bytes(payload+b'audio')
            selected=read_metadata(path,{0,4}); self.assertEqual([b.code for b in selected],[0,4,6,1]); self.assertEqual(selected[2].data,b''); self.assertEqual(selected[2].length,1024)
            self.assertEqual(selected[3].length,8294); self.assertEqual(selected[3].data,b'')
            s=read(path);self.assertEqual(s.metadata_hash,hashlib.sha256(payload).hexdigest());self.assertEqual(validate_mora(selected),validate_mora(s.blocks));self.assertEqual(path.read_bytes(),payload+b'audio')
            path.write_bytes(payload[:-1]);self.assertRaises(ValueError,read_metadata,path,{0,4})

    def test_registered_structure_validation_and_disable(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);path=base/'sample.flac'
            track=dict(id='T',rel=path.name,available=True,codec='FLAC')
            class Library:
                def __init__(self): self.tracks = self.settings = self
                def track(self,id):
                    if id!='T': raise KeyError(id)
                    return track
                def path(self,t):return path
            lib=Library();state=ExtensionState(base/'extensions.json',{'mora':MoraScanner},lib)
            for blocks,applicable,passed in ((fixture(),True,True),(fixture(padding=8192),True,False),(fixture(marker=False),False,None)):
                original=serialize(blocks)+b'audio';path.write_bytes(original)
                _,snapshot=track_snapshot(lib,'T')
                params={'trackId':'T','token':snapshot.token}
                result=state.dispatch('mora','structure.validate',params)
                self.assertEqual(result,validate_mora(snapshot.blocks));self.assertEqual(result['applicable'],applicable)
                self.assertEqual(result.get('passed'),passed);self.assertEqual(path.read_bytes(),original)
            with self.assertRaises(ValueError):state.dispatch('mora','structure.validate',{'trackId':'T'})
            with self.assertRaises(ValueError):state.dispatch('mora','structure.validate',{**params,'token':'stale'})
            with self.assertRaises(KeyError):state.dispatch('mora','structure.validate',{**params,'trackId':'missing'})
            track['available']=False
            with self.assertRaises(ValueError):state.dispatch('mora','structure.validate',params)
            track['available']=True;track['codec']='MP3'
            with self.assertRaises(ValueError):state.dispatch('mora','structure.validate',params)
            track['codec']='FLAC';state.set_enabled('mora',False)
            self.assertEqual(state.available(),[])
            with self.assertRaises(KeyError):state.dispatch('mora','structure.validate',params)
            # Core file reading is independent of whether the extension is enabled.
            self.assertEqual(track_snapshot(lib,'T')[1].token,params['token'])
            state.set_enabled('mora',True);self.assertEqual(state.dispatch('mora','structure.validate',params),{'applicable':False})

    def test_scan_mixed_scope_pagination_cancel_and_no_subprocess(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);paths=[]
            for i in range(55):
                p=base/f'{i}.flac';p.write_bytes(serialize(fixture()));paths.append(p)
            p=base/'bad.flac';p.write_bytes(serialize(fixture(layout=(0,4,6,1,3))));paths.append(p)
            p=base/'other.flac';p.write_bytes(serialize(fixture(marker=False)));paths.append(p)
            paths.extend((base/'missing.flac',base/'other.mp3'))
            rows=[dict(id=str(i),library_id='R', title=p.name,rel=p.name,source='fixture',codec='FLAC' if p.suffix=='.flac' else 'MP3') for i,p in enumerate(paths)]
            class Library:
                def __init__(self): self.settings = self; self.tracks = SimpleNamespace(tracks=self.tracks)
                def path(self,t):return base/t['rel']
                def get_library(self,id):return {'path':str(base)}
                def tracks(self,offset,limit,**scope):return {'items':rows[offset:offset+limit],'total':len(rows)}
            lib=Library();scanner=MoraScanner(lib); before={p:p.read_bytes() for p in paths if p.exists()}
            with patch('subprocess.Popen',side_effect=AssertionError('no subprocess allowed')):
                for scope in ({'albumId':'A'},{'library_id':'R','path':''}):
                    scan=scanner.start(scope);deadline=time.monotonic()+5
                    while scan.report()['state']=='running' and time.monotonic()<deadline:time.sleep(.01)
                    report=scan.report(); self.assertEqual(report['state'],'complete');self.assertEqual(report['counts'],dict(passed=55,failed=1,warning=1,skipped=2))
                    self.assertEqual(len(scan.report(problems=False)['items']),50);self.assertEqual(len(scan.report(50,False)['items']),9);self.assertEqual(report['result_total'],2)
            self.assertEqual({p:p.read_bytes() for p in before},before)
            scan=Scan({});scan.stop.set();scanner.scan_tracks(scan,rows);self.assertEqual(scan.report()['processed'],0)
            self.assertEqual(scan_track(lib,rows[-2])['status'],'warning')

    def test_structural_failure_not_reported_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'test.flac'
            class Library:
                def __init__(self): self.tracks = self.settings = self
                def path(self,track):return p
            track=dict(id='T',title='Title',rel='test.flac',source='mora',codec='FLAC')
            for layout,key in (((0,4,4,6,1),'tags'),((0,4,6,1,1),'padding'),((0,4,6),'padding')):
                p.write_bytes(serialize(fixture(layout=layout)))
                row=scan_track(Library(),track)
                self.assertEqual(row['status'],'failed');self.assertEqual(row['layout'],'failed')
                self.assertEqual(row[key],'not_applicable')

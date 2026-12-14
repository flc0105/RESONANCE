import tempfile
import sys
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.playback.service import NativePlayback, bit_perfect
from backend.playback.devices import fourcc, executable, Devices as CoreAudioDevices
from backend.playback.mpv import Mpv, MpvError

DAC='coreaudio/DAC'
OTHER='coreaudio/other'
class Tracks:
    def track(self,tid):
        return dict(id=tid,available=1,duration=60,rate=96000,bits=24,channels=2,codec='FLAC')
class Library:
    def __init__(self,path):self.file=path
    def path(self,t):return self.file
class Events:
    def __init__(self):self.items=[]
    def publish(self,**kw):self.items.append(kw)
class Listening:
    def record(self,*args):return {'id':args[0],'count':1}
class Engine:
    pid=None
    def __init__(self):self.calls=[];self.props={}
    def start(self,path,device,exclusive,volume,position,mpv_path):
        self.calls.append((device,exclusive,volume,position));self.mpv_path=mpv_path;self.pid=123
        self.props={'time-pos':position,'pause':True,'mute':True,'volume':volume}
    def close(self):self.pid=None
    def set(self,k,v):self.props[k]=v
    def read(self,*keys):return {k:self.props.get(k) for k in keys}
class Devices:
    def __init__(self,engine):self.engine=engine;self.alive=True;self.lock=True
    def capabilities(self,mpv_path=''):
        path=mpv_path or '/default/bin/mpv'
        if path=='/missing/mpv':return {'available':False,'error':'missing','devices':[],'exclusive':False,'mpvPath':''}
        return {'available':True,'exclusive':True,'devices':[{'id':DAC},{'id':OTHER}],'mpvPath':path,'error':''}
    def state(self,device):return {'alive':self.alive,'hog_pid':self.engine.pid if self.lock else -1} if device in (DAC,OTHER) else None
class NativeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.file=self.root/'song';self.file.touch();self.engine=Engine();self.devices=Devices(self.engine);self.events=Events();self.s=self.make();self.addCleanup(self.s.close)
    def make(self):
        s=NativePlayback(self.root,Tracks(),Library(self.file),self.events,Listening(),self.engine,self.devices);s.ensure_worker=lambda:None;return s
    def cmd(self,action,**kwargs):return self.s.command(dict(action=action,epoch=self.s.epoch,**kwargs))
    def config(self,device=DAC,exclusive=True,mpv_path='/default/bin/mpv'):return self.s.configure(dict(device=device,exclusive=exclusive,mpvPath=mpv_path))
    def play(self):return self.cmd('play_list',ids=['a','b','a'],index=0,shuffle=False)
    def test_no_auto_or_arbitrary_commands(self):
        with self.assertRaises(ValueError):self.config('auto')
        with self.assertRaises(ValueError):self.cmd('loadfile',path='/tmp/music')
        self.play();self.assertFalse(self.s.playing);self.assertFalse(self.engine.calls)
        with self.assertRaises(MpvError):Mpv().start(self.file,'auto',False,20,0,'/default/bin/mpv')
    def test_play_pause_resume_seek_restore(self):
        self.config();self.play();self.assertTrue(self.s.playing);self.assertFalse(self.engine.props['mute']);self.assertEqual(self.engine.calls[-1],(DAC,True,20,0));self.engine.props['time-pos']=12
        self.cmd('pause');self.assertIsNone(self.engine.pid);self.assertEqual(self.s.position,12)
        self.cmd('seek',position=30);self.cmd('resume');self.assertEqual(self.engine.calls[-1][-1],30)
        self.cmd('pause');restored=self.make();self.assertFalse(restored.playing);self.assertEqual(restored.position,30);self.assertEqual([x['id'] for x in restored.snapshot()['queue']],['a','b','a']);restored.close()
    def test_per_device_volume_and_configuration_pause(self):
        self.config();self.play();self.cmd('volume',volume=.7);self.assertEqual(self.engine.props['volume'],70);self.config(OTHER);self.assertFalse(self.s.playing);self.assertEqual(self.s.volume,20);self.config();self.assertEqual(self.s.volume,70)
    def test_lock_required_before_unmute(self):
        self.config();self.devices.lock=False;self.play();self.assertFalse(self.s.playing);self.assertIsNone(self.engine.pid);self.assertTrue(self.engine.props['mute']);self.assertTrue(self.s.error)
    def test_unavailable_device(self):
        self.config();self.devices.alive=False;self.play();self.assertFalse(self.s.playing);self.assertFalse(self.engine.calls)
    def test_queue_revision(self):
        self.config();self.play();rev=self.s.queue_revision;self.cmd('move',index=2,delta=-1,queueRevision=rev)
        self.assertEqual([x['id'] for x in self.s.snapshot()['queue']],['a','a','b'])
        with self.assertRaises(ValueError):self.cmd('remove',index=1,queueRevision=rev)
        self.cmd('next');self.assertEqual(self.s.snapshot()['index'],1);self.cmd('reset');self.assertEqual(self.s.snapshot()['queue'],[])
    def test_stale_epoch_rejected_before_any_mutation(self):
        self.config();self.play();before=self.s.snapshot()
        for data in ({'action':'next','epoch':'old'},{'action':'reset'}):
            with self.assertRaisesRegex(ValueError,'会话已变化'):self.s.command(data)
            self.assertEqual(self.s.snapshot(),before)
    def test_deleted_shuffle_current_survives_restore(self):
        self.config();self.cmd('play_list',ids=['a','b','c','d'],index=0,shuffle=True)
        self.cmd('next');before=self.s.snapshot();expected=before['queue'][before['shuffleOrder'][2]]['id']
        removed=self.cmd('remove',index=before['index'],queueRevision=before['queueRevision'])
        self.assertEqual(removed['index'],-1);self.assertEqual(removed['shuffleCursor'],0)
        restored=self.make();self.addCleanup(restored.close);state=restored.command({'action':'next','epoch':restored.epoch})
        self.assertEqual(state['queue'][state['index']]['id'],expected)
    def test_poll_device_loss_stops_without_reselect(self):
        self.config();self.play();self.devices.alive=False
        with self.assertLogs('backend.playback.service',level='ERROR'):self.s.poll()
        self.assertFalse(self.s.playing);self.assertIsNone(self.engine.pid);self.assertEqual(len(self.engine.calls),1)
    def test_runtime_observes_gain_and_mute(self):
        self.config();self.play()
        self.engine.props.update({'current-ao':'coreaudio_exclusive','audio-device':DAC,'volume':70,'mute':False})
        self.s.poll();self.assertEqual(self.s.runtime['volume'],70);self.assertIs(self.s.runtime['mute'],False)
        self.cmd('volume',volume=1);self.assertIsNone(self.s.runtime['volume'])
        self.engine.props.update({'volume':100,'mute':True});self.s.poll()
        self.assertEqual(self.s.snapshot()['native']['runtime']['volume'],100);self.assertIs(self.s.runtime['mute'],True)

    def test_eof_advances_server_queue(self):
        self.config();self.play();self.engine.props.update({'eof-reached':True,'time-pos':60});self.s.poll();self.assertEqual(self.s.snapshot()['index'],1);self.assertTrue(self.s.playing)
    def test_private_ipc_real_child_process(self):
        fake=self.root/'mpv';fake.write_text('#!'+sys.executable+'\n'+textwrap.dedent("""
            import sys,json,socket
            options=dict(a[2:].split('=',1) for a in sys.argv[1:] if a.startswith('--') and '=' in a)
            assert options['audio-device']=='coreaudio/DAC' and options['mute']=='yes' and options['pause']=='yes'
            assert options['audio-fallback-to-null']=='no'
            sock=socket.socket(fileno=int(options['input-ipc-client'].split('://')[1]))
            props={'current-ao':'coreaudio_exclusive','audio-out-params':{'samplerate':96000},'audio-device':options['audio-device']}
            for line in sock.makefile('rb'):
                msg=json.loads(line);cmd=msg['command']
                if cmd[0]=='quit':break
                if cmd[0]=='set_property':props[cmd[1]]=cmd[2]
                sock.sendall(b'{"event":"audio-reconfig"}\\n')
                sock.sendall((json.dumps({'request_id':msg['request_id'],'error':'success','data':props.get(cmd[1])})+'\\n').encode())
        """));fake.chmod(0o700)
        mpv=Mpv();self.addCleanup(mpv.close)
        with patch('backend.playback.mpv.executable',return_value=str(fake)) as resolve:mpv.start(self.file,DAC,True,20,0,str(fake))
        resolve.assert_called_once_with(str(fake))
        mpv.set('volume',70);self.assertEqual(mpv.read('volume')['volume'],70)
        proc=mpv.process;mpv.close();self.assertIsNotNone(proc.poll())
    def test_mpv_path_default_explicit_and_validation(self):
        default=self.root/'bin'/'mpv';default.parent.mkdir();default.touch();default.chmod(0o700)
        manual=self.root/'custom mpv'/'mpv';manual.parent.mkdir();manual.touch();manual.chmod(0o700)
        alias=self.root/'mpv';alias.symlink_to(default)
        bad=self.root/'not-mpv';bad.touch();bad.chmod(0o700)
        with patch('backend.playback.devices.platform.system',return_value='Darwin'), patch('backend.playback.devices.shutil.which',return_value=str(alias)):
            self.assertEqual(executable(),str(alias));self.assertEqual(executable(''),str(alias))
            self.assertEqual(executable(str(manual)),str(manual))
            self.assertIsNone(executable(str(bad)));self.assertIsNone(executable('/missing/mpv'))
            self.assertIsNone(executable('mpv'));self.assertIsNone(executable(str(manual)+'\x00'))
            manual.chmod(0o600);self.assertIsNone(executable(str(manual)))
            with patch('backend.playback.devices.shutil.which',return_value=None):self.assertIsNone(executable())
        with patch('backend.playback.devices.platform.system',return_value='Linux'):self.assertIsNone(executable(str(alias)))
    def test_path_only_save_probe_and_restore(self):
        with patch('backend.playback.service.executable',return_value='/default/bin/mpv'):
            self.assertEqual(self.s.get_settings()['mpvPath'],'/default/bin/mpv')
        path='/custom path/mpv';caps=self.s.probe({'mpvPath':path})
        self.assertEqual(caps['mpvPath'],path);self.assertFalse(self.s.settings_file.exists())
        self.config(None,False,path);self.assertEqual(self.s.get_settings()['mpvPath'],path)
        self.assertIsNone(self.s.get_settings()['device']);self.play();self.assertFalse(self.s.playing)
        self.config(DAC,True,path);self.play();self.assertTrue(self.s.playing);self.assertEqual(self.engine.mpv_path,path)
        restored=self.make();self.assertEqual(restored.get_settings()['mpvPath'],path);self.assertFalse(restored.playing);restored.close()
    def test_invalid_path_does_not_interrupt_and_changed_path_pauses(self):
        self.config();self.play();self.engine.props['time-pos']=17
        with self.assertRaises(ValueError):self.config(DAC,True,'/missing/mpv')
        self.assertTrue(self.s.playing);self.assertEqual(self.s.get_settings()['mpvPath'],'/default/bin/mpv')
        with self.assertRaises(ValueError):self.s.probe({'mpvPath':None})
        with self.assertRaises(ValueError):self.s.probe({'mpvPath':'x','command':'other'})
        self.config(DAC,True,'/new/mpv');self.assertFalse(self.s.playing);self.assertEqual(self.s.position,17)
        self.cmd('resume');self.assertEqual(self.engine.mpv_path,'/new/mpv')
    def test_capabilities_use_explicit_binary(self):
        from types import SimpleNamespace
        path='/selected/mpv';calls=[]
        def run(args,**kwargs):
            calls.append(args);outputs={'--version':'mpv v0.42.0','--ao=help':'  coreaudio CoreAudio AudioUnit\n  coreaudio_exclusive CoreAudio Exclusive','--audio-device=help':"  'coreaudio/DAC' (DAC)"}
            return SimpleNamespace(stdout=outputs[args[-1]],stderr='')
        d=CoreAudioDevices()
        with patch('backend.playback.devices.executable',return_value=path) as resolve, patch('backend.playback.devices.subprocess.run',side_effect=run), patch.object(d,'state',return_value={'alive':True,'rates':[],'rate':96000}):
            caps=d.capabilities(path)
        resolve.assert_called_once_with(path);self.assertTrue(caps['available']);self.assertTrue(caps['exclusive']);self.assertEqual(caps['mpvPath'],path);self.assertEqual(caps['devices'][0]['id'],DAC)
        self.assertEqual([c[-1] for c in calls],['--version','--ao=help','--audio-device=help']);self.assertTrue(all(c[0]==path for c in calls))
    def test_bit_perfect(self):
        t=Tracks().track('a');fmt={'samplerate':96000,'channels':'stereo','channel-count':2,'format':'s32'};facts={'volume':100,'mute':False,'speed':1,'audio-speed-correction':1,'audio-params':fmt,'audio-out-params':fmt};hw={'rate':96000,'hog_pid':123,'transport':fourcc('usb '),'physical':{'rate':96000,'bits':32,'channels':2,'pcm':True,'float':False}}
        self.assertIs(bit_perfect(t,facts,hw,True,123),True);self.assertIs(bit_perfect(t,dict(facts,volume=70),hw,True,123),False);self.assertIs(bit_perfect(t,facts,dict(hw,transport=fourcc('blue')),True,123),False);self.assertIsNone(bit_perfect(t,facts,hw,False,123));self.assertIsNone(bit_perfect(t,dict(facts,volume=None),hw,True,123))
    def test_known_loss_precedes_exclusive_and_missing_evidence(self):
        t=Tracks().track('a');fmt={'samplerate':96000,'channels':'stereo','channel-count':2,'format':'s32'}
        facts={'volume':100,'mute':False,'speed':1,'audio-speed-correction':1,'audio-params':fmt,'audio-out-params':fmt}
        phys={'rate':96000,'bits':32,'channels':2,'pcm':True,'float':False}
        hw={'rate':96000,'hog_pid':123,'transport':fourcc('usb '),'physical':phys}
        self.assertIsNone(bit_perfect(t,facts,hw,False,123))
        for exclusive in (False,True):
            self.assertIs(bit_perfect(t,facts,dict(hw,physical=dict(phys,bits=16)),exclusive,123),False)
            self.assertIs(bit_perfect(t,dict(facts,**{'audio-out-params':dict(fmt,format='s16')}),None,exclusive,123),False)
            self.assertIs(bit_perfect(t,dict(facts,**{'audio-params':dict(fmt,format='s16')}),hw,exclusive,123),False)
            self.assertIs(bit_perfect(t,{'volume':70},None,exclusive,123),False)
            self.assertIs(bit_perfect(t,{'mute':True},None,exclusive,123),False)
            self.assertIs(bit_perfect(t,{'audio-out-params':{'samplerate':48000}},None,exclusive,123),False)
            self.assertIs(bit_perfect(t,{'audio-out-params':{'channel-count':1}},None,exclusive,123),False)
            self.assertIs(bit_perfect(dict(t,codec='MP3'),None,None,exclusive,123),False)
        for codec in ('TTA','AIF','PCM','PCM_S24LE'):
            self.assertIs(bit_perfect(dict(t,codec=codec),facts,hw,True,123),True)
            self.assertIsNone(bit_perfect(dict(t,codec=codec),facts,hw,False,123))
        self.assertIsNone(bit_perfect(dict(t,codec='UNKNOWN'),facts,hw,True,123))
        self.assertIsNone(bit_perfect(t,facts,dict(hw,physical={'pcm':True}),True,123))
        self.assertIsNone(bit_perfect(t,facts,hw,True,None))
        self.assertIsNone(bit_perfect(t,facts,dict(hw,hog_pid=999),True,123))
        self.assertIs(bit_perfect(t,dict(facts,**{'audio-out-params':dict(fmt,format='float')}),hw,True,123),True)
        self.assertIs(bit_perfect(dict(t,bits=32),dict(facts,**{'audio-out-params':dict(fmt,format='float')}),hw,False,123),False)

if __name__=='__main__':unittest.main()

import json
import tempfile
import sys
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.playback.service import NativePlayback
from backend.playback.diagnostics import snapshot as diagnostic_snapshot
from backend.playback.devices import fourcc, executable, Devices as CoreAudioDevices
from backend.playback.mpv import Mpv, MpvError

DAC='coreaudio/DAC'
OTHER='coreaudio/other'
class Tracks:
    def track(self,tid):
        return dict(id=tid,available=1,duration=60,rate=96000,bits=24,channels=2,codec='FLAC',lossless=True,precision=24,layout=['FL','FR'])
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
    def __init__(self):self.calls=[];self.props={};self.reads=[];self.diagnostic_reads=[];self.diagnostic_endpoint="test-ipc"
    def start(self,path,device,exclusive,volume,position,mpv_path):
        self.calls.append((device,exclusive,volume,position));self.mpv_path=mpv_path;self.pid=123
        self.props={'time-pos':position,'pause':True,'mute':True,'volume':volume}
    def close(self):self.pid=None
    def set(self,k,v):self.props[k]=v
    def read(self,*keys):self.reads.append(keys);return {k:self.props.get(k) for k in keys}
    def read_diagnostics(self,endpoint,*keys):self.diagnostic_reads.append(keys);return {k:self.props.get(k) for k in keys}
class Devices:
    def __init__(self,engine):self.engine=engine;self.alive=True;self.lock=True
    def capabilities(self,mpv_path=''):
        path=mpv_path or '/default/bin/mpv'
        if path=='/missing/mpv':return {'available':False,'error':'missing','devices':[],'exclusive':False,'mpvPath':''}
        return {'available':True,'exclusive':True,'devices':[{'id':DAC},{'id':OTHER}],'mpvPath':path,'error':''}
    def state(self,device,include_formats=False,*,include_stream=False,diagnostics=False):return {'alive':self.alive,'hog_pid':self.engine.pid if self.lock else -1} if device in (DAC,OTHER) else None
class NativeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.file=self.root/'song';self.file.touch();self.engine=Engine();self.devices=Devices(self.engine);self.events=Events();self.s=self.make();self.addCleanup(self.s.close)
    def make(self):
        s=NativePlayback(self.root,Tracks(),Library(self.file),self.events,Listening(),self.engine,self.devices);s.ensure_worker=lambda:None;return s
    def cmd(self,action,**kwargs):return self.s.command(dict(action=action,epoch=self.s.epoch,**kwargs))
    def config(self,device=DAC,exclusive=True,mpv_path='/default/bin/mpv',workaround=True):return self.s.configure(dict(device=device,exclusive=exclusive,mpvPath=mpv_path,exclusiveChannelWorkaround=workaround))
    def play(self):return self.cmd('play_list',ids=['a','b','a'],index=0,shuffle=False)
    def test_disabled_library_stops_current_and_prunes_queue(self):
        original=self.s.track_service.track
        self.s.track_service.track=lambda tid: dict(original(tid),library_id='disabled' if tid=='a' else 'enabled')
        self.config();self.play();self.assertTrue(self.s.playing)
        self.s.retain_enabled_libraries(['enabled'])
        self.assertFalse(self.s.playing);self.assertIsNone(self.engine.pid)
        self.assertEqual([t['id'] for t in self.s.snapshot()['queue']],['b'])
    def test_library_pruning_publishes_even_when_session_save_fails(self):
        original=self.s.track_service.track
        self.s.track_service.track=lambda tid: dict(original(tid),library_id='disabled' if tid=='a' else 'enabled')
        self.config();self.play()
        with patch.object(self.s,'save',side_effect=OSError('disk failure')), self.assertLogs('backend.playback.service',level='ERROR'):
            self.s.retain_enabled_libraries(['enabled'])
        self.assertFalse(self.s.playing);self.assertIsNone(self.engine.pid)
        state=self.events.items[-1]['native.state']
        self.assertEqual([t['id'] for t in state['queue']],['b'])
        self.assertIn('disk failure',state['error'])

    def test_library_pruning_reports_stop_error_and_removes_invalid_queue(self):
        original=self.s.track_service.track
        self.s.track_service.track=lambda tid: dict(original(tid),library_id='disabled' if tid=='a' else 'enabled')
        self.config();self.play()
        with patch.object(self.engine,'close',side_effect=OSError('stop failure')), self.assertLogs('backend.playback.service',level='ERROR'):
            self.s.retain_enabled_libraries(['enabled'])
        state=self.events.items[-1]['native.state']
        self.assertFalse(state['playing']);self.assertEqual([t['id'] for t in state['queue']],['b'])
        self.assertIn('stop failure',state['error'])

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
    def test_manual_next_boundary_preserves_playback_and_automatic_end_is_quiet(self):
        self.config();self.cmd('play_list',ids=['a'],index=0,shuffle=False)
        generation=self.s.generation;pid=self.engine.pid;calls=list(self.engine.calls)
        result=self.cmd('next')
        self.assertEqual(result['notice'],'没有下一首曲目');self.assertEqual(result['error'],'');self.assertNotIn('notice',self.s.snapshot());self.assertTrue(self.s.playing)
        self.assertEqual(self.s.generation,generation);self.assertEqual(self.engine.pid,pid);self.assertEqual(self.engine.calls,calls)
        self.s.error='';self.s.advance(ended=True);self.assertFalse(self.s.playing);self.assertEqual(self.s.error,'')

    def test_expected_no_ops_do_not_replace_current_native_playback(self):
        self.config();self.play()
        original=self.s.track_service.track
        def track(tid):
            if tid=='gone':raise KeyError('Track not found')
            result=original(tid)
            if tid in ('b','offline'):result['available']=0
            return result
        self.s.track_service.track=track
        before=self.s.snapshot();events=len(self.events.items);calls=list(self.engine.calls)
        for action,args,message in [
            ('prev',{},'已经是第一首'),
            ('add',{'ids':['gone','offline'],'next':False},'没有可加入队列的曲目'),
            ('play_list',{'ids':['a','gone'],'index':1,'shuffle':False},'曲目不可用'),
            ('play_item',{'index':1,'queueRevision':self.s.queue_revision},'曲目不可用'),
            ('remove',{'index':99,'queueRevision':self.s.queue_revision},'队列已变化，请重试'),
            ('move',{'index':0,'delta':-1,'queueRevision':self.s.queue_revision},'队列已变化，请重试'),
        ]:
            with self.subTest(action=action):
                self.assertEqual(self.cmd(action,**args)['notice'],message)
                self.assertEqual(self.s.snapshot(),before);self.assertEqual(len(self.events.items),events);self.assertEqual(self.engine.calls,calls)
        # Legitimate rewind and a partially available add remain usable.
        self.engine.props['time-pos']=1;self.assertNotIn('notice',self.cmd('prev'));self.assertEqual(self.s.position,0)
        self.cmd('add',ids=['gone','a'],next=False);self.assertEqual(len(self.s.queue.items),4)

    def test_lock_required_before_unmute(self):
        self.config();self.devices.lock=False;self.play();self.assertFalse(self.s.playing);self.assertIsNone(self.engine.pid);self.assertTrue(self.engine.props['mute']);self.assertTrue(self.s.error)
    def test_format_negotiation_before_unmute(self):
        self.config()
        mono={'pcm':True,'float':False,'rate':16000,'bits':16,'precision':16,'channels':1}
        stereo={'pcm':True,'float':True,'rate':44100,'bits':32,'precision':24,'channels':2}
        def state(device,include_formats=False,*,include_stream=False,diagnostics=False):
            return {'alive':True,'hog_pid':self.engine.pid,'physical':self.physical,'virtual':self.physical,
                    'rate':self.physical['rate'],'transport':fourcc('bltn'),
                    'formats':[mono,stereo] if include_formats else []}
        start=self.engine.start
        def output_start(*args, output_options=()):
            start(*args)
            self.engine.props['audio-out-params']={'samplerate':self.physical['rate'],'channel-count':self.physical['channels'],'format':self.sample_name}
            self.assertEqual(output_options,('--audio-format=float','--audio-samplerate=44100'))
        self.engine.start=output_start
        self.devices.state=state
        self.physical=mono
        self.sample_name='float'
        with patch('backend.media.audio_formats._probe_audio',side_effect=AssertionError('Native must not probe')):
            self.play()
            self.assertFalse(self.s.playing);self.assertTrue(self.engine.props['mute']);self.assertIsNone(self.engine.pid)
            self.assertIn('目标输出格式',self.s.error)
            self.physical=stereo
            self.play()
            self.assertTrue(self.s.playing);self.assertFalse(self.engine.props['mute'])
            # Incomplete format evidence permits playback, but never certifies it.
            self.sample_name='unrecognized'
            self.play()
            self.assertTrue(self.s.playing);self.assertFalse(self.engine.props['mute'])
            self.engine.props.update({'current-ao':'coreaudio_exclusive','audio-device':DAC,
                'audio-params':{'samplerate':44100,'channel-count':2,'channels':'stereo','format':'s16'},
                'volume':100,'speed':1,'audio-speed-correction':1})
            self.engine.props['audio-out-params']['channels']='stereo'
            self.s.poll()
            self.assertTrue(self.s.playing);self.assertNotIn('targetMatch',self.s.runtime)
            self.engine.props['audio-out-params']['format']='float'
            self.s.poll()
            self.assertTrue(self.s.playing);self.assertNotIn('targetMatch',self.s.runtime)
            self.engine.props['audio-out-params']['format']='unrecognized'
            self.physical=mono
            with self.assertLogs('backend.playback.service',level='ERROR'):self.s.poll()
            self.assertFalse(self.s.playing);self.assertIsNone(self.engine.pid)
            self.assertIn('输出格式异常变化',self.s.error)

    def test_channel_workaround_disabled_and_shared_use_native_selection(self):
        calls=[]
        original_state=self.devices.state
        def state(device,include_formats=False,*,include_stream=False,diagnostics=False):
            calls.append((include_formats,include_stream))
            result=original_state(device,include_formats,include_stream=include_stream,diagnostics=diagnostics)
            if include_formats:raise AssertionError('Do not enumerate workaround candidates')
            return result
        self.devices.state=state
        for exclusive,workaround in ((True,False),(False,True),(False,False)):
            with self.subTest(exclusive=exclusive,workaround=workaround):
                self.config(exclusive=exclusive,workaround=workaround)
                calls.clear();self.engine.reads.clear()
                with patch('backend.playback.service.negotiate',side_effect=AssertionError('mpv selects output')):
                    self.play()
                    self.assertTrue(self.s.playing);self.assertIsNone(self.s.output_target)
                    self.assertEqual(self.engine.calls[-1][1],exclusive)
                    self.engine.props.update({'current-ao':'coreaudio_exclusive' if exclusive else 'coreaudio','audio-device':DAC,'audio-out-params':{'channel-count':1,'samplerate':16000,'format':'s16'}})
                    self.s.poll()
                self.assertTrue(self.s.playing)
                self.assertTrue(calls);self.assertTrue(all(c==(False,False) for c in calls))
                self.assertFalse(any('audio-out-params' in read for read in self.engine.reads))
                if exclusive:
                    self.devices.lock=False
                    with self.assertLogs('backend.playback.service',level='ERROR'):self.s.poll()
                    self.assertFalse(self.s.playing);self.assertIn('独占锁',self.s.error);self.devices.lock=True
                else:
                    self.cmd('pause')

    def test_channel_workaround_preference_default_and_persistence(self):
        self.assertIs(self.s.get_settings()['exclusiveChannelWorkaround'],True)
        self.config();self.play();self.cmd('volume',volume=.37)
        self.config(workaround=False)
        self.assertFalse(self.s.playing);self.assertEqual(self.s.volume,37)
        restored=self.make();self.assertIs(restored.get_settings()['exclusiveChannelWorkaround'],False);self.assertEqual(restored.get_settings()['device'],DAC);self.assertEqual(restored.volume,37);restored.close()
        previous=json.loads(self.s.settings_file.read_text());previous.pop('exclusiveChannelWorkaround');self.s.settings_file.write_text(json.dumps(previous))
        restored=self.make();self.assertIs(restored.get_settings()['exclusiveChannelWorkaround'],True);self.assertEqual(restored.get_settings()['device'],DAC);self.assertEqual(restored.volume,37);restored.close()
        with self.assertRaises(ValueError):self.config(workaround=1)
        self.config(exclusive=False,workaround=False);self.play();self.config(exclusive=False,workaround=True)
        self.assertTrue(self.s.playing);self.assertEqual(self.s.volume,37)

    def test_unavailable_device(self):
        self.config();self.devices.alive=False;self.play();self.assertFalse(self.s.playing);self.assertFalse(self.engine.calls)
    def test_queue_revision(self):
        self.config();self.play();rev=self.s.queue_revision;self.cmd('move',index=2,delta=-1,queueRevision=rev)
        self.assertEqual([x['id'] for x in self.s.snapshot()['queue']],['a','a','b'])
        before=self.s.snapshot();events=len(self.events.items)
        self.assertEqual(self.cmd('remove',index=1,queueRevision=rev)['notice'],'队列已变化，请重试')
        self.assertEqual(self.s.snapshot(),before);self.assertEqual(len(self.events.items),events)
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
    def test_diagnostics_observe_gain_and_mute_only_on_request(self):
        self.config();self.play()
        self.engine.props.update({'current-ao':'coreaudio_exclusive','audio-device':DAC,'volume':70,'mute':False})
        with patch('backend.media.audio_formats.codec_classifications',side_effect=AssertionError('format snapshot must not classify codecs')) as classify:
            self.s.poll();self.s.poll();classify.assert_not_called()
            self.assertFalse(self.engine.diagnostic_reads)
            self.assertNotIn('volume',self.s.runtime);self.assertNotIn('mute',self.s.runtime)
            self.assertFalse(any('audio-params' in keys or 'speed' in keys or 'mute' in keys for keys in self.engine.reads))
            result=diagnostic_snapshot(self.s)
            self.assertEqual(result['runtime']['volume'],70);self.assertIs(result['runtime']['mute'],False)
            self.assertNotIn('codecs',result);self.assertNotIn('targetMatch',result['runtime']);classify.assert_not_called()
            self.assertEqual(self.engine.diagnostic_reads[-1],('current-ao','audio-device','audio-params','audio-out-params','volume','mute'))
            self.assertEqual(len(self.engine.diagnostic_reads),1)
            self.cmd('volume',volume=1);self.engine.props.update({'volume':100,'mute':True})
            result=diagnostic_snapshot(self.s);self.assertEqual(result['runtime']['volume'],100);self.assertIs(result['runtime']['mute'],True)
            self.assertNotIn('volume',self.s.snapshot()['native']['runtime'])
            with patch.object(self.engine,'read_diagnostics',side_effect=OSError('diagnostic connection failed')):
                with self.assertLogs('backend.playback.diagnostics',level='ERROR'):
                    partial=diagnostic_snapshot(self.s)['runtime'];self.assertIsNone(partial['source']);self.assertTrue(partial['hardware']['alive'])
                self.assertTrue(self.s.playing);self.assertEqual(self.s.error,'')
            self.s.poll();self.assertTrue(self.s.playing)
            self.cmd('pause');self.assertIsNone(diagnostic_snapshot(self.s)['runtime'])

    def test_diagnostic_resume_is_a_new_playback_instance(self):
        self.config();self.play()
        props={'current-ao':'coreaudio_exclusive','audio-device':DAC,'audio-params':{'samplerate':44100},'audio-out-params':{'samplerate':44100}}
        self.engine.props.update(props)
        with patch('backend.media.audio_formats.codec_classifications',side_effect=AssertionError('format snapshot must not classify codecs')) as classify:
            first=diagnostic_snapshot(self.s)
            self.assertEqual(first['runtime']['source']['samplerate'],44100)
            self.cmd('pause');self.cmd('resume')
            self.engine.props.update(props)
            self.s.poll()
            classify.assert_not_called()
            self.assertEqual(len(self.engine.diagnostic_reads),1)
            second=diagnostic_snapshot(self.s)
            self.assertGreater(second['generation'],first['generation'])
            self.assertEqual(second['runtime']['source']['samplerate'],44100)
            self.assertEqual(second['trackId'],first['trackId'])

    def test_diagnostic_partial_hal_failure_retains_mpv_and_never_changes_playback(self):
        self.config();self.play()
        self.engine.props.update({'audio-device':DAC,'current-ao':'coreaudio_exclusive','audio-params':{'samplerate':44100}})
        with patch.object(self.devices,'state',side_effect=OSError('HAL unavailable')):
            with self.assertLogs('backend.playback.diagnostics',level='ERROR'):
                result=diagnostic_snapshot(self.s)
        self.assertEqual(result['device'],DAC);self.assertIsNone(result['runtime']['hardware'])
        self.assertEqual(result['runtime']['source']['samplerate'],44100)
        self.assertTrue(self.s.playing);self.assertEqual(self.s.error,'')
        self.engine.props['audio-device']=OTHER
        self.assertIsNone(diagnostic_snapshot(self.s)['runtime']);self.assertTrue(self.s.playing)

    def test_diagnostic_unknown_alive_retains_facts_and_unbound_device_is_explicit(self):
        self.config();self.play()
        self.engine.props.update({'audio-device':DAC,'current-ao':'coreaudio_exclusive'})
        for alive in (None, True, False, 0, 1):
            hw={'alive':alive,'name':'DAC','rate':96000}
            with patch.object(self.devices,'state',return_value=hw):
                result=diagnostic_snapshot(self.s)['runtime']
                self.assertEqual(result['hardware'],{'alive':False} if alive == 0 else hw)
                self.assertEqual(result['device'],DAC)
        self.engine.props['audio-device']=None
        self.assertIsNone(diagnostic_snapshot(self.s)['runtime']['device'])
        self.assertTrue(self.s.playing);self.assertEqual(self.s.error,'')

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
    def test_diagnostic_ipc_is_independent_and_read_only(self):
        import json, socket, threading
        endpoint=str(self.root/'diagnostic.sock')
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener:
            listener.bind(endpoint);listener.listen(1)
            commands=[]
            def respond():
                with listener.accept()[0] as connection, connection.makefile('rb') as reader:
                    for _ in range(2):
                        msg=json.loads(reader.readline());commands.append(msg['command'])
                        connection.sendall((json.dumps({'request_id':msg['request_id'],'error':'success','data':70})+'\n').encode())
            worker=threading.Thread(target=respond);worker.start()
            self.assertEqual(Mpv.read_diagnostics(endpoint,'volume','speed'),{'volume':70,'speed':70})
            worker.join(timeout=3);self.assertFalse(worker.is_alive())
            self.assertEqual(commands,[['get_property','volume'],['get_property','speed']])
        with self.assertRaises(OSError):Mpv.read_diagnostics(str(self.root/'missing'),'volume')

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
    def test_native_lifecycle_without_any_media_probe_or_diagnostic_verdict(self):
        self.config()
        with patch('backend.media.audio_formats.probe_audio',side_effect=AssertionError('no source probe')), patch('backend.media.audio_formats._capability_output',side_effect=AssertionError('no diagnostic table')):
            self.play()
            self.assertTrue(self.s.playing)
            self.engine.props.update({'current-ao':'coreaudio_exclusive','audio-device':DAC,'audio-params':None,'audio-out-params':None,'speed':None,'audio-speed-correction':None})
            self.s.poll()
            self.assertTrue(self.s.playing);self.assertEqual(self.engine.pid,123)
            self.assertNotIn('bitPerfect',self.s.runtime)
            self.assertNotIn('source',self.s.runtime);self.assertTrue(self.s.runtime['exclusive']);self.assertEqual(set(self.s.runtime),{'device','hardware','exclusive'});self.assertEqual(set(self.s.runtime['hardware']),{'name','rate'})
            self.cmd('seek',position=10);self.cmd('volume',volume=.5)
            self.cmd('pause');self.assertFalse(self.s.playing)
            self.cmd('resume');self.assertTrue(self.s.playing)
            self.cmd('next');self.assertEqual(self.s.current['id'],'b');self.assertTrue(self.s.playing)
            self.cmd('add',ids=['c'],next=False);self.assertEqual(len(self.s.snapshot()['queue']),4)
            self.engine.props.update({'current-ao':'coreaudio_exclusive','audio-device':DAC,'eof-reached':True,'time-pos':60})
            self.s.poll();self.assertTrue(self.s.playing)

if __name__=='__main__':unittest.main()

"""Server-owned native queue and playback lifecycle. Browser state never enters here."""
import copy
import json
import math
import threading
import time
import uuid
import logging
from pathlib import Path
from backend.core.json_store import atomic_json
from backend.playback.devices import Devices, executable
from backend.playback.audio_path import negotiate, matches_target
from backend.playback.mpv import Mpv, MpvError
from backend.playback.listening import NativeListening

from backend.playback.queue import NativeQueue, MAX_QUEUE, RANDOM_BATCH


def number(value, minimum, maximum):
    if type(value) not in (int,float) or not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError('Invalid numeric playback parameter')
    return value


def boolean(value):
    if type(value) is not bool:
        raise ValueError('Invalid playback flag')
    return value




class NativePlayback:
    def __init__(self, data, tracks, settings, events, listening, engine=None, devices=None):
        self.track_service = tracks
        self.library_settings = settings
        self.events = events
        self.engine = engine or Mpv()
        self.devices = devices or Devices()
        self.lock = threading.RLock()
        self.closed = threading.Event()
        self.worker = None
        self.directory = data/'playback'
        self.settings_file = self.directory/'native-settings.json'
        self.session_file = self.directory/'native-session.json'
        self.settings = {'mpvPath':'','device':None,'exclusive':False,'exclusiveChannelWorkaround':True,'volumes':{}}
        self.queue = NativeQueue()
        self.position = 0
        self.playing = False
        self.error = ''
        self.runtime = None
        self.source_spec = None
        self.output_target = None
        self.epoch = str(uuid.uuid4())
        self.revision = 0
        self.queue_revision = 0
        self.generation = 0
        self.last_save = 0
        self.listening = NativeListening(listening, events)
        self.restore()

    def restore(self):
        try:
            data = json.loads(self.settings_file.read_text())
            if isinstance(data,dict):
                # A newly added preference defaults to the established playback strategy.
                data.setdefault('exclusiveChannelWorkaround', self.settings['exclusiveChannelWorkaround'])
            if isinstance(data,dict) and set(data)==set(self.settings) and isinstance(data['mpvPath'],str) and type(data.get('exclusive')) is bool and type(data.get('exclusiveChannelWorkaround')) is bool and (data.get('device') is None or isinstance(data['device'],str)) and isinstance(data.get('volumes'),dict):
                self.settings = data
        except (OSError,ValueError):
            pass
        try:
            data = json.loads(self.session_file.read_text())
            self.queue.restore(data,self.track_service.track)
            self.position = min(number(data['position'],0,1e9),self.duration) if self.current else 0
        except FileNotFoundError:
            pass
        except (OSError,ValueError,TypeError,KeyError,IndexError):
            logging.getLogger(__name__).warning('Native session could not be fully restored')

    @property
    def current(self):
        return self.queue.current

    @property
    def duration(self):
        return self.current.get('duration',0) or 0 if self.current else 0

    @property
    def volume(self):
        value = self.settings['volumes'].get(self.settings['device'],20)
        return value if type(value) in (int,float) and 0<=value<=100 else 20

    def save(self):
        atomic_json(self.session_file,{**self.queue.saved(),'position':self.position})
        self.last_save = time.monotonic()

    def retain_enabled_libraries(self, libraries):
        enabled=set(libraries)
        with self.lock:
            indices=[i for i,t in enumerate(self.queue.items) if t.get('library_id') not in enabled]
            if not indices: return
            if self.queue.index in indices:
                self.checkpoint_engine()
                try:
                    self.halt()
                except (OSError, MpvError) as exc:
                    self.error=str(exc)
                    self.runtime=self.source_spec=self.output_target=None
                    logging.getLogger(__name__).exception('Native library playback stop failed')
                self.listening.select(None)
                self.position=0; self.generation+=1
            for i in reversed(indices): self.queue.remove(i)
            try:
                self.save()
            except OSError as exc:
                # The in-memory queue has already been reconciled. A stale saved
                # session is filtered against live tracks on the next restore.
                self.error=str(exc)
                logging.getLogger(__name__).exception('Native library queue persistence failed')
            self.publish(True)

    def snapshot(self):
        with self.lock:
            return {'epoch':self.epoch,'revision':self.revision,'queueRevision':self.queue_revision,'generation':self.generation,**copy.deepcopy(self.queue.snapshot()),'position':self.position,'duration':self.duration,'playing':self.playing,'loading':False,'error':self.error,'volume':self.volume/100,'native':{'settings':copy.deepcopy(self.settings),'runtime':copy.deepcopy(self.runtime)}}

    def publish(self, structural=False):
        self.revision += 1
        if structural:
            self.queue_revision += 1
        state = self.snapshot()
        self.events.publish(**{'native.state':state})
        return state

    def capabilities(self):
        with self.lock:
            path = self.settings['mpvPath']
        return self.devices.capabilities(path)

    def probe(self, data):
        if set(data)!={'mpvPath'} or not isinstance(data['mpvPath'],str) or len(data['mpvPath'])>4096:
            raise ValueError('Invalid mpv path')
        return self.devices.capabilities(data['mpvPath'])

    def get_settings(self):
        with self.lock:
            result = copy.deepcopy(self.settings)
        if not result['mpvPath']:
            result['mpvPath'] = executable() or ''
        return result

    def configure(self, data):
        if set(data)!={'mpvPath','device','exclusive','exclusiveChannelWorkaround'}:
            raise ValueError('Invalid Native playback settings')
        device = data['device']
        if device is not None and (not isinstance(device,str) or not device.startswith('coreaudio/') or not device.split('/',1)[1]):
            raise ValueError('Select an explicit output device')
        exclusive = boolean(data['exclusive'])
        workaround = boolean(data['exclusiveChannelWorkaround'])
        if device is None and exclusive:
            raise ValueError('请先选择输出设备')
        # Probe before interrupting playback. A failed edit leaves existing settings intact.
        caps = self.probe({'mpvPath':data['mpvPath']})
        if not caps['available']:
            raise ValueError(caps['error'] or 'mpv CoreAudio driver unavailable')
        if device is not None and (not any(d['id']==device for d in caps['devices']) or exclusive and not caps['exclusive']):
            raise ValueError('指定音频设备或独占模式不可用')
        with self.lock:
            updates = {'mpvPath':caps['mpvPath'],'device':device,'exclusive':exclusive,'exclusiveChannelWorkaround':workaround}
            if any(self.settings[k]!=v for k,v in updates.items()):
                if any(self.settings[k]!=updates[k] for k in ('mpvPath','device','exclusive')) or exclusive:
                    self.checkpoint_engine();self.halt()
                self.settings.update(updates)
                atomic_json(self.settings_file,self.settings)
                self.error = ''
                self.save()
                self.publish()
            return self.get_settings()

    def halt(self):
        self.playing = False
        self.listening.stop()
        self.engine.close()
        self.runtime = None
        self.source_spec = None
        self.output_target = None

    def fail(self, error):
        self.halt()
        self.error = str(error)
        self.save()
        self.publish()

    def safe_hardware(self, include_formats=False):
        device = self.settings['device']
        hardware = None
        if isinstance(device,str) and device.startswith('coreaudio/') and device.split('/',1)[1]:
            hardware = self.devices.state(device, include_formats=include_formats, include_stream=bool(self.output_target))
        if not hardware or not hardware.get('alive'):
            raise MpvError('指定音频设备已断开或不可用')
        if self.settings['exclusive'] and self.engine.pid and hardware.get('hog_pid')!=self.engine.pid:
            raise MpvError('未取得指定音频设备的硬件独占锁')
        return hardware

    def start(self):
        if not self.current:
            return
        if not self.settings['device']:
            self.fail('请先选择 Native 输出设备');return
        self.error = ''
        try:
            track = self.track_service.track(self.current['id'])
            if not track['available']:
                raise MpvError('曲目不可用')
            path = self.library_settings.path(track)
            if not path.is_file():
                raise MpvError('曲目文件不可用')
            # Only indexed facts are needed for the existing anti-downmix guard.
            self.source_spec = {key:track.get(key) for key in ('codec','bits','rate','channels','bitrate','size','lossless','precision','layout','sample','sample_fmt','channel_layout') if key in track}
            workaround = self.settings['exclusive'] and self.settings['exclusiveChannelWorkaround']
            hw = self.safe_hardware(include_formats=workaround)
            self.output_target = negotiate(self.source_spec, hw.get('formats')) if workaround else None
            args = (path,self.settings['device'],self.settings['exclusive'],self.volume,self.position,self.settings['mpvPath'])
            if self.output_target:
                self.engine.start(*args, output_options=self.output_target['options'])
            else:
                self.engine.start(*args)
            hw = self.safe_hardware()
            if self.output_target and matches_target(self.output_target, self.engine.read('audio-out-params'), hw) is False:
                raise MpvError('指定音频设备未协商到目标输出格式')
            self.engine.set('mute',False)
            self.engine.set('pause',False)
            self.playing = True
            self.ensure_worker()
        except (OSError,ValueError,KeyError,MpvError) as exc:
            self.fail(exc)

    def select(self, index):
        self.checkpoint_engine();self.halt()
        self.queue.select(index)
        self.position = 0
        self.generation += 1
        self.listening.select(self.current['id'])
        self.start()
        self.refill()

    def refill(self):
        request = self.queue.refill_request()
        if request is None:
            return
        try:
            result = self.track_service.random_tracks(*request)
        except Exception:
            logging.getLogger(__name__).exception('Native random queue refill failed');return
        self.queue.accept_refill(result,request[1],request[3])

    def advance(self, ended=False):
        if not (ended and self.queue.repeat=='one' and self.current):
            self.refill()
        index = self.queue.next_index(ended)
        if index >= 0:
            self.select(index)
        elif ended:
            self.halt();self.position=self.duration
        if index < 0 and self.queue.rolling:
            self.error='暂无可补充的曲目，请重试下一首。'
        return index

    def tracks(self, ids):
        if not isinstance(ids,list) or len(ids)>MAX_QUEUE or any(not isinstance(i,str) or not i or len(i)>128 for i in ids):
            raise ValueError('Invalid track IDs')
        result=[]
        for tid in ids:
            try:track=self.track_service.track(tid)
            except KeyError:continue
            if track['available']:result.append(track)
        return result

    def command(self, data):
        action=data.get('action')
        fields={'play_list':{'ids','index','shuffle'},'random':{'selection'},'add':{'ids','next'},'play_item':{'index','queueRevision'},'remove':{'index','queueRevision'},'move':{'index','delta','queueRevision'},'seek':{'position'},'volume':{'volume'}}
        if not isinstance(action,str) or set(data)-{'action','epoch'}!=fields.get(action,set()):raise ValueError('Invalid native playback command')
        with self.lock:
            if self.closed.is_set():raise ValueError('Native playback is shutting down')
            if data.get('epoch')!=self.epoch:raise ValueError('Native 播放会话已变化，请重试')
            previous_error=self.error
            def no_change(message):
                self.error=previous_error
                return {**self.snapshot(),'notice':message}
            if action in ('play_item','remove','move') and data.get('queueRevision')!=self.queue_revision:
                return no_change('队列已变化，请重试')
            self.error='';notice=None
            structural=action in ('play_list','random','play_item','next','prev','add','remove','move','shuffle','repeat','reset')
            if action=='play_list':
                ids=data.get('ids');items=self.tracks(ids);shuffle=boolean(data.get('shuffle'));i=data.get('index')
                if i is not None and (type(i) is not int or not 0<=i<len(ids)):raise ValueError('Invalid queue index')
                selected=ids[i] if i is not None else None
                # Preserve duplicate-track occurrences when unavailable items are filtered.
                available={t['id'] for t in items}
                if not items or (selected is not None and selected not in available):
                    return no_change('曲目不可用')
                first=sum(ids[j] in available for j in range(i or 0)) if selected in available else 0
                self.checkpoint_engine();self.halt()
                self.select(self.queue.replace(items,first if i is not None else -1,shuffle))
            elif action=='random':
                result=self.track_service.random_tracks(data.get('selection'),[],[],RANDOM_BATCH)
                if not result['items']:raise ValueError('没有可播放的在线曲目')
                self.checkpoint_engine();self.halt()
                rolling=data['selection'] if result['total']>len(result['items']) else None
                self.select(self.queue.replace(result['items'],-1,True,rolling,result['total']))
            elif action=='add':
                items=self.tracks(data.get('ids'));next_item=boolean(data.get('next'))
                if not items:return no_change('没有可加入队列的曲目')
                self.queue.add(items,next_item)
            elif action in ('play_item','remove','move'):
                i=data.get('index')
                if type(i) is not int:raise ValueError('Invalid queue index')
                if not 0<=i<len(self.queue.items):return no_change('队列已变化，请重试')
                if action=='play_item':
                    try:track=self.track_service.track(self.queue.items[i]['id'])
                    except KeyError:track=None
                    if not track or not track['available']:return no_change('曲目不可用')
                    self.select(i)
                elif action=='remove':
                    if i==self.queue.index:
                        self.checkpoint_engine();self.halt();self.listening.select(None);self.position=0;self.generation+=1
                    self.queue.remove(i)
                    self.refill()
                else:
                    d=data.get('delta')
                    if type(d) is not int or d not in (-1,1):raise ValueError('Invalid move')
                    at=self.queue.order.index(i) if self.queue.shuffle else i
                    if not 0<=at+d<len(self.queue.items):return no_change('队列已变化，请重试')
                    self.queue.move(i,d)
            elif action=='next':
                if self.advance()<0 and not self.queue.rolling:notice='没有下一首曲目'
            elif action=='prev':
                self.checkpoint_engine()
                index=self.queue.previous_index()
                if self.position>3 or (index<0 and self.position>0):self.seek(0)
                elif index>=0:self.select(index)
                else:return no_change('已经是第一首')
            elif action=='shuffle':self.queue.toggle_shuffle()
            elif action=='repeat':self.queue.cycle_repeat()
            elif action=='reset':
                self.checkpoint_engine();self.halt();self.listening.select(None);self.queue.reset();self.position=0;self.generation+=1
            elif action in ('stop','pause'):self.checkpoint_engine();self.halt()
            elif action=='resume' or action=='toggle':
                if action=='toggle' and self.playing:self.checkpoint_engine();self.halt()
                elif self.current and not self.playing:
                    if self.position>=self.duration:self.position=0;self.listening.select(self.current['id'])
                    if self.listening.track!=self.current['id']:self.listening.select(self.current['id'])
                    self.generation+=1
                    self.start()
            elif action=='seek':self.seek(number(data.get('position'),0,1e9))
            elif action=='volume':
                volume=number(data.get('volume'),0,1)*100
                if not self.settings['device']:raise ValueError('请先选择 Native 输出设备')
                if self.engine.pid:
                    try:self.engine.set('volume',volume)
                    except (OSError,MpvError) as exc:self.fail(exc);return self.snapshot()
                self.settings['volumes'][self.settings['device']]=volume;atomic_json(self.settings_file,self.settings)
            else:raise ValueError('Unknown native playback action')
            self.save()
            state=self.publish(structural)
            return {**state,'notice':notice} if notice else state

    def checkpoint_engine(self):
        if self.playing and self.engine.pid:
            try:
                facts=self.engine.read('time-pos','pause','paused-for-cache')
                if facts['time-pos'] is not None:
                    self.position=facts['time-pos'];self.listening.sample(self.position,not facts['pause'] and not facts['paused-for-cache'])
            except (OSError,MpvError,ValueError):
                pass

    def seek(self, position):
        self.checkpoint_engine();self.listening.stop();self.position=min(position,self.duration)
        if self.engine.pid:
            try:self.engine.set('time-pos',self.position)
            except (OSError,MpvError) as exc:self.fail(exc)

    def ensure_worker(self):
        if self.worker is None:
            self.worker=threading.Thread(target=self.monitor,name='native-playback',daemon=True);self.worker.start()

    def monitor(self):
        while not self.closed.wait(.35):
            with self.lock:
                if self.playing:self.poll()

    def poll(self):
        """One observation under the service lock."""
        try:
            hw=self.safe_hardware()
            facts=self.engine.read('time-pos','pause','eof-reached','idle-active','audio-device','current-ao','paused-for-cache','seeking', *(['audio-out-params'] if self.output_target else []))
            if facts['eof-reached']:
                if facts['time-pos'] is not None:self.listening.sample(facts['time-pos'],True)
                self.advance(True);self.save();self.publish(True);return
            if facts['idle-active'] or facts['current-ao']!=('coreaudio_exclusive' if self.settings['exclusive'] else 'coreaudio') or facts['audio-device']!=self.settings['device']:
                raise MpvError('Native 音频输出中断')
            match = matches_target(self.output_target, facts, hw)
            if match is False:
                raise MpvError('指定音频设备输出格式异常变化')
            old_runtime=self.runtime
            # Only playback/guard facts are published. Signal Path reads its own snapshot.
            self.runtime={'device':self.settings['device'],
                'hardware':{k:hw.get(k) for k in ('name','rate')},
                'exclusive':bool(self.engine.pid) and hw.get('hog_pid')==self.engine.pid}
            if facts['time-pos'] is not None:self.position=facts['time-pos']
            self.listening.sample(self.position,not facts['pause'] and not facts['paused-for-cache'] and not facts['seeking'])
            if time.monotonic()-self.last_save>=5:self.save()
            if old_runtime!=self.runtime:self.publish()
            else:
                self.revision+=1;self.events.publish(**{'native.position':{'epoch':self.epoch,'revision':self.revision,'generation':self.generation,'position':self.position}})
        except Exception as exc:
            logging.getLogger(__name__).exception('Native playback monitoring failed')
            self.fail(exc)

    def close(self):
        if self.closed.is_set():return
        self.closed.set()
        with self.lock:
            self.checkpoint_engine();self.halt()
            if self.session_file.exists():self.save()
        if self.worker and self.worker is not threading.current_thread():self.worker.join(timeout=3)

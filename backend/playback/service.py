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
from backend.playback.devices import Devices, executable, fourcc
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


_AUDIO_CODECS = json.loads((Path(__file__).resolve().parents[2] / 'contracts/audio-codecs.json').read_text(encoding='utf-8'))


def bit_perfect(track, facts, hardware, exclusive, pid):
    """Known losses take precedence over missing evidence; shared output is unverified."""
    track, facts, hardware = track or {}, facts or {}, hardware or {}
    codec = str(track.get('codec','')).upper()
    if codec in _AUDIO_CODECS['lossy'] or hardware.get('transport') in {fourcc('blue'), fourcc('blea')}:
        return False
    gain = {'volume':100,'mute':False,'speed':1,'audio-speed-correction':1}
    if any(facts.get(k) is not None and facts[k] != expected for k,expected in gain.items()):
        return False
    src, out, phys = (facts.get('audio-params') or {}, facts.get('audio-out-params') or {}, hardware.get('physical') or {})
    def known(value):
        return type(value) in (int,float) and math.isfinite(value) and value > 0
    rates = [track.get('rate'),src.get('samplerate'),out.get('samplerate'),hardware.get('rate'),phys.get('rate')]
    channels = [track.get('channels'),src.get('channel-count'),out.get('channel-count'),phys.get('channels')]
    def differs(values):
        return len({value for value in values if known(value)}) > 1
    if differs(rates) or differs(channels) or (src.get('channels') and out.get('channels') and src['channels'] != out['channels']):
        return False
    lossless = codec in _AUDIO_CODECS['lossless'] or any(codec.startswith(p) for p in _AUDIO_CODECS['losslessPrefixes'])
    bits = track.get('bits')
    def precision(params):
        return {'u8':8,'s16':16,'s32':32,'float':24,'double':53}.get((params.get('format') or '').rstrip('p'))
    capacity = phys.get('bits') if phys.get('pcm') and type(phys.get('float')) is bool else None
    if known(capacity) and phys['float']:
        capacity = min(24,capacity)
    precisions = [precision(src),precision(out),capacity]
    if lossless and known(bits) and any(known(p) and p < bits for p in precisions):
        return False
    if not exclusive or not pid or hardware.get('hog_pid') != pid or not phys.get('pcm') or hardware.get('transport') not in {fourcc('usb '),fourcc('bltn')}:
        return None
    if not lossless or not known(bits) or not all(known(v) for v in rates+channels+precisions) or not src.get('channels') or not out.get('channels') or any(facts.get(k) is None for k in gain):
        return None
    return True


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
        self.settings = {'mpvPath':'','device':None,'exclusive':False,'volumes':{}}
        self.queue = NativeQueue()
        self.position = 0
        self.playing = False
        self.error = ''
        self.runtime = None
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
            if isinstance(data,dict) and set(data)==set(self.settings) and isinstance(data['mpvPath'],str) and type(data.get('exclusive')) is bool and (data.get('device') is None or isinstance(data['device'],str)) and isinstance(data.get('volumes'),dict):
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
        if set(data)!={'mpvPath','device','exclusive'}:
            raise ValueError('Invalid Native playback settings')
        device = data['device']
        if device is not None and (not isinstance(device,str) or not device.startswith('coreaudio/') or not device.split('/',1)[1]):
            raise ValueError('Select an explicit output device')
        exclusive = boolean(data['exclusive'])
        if device is None and exclusive:
            raise ValueError('请先选择输出设备')
        # Probe before interrupting playback. A failed edit leaves existing settings intact.
        caps = self.probe({'mpvPath':data['mpvPath']})
        if not caps['available']:
            raise ValueError(caps['error'] or 'mpv CoreAudio driver unavailable')
        if device is not None and (not any(d['id']==device for d in caps['devices']) or exclusive and not caps['exclusive']):
            raise ValueError('指定音频设备或独占模式不可用')
        with self.lock:
            updates = {'mpvPath':caps['mpvPath'],'device':device,'exclusive':exclusive}
            if any(self.settings[k]!=v for k,v in updates.items()):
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

    def fail(self, error):
        self.halt()
        self.error = str(error)
        self.save()
        self.publish()

    def safe_hardware(self):
        device = self.settings['device']
        hardware = self.devices.state(device) if isinstance(device,str) and device.startswith('coreaudio/') and device.split('/',1)[1] else None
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
            self.safe_hardware()
            self.engine.start(path,self.settings['device'],self.settings['exclusive'],self.volume,self.position,self.settings['mpvPath'])
            self.safe_hardware()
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

    def tracks(self, ids):
        if not isinstance(ids,list) or len(ids)>MAX_QUEUE or any(not isinstance(i,str) or not i or len(i)>128 for i in ids):
            raise ValueError('Invalid track IDs')
        result=[]
        for tid in ids:
            track=self.track_service.track(tid)
            if track['available']:result.append(track)
        if not result:raise ValueError('没有可播放的在线曲目')
        return result

    def command(self, data):
        action=data.get('action')
        fields={'play_list':{'ids','index','shuffle'},'random':{'selection'},'add':{'ids','next'},'play_item':{'index','queueRevision'},'remove':{'index','queueRevision'},'move':{'index','delta','queueRevision'},'seek':{'position'},'volume':{'volume'}}
        if not isinstance(action,str) or set(data)-{'action','epoch'}!=fields.get(action,set()):raise ValueError('Invalid native playback command')
        with self.lock:
            if self.closed.is_set():raise ValueError('Native playback is shutting down')
            if data.get('epoch')!=self.epoch:raise ValueError('Native 播放会话已变化，请重试')
            if action in ('play_item','remove','move') and data.get('queueRevision')!=self.queue_revision:
                raise ValueError('队列已变化，请重试')
            self.error=''
            structural=action in ('play_list','random','play_item','next','prev','add','remove','move','shuffle','repeat','reset')
            if action=='play_list':
                ids=data.get('ids');items=self.tracks(ids);shuffle=boolean(data.get('shuffle'));i=data.get('index')
                if i is not None and (type(i) is not int or not 0<=i<len(ids)):raise ValueError('Invalid queue index')
                selected=ids[i] if i is not None else None
                # Preserve duplicate-track occurrences when unavailable items are filtered.
                available={t['id'] for t in items}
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
                self.queue.add(self.tracks(data.get('ids')),boolean(data.get('next')))
            elif action in ('play_item','remove','move'):
                i=data.get('index')
                if type(i) is not int or not 0<=i<len(self.queue.items):raise ValueError('Invalid queue index')
                if action=='play_item':self.select(i)
                elif action=='remove':
                    if i==self.queue.index:
                        self.checkpoint_engine();self.halt();self.listening.select(None);self.position=0;self.generation+=1
                    self.queue.remove(i)
                    self.refill()
                else:
                    d=data.get('delta')
                    if type(d) is not int or d not in (-1,1):raise ValueError('Invalid move')
                    self.queue.move(i,d)
            elif action=='next':self.advance()
            elif action=='prev':
                if self.position>3:self.seek(0)
                else:
                    index=self.queue.previous_index()
                    if index>=0:self.select(index)
                    else:self.seek(0)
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
                    self.start()
            elif action=='seek':self.seek(number(data.get('position'),0,1e9))
            elif action=='volume':
                volume=number(data.get('volume'),0,1)*100
                if not self.settings['device']:raise ValueError('请先选择 Native 输出设备')
                if self.engine.pid:
                    try:self.engine.set('volume',volume)
                    except (OSError,MpvError) as exc:self.fail(exc);return self.snapshot()
                if self.runtime:
                    self.runtime['bitPerfect']=False if volume!=100 else None
                    self.runtime['volume']=None  # refreshed from mpv on the next observation
                self.settings['volumes'][self.settings['device']]=volume;atomic_json(self.settings_file,self.settings)
            else:raise ValueError('Unknown native playback action')
            self.save()
            return self.publish(structural)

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
            facts=self.engine.read('time-pos','pause','eof-reached','idle-active','audio-device','current-ao','audio-params','audio-out-params','volume','mute','speed','audio-speed-correction','paused-for-cache','seeking')
            if facts['eof-reached']:
                if facts['time-pos'] is not None:self.listening.sample(facts['time-pos'],True)
                self.advance(True);self.save();self.publish(True);return
            if facts['idle-active'] or facts['current-ao']!=('coreaudio_exclusive' if self.settings['exclusive'] else 'coreaudio') or facts['audio-device']!=self.settings['device']:
                raise MpvError('Native 音频输出中断')
            old_runtime=self.runtime
            self.runtime={'device':self.settings['device'],'driver':facts['current-ao'],'source':facts['audio-params'],'output':facts['audio-out-params'],'hardware':hw,'exclusive':hw.get('hog_pid')==self.engine.pid,'volume':facts['volume'],'mute':facts['mute'],'bitPerfect':bit_perfect(self.current,facts,hw,self.settings['exclusive'],self.engine.pid)}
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

"""Private inherited mpv JSON IPC: the player exits when its parent socket closes."""
import json
import socket
import subprocess
import time
import tempfile
import logging
from pathlib import Path
from backend.playback.devices import executable


class MpvError(RuntimeError):
    pass


class Mpv:
    def __init__(self):
        self.process = None
        self.client = None
        self.reader = None
        self.serial = 0
        self.diagnostic_directory = None

    @property
    def pid(self):
        return self.process.pid if self.process else None

    @property
    def diagnostic_endpoint(self):
        return str(Path(self.diagnostic_directory.name) / 'ipc') if self.diagnostic_directory else None

    def start(self, path, device, exclusive, volume, position, mpv_path, output_options=()):
        self.close()
        if not isinstance(device,str) or not device.startswith('coreaudio/') or not device.split('/',1)[1]:
            raise MpvError('Select an explicit CoreAudio device')
        binary = executable(mpv_path)
        if not binary:
            raise MpvError('mpv unavailable')
        self.client, child = socket.socketpair()
        self.client.settimeout(2)
        self.reader = self.client.makefile('rb')
        # A private, passive IPC listener isolates optional diagnostics from
        # the inherited playback socket. No diagnostic command runs at startup.
        try:
            self.diagnostic_directory = tempfile.TemporaryDirectory(prefix='resonance-mpv-', dir='/tmp')
        except OSError:
            logging.getLogger(__name__).warning('Native diagnostic IPC directory unavailable')
        diagnostic_option = [f'--input-ipc-server={self.diagnostic_endpoint}'] if self.diagnostic_endpoint else []
        args = [binary, '--no-config', '--load-scripts=no', '--vid=no', '--audio-display=no', '--audio-file-auto=no', '--autoload-files=no', '--input-terminal=no', '--input-media-keys=no', '--terminal=no', '--idle=yes', '--keep-open=yes', '--gapless-audio=no', '--pause=yes', '--mute=yes', '--speed=1', '--video-sync=audio', '--replaygain=no', '--audio-fallback-to-null=no', f'--audio-device={device}', f'--audio-exclusive={"yes" if exclusive else "no"}', f'--volume={volume}', f'--start={position}', f'--input-ipc-client=fd://{child.fileno()}', *output_options, *diagnostic_option, '--', str(path)]
        try:
            try:
                self.process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, pass_fds=(child.fileno(),))
            finally:
                child.close()
            deadline = time.monotonic()+8
            while time.monotonic()<deadline and self.process.poll() is None:
                facts = self.read('current-ao', 'audio-out-params', 'audio-device')
                if facts['current-ao'] == ('coreaudio_exclusive' if exclusive else 'coreaudio') and facts['audio-out-params'] and facts['audio-device'] == device:
                    return
                time.sleep(.08)
            raise MpvError('指定音频设备初始化失败')
        except Exception:
            self.close()
            raise

    def exchange(self, commands, optional=False):
        if not self.process or self.process.poll() is not None or not self.client:
            raise MpvError('mpv 已退出')
        keys = list(range(self.serial+1,self.serial+len(commands)+1))
        self.serial += len(commands)
        return self._exchange(self.client, self.reader, commands, keys, optional)

    @staticmethod
    def _exchange(client, reader, commands, keys, optional):
        client.sendall(b''.join((json.dumps({'command':cmd,'request_id':key})+'\n').encode() for cmd,key in zip(commands,keys)))
        results = {}
        deadline = time.monotonic()+3
        while len(results)<len(commands):
            if time.monotonic()>deadline:
                raise MpvError('mpv IPC timeout')
            line = reader.readline(1024*1024)
            if not line:
                raise MpvError('mpv IPC disconnected')
            message = json.loads(line)
            key = message.get('request_id')
            if key in keys:
                if message.get('error') != 'success' and not optional:
                    raise MpvError(message.get('error','mpv IPC error'))
                results[key] = message.get('data') if message.get('error') == 'success' else None
        return [results[key] for key in keys]

    def read(self, *properties):
        return dict(zip(properties, self.exchange([['get_property',p] for p in properties], optional=True)))

    @staticmethod
    def read_diagnostics(endpoint, *properties):
        if not endpoint:
            raise MpvError('Native diagnostic IPC unavailable')
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(2)
            client.connect(endpoint)
            with client.makefile('rb') as reader:
                values = Mpv._exchange(client, reader, [['get_property', p] for p in properties],
                                       list(range(1, len(properties)+1)), True)
                return dict(zip(properties, values))

    def set(self, name, value):
        self.exchange([['set_property',name,value]])

    def close(self):
        process, self.process = self.process, None
        if self.client:
            try:
                self.client.sendall(b'{"command":["quit"]}\n')
            except OSError:
                pass
            # EOF is also mpv's parent-death signal; no orphan can keep this FD open.
            try:self.client.shutdown(socket.SHUT_RDWR)
            except OSError:pass
            self.reader.close();self.reader=None
            self.client.close();self.client=None
        if process:
            try:process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:process.wait(timeout=2)
                except subprocess.TimeoutExpired:process.kill();process.wait()
        directory, self.diagnostic_directory = self.diagnostic_directory, None
        if directory:
            try:
                directory.cleanup()
            except OSError:
                logging.getLogger(__name__).warning('Native diagnostic IPC cleanup failed')

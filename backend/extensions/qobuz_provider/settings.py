"""Shared connection settings; no downloader task or plugin lifecycle dependency."""
import json
import re
import time
from threading import RLock
from ...library import atomic_json
from .client import Client, parse_app_id, parse_secrets, proxy_url
from ...sources import qobuz_album_id
from .product import display_title

DEFAULTS = dict(app_id='', app_secret='', token='', proxy='', max_retries=5, retry_delay=2)
# Catalog resource from the owner's earlier ja/en comparison.
TEST_ALBUM = 'grl7uuwyhm7eb'
_LOCK = RLock()


def settings(current, params):
    out = dict(current)
    for key in ('app_id','app_secret','token'):
        if key not in params: continue
        value = params[key]
        if not isinstance(value,str) or len(value)>4096 or any(ord(c)<32 for c in value):
            raise ValueError(f'Invalid {key}')
        out[key] = value.strip()
    if out['app_id'] != current['app_id'] and 'app_secret' not in params:
        out['app_secret'] = ''
    if out['app_id'] and not re.fullmatch(r'\d{9}',out['app_id']):
        raise ValueError('App ID 必须为9位数字')
    if 'proxy' in params: out['proxy'] = proxy_url(params['proxy'])
    for key,maximum in (('max_retries',10),('retry_delay',60)):
        if key in params:
            value=params[key]
            if type(value) is not int or not 0 <= value <= maximum: raise ValueError(f'Invalid {key}')
            out[key]=value
    return out


def public_settings(cfg):
    return dict(app_id=cfg['app_id'], has_secret=bool(cfg['app_secret']), has_token=bool(cfg['token']),
                max_retries=cfg['max_retries'], retry_delay=cfg['retry_delay'], proxy=cfg['proxy'])


def require_credentials(cfg, secret=False):
    for key in ('app_id','token',*(['app_secret'] if secret else [])):
        if not cfg[key]: raise ValueError(f'请填写 {key}')


class ConnectionSettings:
    def __init__(self, data_dir):
        self.path = data_dir / 'extensions' / 'qobuz' / 'settings.json'
        self.bundle = None

    def _read(self):
        try:
            stored = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(stored, dict):
                raise ValueError('Invalid settings')
            return settings(DEFAULTS, stored), ''
        except FileNotFoundError:
            return dict(DEFAULTS), ''
        except (OSError, ValueError, TypeError):
            return dict(DEFAULTS), 'Qobuz 配置无法读取，请重新填写并保存'

    def snapshot(self):
        with _LOCK:
            return self._read()[0]

    def get_settings(self, _):
        with _LOCK:
            cfg, error = self._read()
            return dict(public_settings(cfg),error=error)

    def save_settings(self, params):
        with _LOCK:
            cfg=settings(self.snapshot(),params)
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            self.path.parent.chmod(0o700)
            atomic_json(self.path,cfg); self.path.chmod(0o600)
            return public_settings(cfg)

    def discover(self, params):
        field=params.get('field')
        if field not in ('app_id','app_secret'): raise ValueError('无效获取项')
        with _LOCK:
            bundle=self.bundle
            cfg=settings(self.snapshot(),{'proxy':params['proxy']} if 'proxy' in params else {})
        if not bundle or time.monotonic()-bundle[0]>300 or params.get('refresh') is True:
            with Client(cfg) as client: text=client.web_bundle()
            bundle=(time.monotonic(),text)
            with _LOCK: self.bundle=bundle
        app_id=parse_app_id(bundle[1])
        if field=='app_id': return {'app_id':app_id}
        if params.get('app_id')!=app_id:
            raise ValueError('当前 App ID 与 Web Player 不一致，请手动填写配套 Secret')
        return {'app_id':app_id,'candidates':parse_secrets(bundle[1])}

    def test_connection(self, params):
        with _LOCK: cfg=settings(self.snapshot(),params)
        require_credentials(cfg)
        cfg['max_retries']=0
        aid=qobuz_album_id(params.get('album') or TEST_ALBUM)
        with Client(cfg) as client: data,_,context=client.catalog(aid)
        return dict(language=context['x_language_code'],album=display_title(data),app_id=cfg['app_id'])


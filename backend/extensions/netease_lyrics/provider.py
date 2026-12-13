"""Manual NetEase lyrics adapter, ported from the supplied Lyrics Swift project.
No network requests occur during scanning, playback or ordinary local resolution.
"""
import hashlib
import json
import logging
import socket
import ssl
import http.client
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlencode, quote
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError
from backend.library.paths import hidden_media_path
from backend.media.lyrics import parse_lrc, local_identity, lyric_filename, find_exact, matched_file, read_lrc, lyric_offset
from backend.core.text import norm

BASE = 'https://music.163.com'
MAX_LRC = 512 * 1024
TIMESTAMP = re.compile(r'\[(\d+:\d+(?:\.\d+)?|\d+:\d+:\d+)\]')
META = re.compile(r'^\[(song_id|version|ar|ti|al):([^\r\n]*)\]$')

class ProviderError(RuntimeError):
    pass

class SaveConflict(RuntimeError):
    pass


logger = logging.getLogger(__name__)
REQUEST_HEADERS = {
    'Accept': 'application/json, text/plain, */*',
    'User-Agent': 'Mozilla/5.0 (compatible; RESONANCE/0.1.10; manual lyrics client)',
    'Referer': BASE + '/',
}
MAX_RESPONSE = 4 * 1024 * 1024


def provider_failure(endpoint, kind, message, detail='', cause=None):
    # Never log query parameters, proxy credentials, response bodies or lyrics.
    logger.warning('NetEase lyrics %s: %s%s', endpoint, kind,
                   ' (' + detail + ')' if detail else '')
    raise ProviderError(f'网易云歌词：{message}') from cause


def request_json(endpoint, params):
    # Preserve the GET endpoints and parameters of the original Swift client.
    req = Request(BASE + endpoint + '?' + urlencode(params, quote_via=quote),
                  headers=REQUEST_HEADERS)
    try:
        with urlopen(req, timeout=12) as response:
            data = response.read(MAX_RESPONSE + 1)
            content_type = response.headers.get_content_type()
    except HTTPError as exc:
        code = exc.code
        exc.close()
        provider_failure(endpoint, 'HTTP error', f'远端返回 HTTP {code}。', str(code), exc)
    except (URLError, OSError, http.client.HTTPException) as exc:
        reason = exc.reason if isinstance(exc, URLError) else exc
        if isinstance(reason, ssl.SSLCertVerificationError):
            provider_failure(endpoint, 'TLS certificate verification failed',
                             'HTTPS 证书验证失败（SSL_CERTIFICATE_VERIFY_FAILED）。请检查 Python 的 CA 根证书。',
                             str(reason.verify_code), exc)
        if isinstance(reason, ssl.SSLError):
            provider_failure(endpoint, 'TLS handshake failed', 'HTTPS TLS 握手失败。', cause=exc)
        if isinstance(reason, socket.gaierror):
            provider_failure(endpoint, 'DNS resolution failed', 'DNS 解析失败，请检查服务器网络。', cause=exc)
        if isinstance(reason, (TimeoutError, socket.timeout)):
            provider_failure(endpoint, 'timeout', '连接或读取超时（12 秒）。', cause=exc)
        provider_failure(endpoint, 'transport error',
                         f'网络连接失败（{type(reason).__name__}）。',
                         type(reason).__name__, exc)
    if len(data) > MAX_RESPONSE:
        provider_failure(endpoint, 'response too large', '远端响应超过 4 MiB。')
    try:
        result = json.loads(data)
    except (ValueError, UnicodeError) as exc:
        provider_failure(endpoint, 'invalid JSON', '远端未返回有效 JSON，请检查接口或网络代理。',
                         content_type if content_type in ('text/html', 'text/plain', 'application/json') else 'other', exc)
    if not isinstance(result, dict):
        provider_failure(endpoint, 'invalid response', '远端 JSON 响应结构不正确。')
    code = result.get('code')
    if code is not None and code not in (200, '200'):
        # Only expose numeric status, not arbitrary text from the provider.
        detail = str(code) if type(code) is int or (isinstance(code, str) and re.fullmatch(r'-?[0-9]{1,8}', code)) else 'unknown'
        provider_failure(endpoint, 'provider error', f'远端 API 返回错误代码 {detail}。', detail)
    return result


def song_id(value):
    s = str(value)
    if not re.fullmatch(r'[0-9]{1,20}', s) or int(s) <= 0:
        raise ValueError('Invalid song ID')
    return s


def search(keyword):
    if not isinstance(keyword, str) or not keyword.strip() or len(keyword) > 500:
        raise ValueError('请输入有效搜索关键词（最多 500 字符）')
    data = request_json('/api/search/get', {'s': keyword, 'type': 1, 'limit': 30})
    try:
        result = data['result']
        songs = result.get('songs', [])
        if not isinstance(songs, list):
            raise TypeError('Invalid songs')
        return [dict(id=str(s['id']), title=s['name'], artist=(s['artists'][0]['name'] if s['artists'] else 'Unknown Artist'), album=s['album']['name'], duration=s['duration']/1000) for s in songs[:30]]
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ProviderError('在线搜索响应格式不正确。') from exc


def lyric_json(id):
    return request_json('/api/song/lyric', {'tv': -1, 'lv': -1, 'kv': -1, 'id': song_id(id)})


def parse_provider_lyric(text):
    """Mirror Swift parseLyric: first stamp only, remove every stamp; no integer-only timestamps.
    DateFormatter mm:ss.SSS accepts 1–3+ fraction digits, truncates to milliseconds.
    """
    result = []
    for line in text.split('\n'):
        match = TIMESTAMP.search(line)
        if not match:
            continue
        stamp = match[1]
        if stamp.count(':') == 2:
            stamp = '.'.join(stamp.rsplit(':', 1))
        m = re.fullmatch(r'(\d+):(\d+)\.(\d+)', stamp)
        if not m:
            continue
        minute, second = int(m[1]), int(m[2])
        if minute > 59 or second > 59:
            continue
        ms = (minute*60+second)*1000+int(m[3][:3].ljust(3,'0'))
        result.append((ms, TIMESTAMP.sub('', line)))
    return result


def combine(data, id, artist, title, album):
    """Port download() exactly: stable timestamp sort, same seen-set semantics,
    centisecond truncation, remote ID tags and optional contributor tags.
    """
    try:
        lrc, translated = data['lrc'], data['tlyric']
        version, original, translation = lrc['version'], lrc['lyric'], translated['lyric']
        if type(version) is not int or not isinstance(original,str) or not isinstance(translation,str):
            raise TypeError('Invalid lyrics')
    except (KeyError, TypeError) as exc:
        raise ProviderError('此结果没有原脚本所需的 LRC / tlyric / version 数据。') from exc
    seen, lines = set(), []
    for stamp, content in sorted(parse_provider_lyric(original)+parse_provider_lyric(translation), key=lambda item:item[0]):
        content = content.strip()
        if content or stamp not in seen:
            seen.add(stamp)
            lines.append(f'[{stamp//60000:02d}:{stamp//1000%60:02d}.{stamp//10%100:02d}]{content}')
    headers = [f'[ar:{artist}]', f'[ti:{title}]', f'[al:{album}]']
    for field, tag in (('lyricUser','by'),('transUser','trans')):
        user = data.get(field)
        if isinstance(user,dict) and isinstance(user.get('nickname'),str):
            headers.append(f'[{tag}:{user["nickname"]}]')
    headers += [f'[song_id:{song_id(id)}]', f'[version:{version}]']
    return '\n'.join(headers) + '\n' + '\n'.join(lines)


def metadata(text):
    return {m[1]:m[2] for line in text.splitlines() if (m:=META.fullmatch(line))}


def preview(text):
    if not isinstance(text,str) or len(text.encode('utf-8')) > MAX_LRC or not parse_lrc(text):
        raise ValueError('没有可用的同步歌词，或歌词文件过大。')
    return {'mode':'temporary','file':None,'lines':parse_lrc(text),'text':text,'metadata':metadata(text)}


def fetch_preview(result):
    if not isinstance(result,dict): raise ValueError('Invalid search result')
    id = song_id(result.get('id'))
    fields = [result.get(k) for k in ('artist','title','album')]
    if any(not isinstance(v,str) or len(v)>1000 or '\n' in v or '\r' in v for v in fields):
        raise ValueError('Invalid song metadata')
    return preview(combine(lyric_json(id),id,*fields))


def destination(library, id):
    artist,title = local_identity(library,id)
    directory = library.settings.config().get('lyrics',{}).get('directory','')
    name = lyric_filename(artist,title)
    if not directory or hidden_media_path(name):
        return None,name
    root = Path(directory)
    if not root.is_absolute() or not root.is_dir():
        return None,name
    root = root.resolve()
    # Preserve the actual spelling of an existing Unicode/case-equivalent filename.
    hits = [p for p in root.iterdir() if norm(p.name)==norm(name)]
    if len(hits)>1:
        raise ValueError('独立歌词目录中存在多个同名文件，请先手动处理。')
    path = hits[0] if hits else root/name
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError('歌词保存目标不是普通文件。')
    return path,name


def fingerprint(path):
    if not path or not path.exists(): return None
    if path.stat().st_size>2*1024**2: raise ValueError('已有歌词文件过大，拒绝覆盖。')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def context(library,id):
    artist,title = local_identity(library,id)
    path,name = destination(library,id)
    return dict(keyword=f'{artist} - {title}', filename=path.name if path else name,
                directory=str(path.parent) if path else '', existing=fingerprint(path))


def check_update(library,id):
    """Explicit manual check, comparing original lyric version only, as in Swift."""
    mode,path = matched_file(library,id)
    if not path: return {'state':'unavailable','message':'没有匹配的本地歌词。'}
    tags = metadata(read_lrc(path))
    try:
        remote_id = song_id(tags.get('song_id')); old = int(tags['version'])
    except (ValueError,KeyError):
        return {'state':'unavailable','message':'本地歌词缺少 song_id 或 version，无法检测更新。'}
    data = lyric_json(remote_id)
    try:
        new = data['lrc']['version']
        if type(new) is not int: raise TypeError
    except (KeyError,TypeError) as exc:
        raise ProviderError('无法读取远端歌词版本。') from exc
    result = dict(state='current' if new<=old else 'available',old_version=old,new_version=new)
    if new>old:
        # Original checkForLyricsUpdate() passes the local artist/title and literal album.
        artist,title=local_identity(library,id)
        result['preview']=dict(preview(combine(data,remote_id,artist,title,'album')),offset_ms=lyric_offset(library,id))
    return result


def save(library,id,text,expected,expected_directory,expected_filename):
    result=preview(text)
    with library.lock:
        path,name=destination(library,id)
        if not path: raise ValueError('请先在设置中配置存在的独立歌词目录。')
        if str(path.parent)!=expected_directory or path.name!=expected_filename:
            raise SaveConflict('歌词目录或文件名已变化，请重新预览。')
        if fingerprint(path)!=expected:
            raise SaveConflict('目标歌词已变化，请重新预览并确认覆盖。')
        pending=None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.resonance-lrc-',delete=False) as f:
                pending=Path(f.name); f.write(text.encode('utf-8')); f.flush(); os.fsync(f.fileno())
            if expected is None:
                # Atomic no-overwrite publication for new files.
                try: os.link(pending,path)
                except FileExistsError as exc: raise SaveConflict('目标歌词已存在，请重新预览。') from exc
            else:
                if path.is_symlink() or fingerprint(path)!=expected: raise SaveConflict('目标歌词已变化。')
                os.chmod(pending,path.stat().st_mode & 0o777)
                os.replace(pending,path)
        finally:
            if pending: pending.unlink(missing_ok=True)
    result.update(mode='directory',file=path.name,offset_ms=lyric_offset(library,id))
    return result

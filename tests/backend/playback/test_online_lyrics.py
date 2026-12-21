import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.library.service import Library
from backend.media.lyrics import resolve, lyric_filename, save_lyric_offset
from backend.extensions.netease_lyrics import provider as online
from backend.metadata.repository import upsert_track

# Synthetic fixtures; no actual song lyrics or live requests in tests.
DATA = {'lrc':{'version':7,'lyric':'[ar:remote]\n[00:01.239] 原文 \n[00:02:50]次の行\n[00:03.000]\n[00:03.000]\n[00:04.001][00:07.000]multi\n[00:05]ignored\n[00:06.9999]終'},'tlyric':{'lyric':'[00:01.239]译文\n[00:02.500]下一行\n[00:03.000]\n[00:04.001]多时间戳\n[00:06.9999]结束'},'lyricUser':{'nickname':'author'},'transUser':{'nickname':'translator'}}
EXPECTED='[ar:Remote Artist]\n[ti:Remote Title]\n[al:Remote Album]\n[by:author]\n[trans:translator]\n[song_id:42]\n[version:7]\n[00:01.23]原文\n[00:01.23]译文\n[00:02.50]次の行\n[00:02.50]下一行\n[00:03.00]\n[00:04.00]multi\n[00:04.00]多时间戳\n[00:06.99]終\n[00:06.99]结束'

class ConversionTests(unittest.TestCase):
    def test_original_conversion(self):
        self.assertEqual(online.combine(DATA,42,'Remote Artist','Remote Title','Remote Album'),EXPECTED)
        self.assertEqual(online.preview(EXPECTED)['lines'][0],{'time_ms':1230,'text':'原文','translation':'译文'})
    def test_provider_request_shape(self):
        payload={'result':{'songs':[{'id':42,'name':'Remote Title','artists':[{'name':'Remote Artist'},{'name':'Other'}],'album':{'name':'Remote Album'},'duration':123456}]}}
        with patch.object(online,'request_json',return_value=payload) as call:
            item=online.search('A & B - 日本語')[0]
            call.assert_called_once_with('/api/search/get',{'s':'A & B - 日本語','type':1,'limit':30})
        self.assertEqual(item['duration'],123.456);self.assertEqual(item['artist'],'Remote Artist')
        with patch.object(online,'request_json',return_value=DATA) as call:
            self.assertEqual(online.fetch_preview(item)['text'],EXPECTED)
            call.assert_called_once_with('/api/song/lyric',{'tv':-1,'lv':-1,'kv':-1,'id':'42'})
    def test_missing_translation_and_empty_translation(self):
        with self.assertRaises(online.ProviderError):online.combine({'lrc':DATA['lrc']},42,'a','t','b')
        self.assertTrue(online.combine({'lrc':DATA['lrc'],'tlyric':{'lyric':''}},42,'a','t','b').endswith('[00:06.99]終'))
    def test_blank_filter_and_stable_sort(self):
        data={'lrc':{'version':1,'lyric':'[00:01.00]a\n[00:01.00]\n[00:02.00]\n[00:02.00]b\n[00:02.00]'},'tlyric':{'lyric':'[00:01.00]x\n[00:02.00]y'}}
        self.assertTrue(online.combine(data,42,'a','t','b').endswith('[00:01.00]a\n[00:01.00]x\n[00:02.00]\n[00:02.00]b\n[00:02.00]y'))

class SaveTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name);self.music=root/'Music';self.music.mkdir();self.lyrics=root/'Lyrics';self.lyrics.mkdir();self.audio=self.music/'test.flac';self.audio.write_bytes(b'audio fixture unchanged')
        self.lib=Library(root/'data',root/'data/config.json');self.lib.settings.set_config({'libraries':[{'name':'Music','path':str(self.music)}],'lyrics':{'directory':str(self.lyrics),'priority':['directory_lrc','sidecar_lrc','tag','metadata']}})
        with self.lib.database.connect() as c:c.execute('INSERT INTO tracks(id,library_id,rel,title,artist,lyrics_artist,available) VALUES(?,?,?,?,?,?,1)',('track',self.lib.settings.enabled_libraries()[0]['id'],'test.flac','Local:Title','Local / Other','Local/Artist'))
        self.dest=self.lyrics/'Local_Artist - Local_Title.lrc';self.digest=hashlib.sha256(self.audio.read_bytes()).digest()
    def save(self,text=EXPECTED,ctx=None):
        ctx=ctx or online.context(self.lib,'track')
        return online.save(self.lib,'track',text,ctx['existing'],ctx['directory'],ctx['filename'])
    def test_extension_state_and_local_lyrics_independence(self):
        from backend.extensions.netease_lyrics.service import OnlineLyrics
        from backend.extensions.state import ExtensionState
        state = ExtensionState(self.lib.data/'lyrics-extensions.json', {'netease_lyrics': OnlineLyrics}, self.lib)
        def dispatch(action, **params):
            return state.dispatch('netease_lyrics', action, {'trackId':'track', **params})
        ctx = dispatch('online-context')
        with patch.object(online, 'search', return_value=[]) as call:
            self.assertEqual(dispatch('search', keyword='test'), {'items':[]})
            call.assert_called_once_with('test')
        with patch.object(online, 'lyric_json', return_value=DATA):
            result = dispatch('preview', result={'id':'42','artist':'Remote Artist','title':'Remote Title','album':'Remote Album'})
        self.assertEqual(result['text'], EXPECTED)
        self.assertFalse(self.dest.exists())
        dispatch('save', text=EXPECTED, expected=ctx['existing'], directory=ctx['directory'], filename=ctx['filename'])
        local = resolve(self.lib,'track')
        self.assertEqual(local['lines'][0]['translation'], '译文')
        with patch.object(online, 'lyric_json', return_value=DATA):
            self.assertEqual(dispatch('check-update')['state'], 'current')
        state.set_enabled('netease_lyrics', False)
        self.assertEqual(state.available(), [])
        with patch.object(online, 'search') as call:
            for action in ('online-context','search','preview','check-update','save'):
                with self.assertRaises(KeyError): dispatch(action)
            call.assert_not_called()
        self.assertEqual(resolve(self.lib,'track'), local)
        self.assertEqual(self.dest.read_bytes(), EXPECTED.encode())
        save_lyric_offset(self.lib,'track',250)
        self.assertEqual(resolve(self.lib,'track')['offset_ms'],250)
        restarted = ExtensionState(state.path, {'netease_lyrics': OnlineLyrics}, self.lib)
        self.assertEqual(restarted.available(), [])
        state.set_enabled('netease_lyrics', True)
        self.assertEqual(dispatch('online-context')['filename'], ctx['filename'])
        self.assertEqual(hashlib.sha256(self.audio.read_bytes()).digest(),self.digest)

    def test_local_filename_and_bytes(self):
        ctx=online.context(self.lib,'track');self.assertEqual(ctx['keyword'],'Local/Artist - Local:Title');self.assertEqual(ctx['filename'],self.dest.name)
        r=self.save(ctx=ctx);self.assertEqual(self.dest.read_bytes(),EXPECTED.encode());self.assertEqual(r['mode'],'directory');self.assertEqual(resolve(self.lib,'track')['lines'],r['lines']);self.assertEqual(hashlib.sha256(self.audio.read_bytes()).digest(),self.digest)
    def test_track_offset_persists_without_rewriting_lyrics(self):
        original='[offset:100]\n'+EXPECTED
        self.save(original)
        before=self.dest.read_bytes(); raw=resolve(self.lib,'track')
        self.assertEqual(raw['offset_ms'],0)
        self.assertEqual(save_lyric_offset(self.lib,'track',750),{'offset_ms':750})
        self.lib=Library(self.lib.data,self.lib.settings.config_file)
        result=resolve(self.lib,'track')
        self.assertEqual(result['offset_ms'],750);self.assertEqual(result['lines'],raw['lines'])
        self.assertEqual(self.dest.read_bytes(),before)
        self.assertEqual(hashlib.sha256(self.audio.read_bytes()).digest(),self.digest)
        # Existing scan logic replaces track rows; calibration belongs to a separate table.
        with self.lib.database.connect() as c:
            c.execute('INSERT OR REPLACE INTO tracks SELECT * FROM tracks WHERE id=?',('track',))
            c.execute('INSERT INTO tracks(id,library_id,rel,title,artist,lyrics_artist,available) VALUES(?,?,?,?,?,?,1)',('other',self.lib.settings.enabled_libraries()[0]['id'],'other.flac','Local:Title','Local / Other','Local/Artist'))
        (self.music/'other.flac').write_bytes(b'other')
        self.assertEqual(resolve(self.lib,'other')['offset_ms'],0)
        self.assertEqual(resolve(self.lib,'track')['offset_ms'],750)
        self.assertEqual(save_lyric_offset(self.lib,'track',-250),{'offset_ms':-250})
        self.assertEqual(self.save()['offset_ms'],-250)
        self.assertEqual(resolve(self.lib,'track')['offset_ms'],-250)
        save_lyric_offset(self.lib,'track',0)
        self.assertEqual(resolve(self.lib,'track')['offset_ms'],0)
        with self.lib.database.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM lyric_offsets').fetchone()[0],0)

    def test_offset_validation_and_no_matching_file(self):
        for invalid in (True,None,1.5,'250',2**53,-2**53):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                save_lyric_offset(self.lib,'track',invalid)
        with self.assertRaises(KeyError):save_lyric_offset(self.lib,'missing',250)
        save_lyric_offset(self.lib,'track',250)
        self.assertEqual(resolve(self.lib,'track'),{'mode':None,'file':None,'lines':[],'offset_ms':250})
        self.assertFalse(self.dest.exists())

    def test_existing_conflict(self):
        ctx=online.context(self.lib,'track');self.dest.write_text('external edit')
        with self.assertRaises(online.SaveConflict):self.save(ctx=ctx)
        self.assertEqual(self.dest.read_text(),'external edit');ctx=online.context(self.lib,'track');self.save(ctx=ctx);self.assertEqual(self.dest.read_bytes(),EXPECTED.encode())
    def test_symlink_and_config_change(self):
        self.dest.symlink_to(self.audio)
        with self.assertRaises(ValueError):online.context(self.lib,'track')
        self.dest.unlink();ctx=online.context(self.lib,'track');cfg=self.lib.settings.config();cfg['lyrics']['directory']='';self.lib.settings.set_config(cfg)
        with self.assertRaises(ValueError):self.save(ctx=ctx)
        self.assertEqual(hashlib.sha256(self.audio.read_bytes()).digest(),self.digest)
    def test_manual_update(self):
        self.save();old=self.dest.read_bytes()
        with patch.object(online,'lyric_json',return_value=DATA) as call:
            r=online.check_update(self.lib,'track');self.assertEqual(r['state'],'current');call.assert_called_once_with('42')
        newer={**DATA,'lrc':{**DATA['lrc'],'version':8}}
        with patch.object(online,'lyric_json',return_value=newer):
            r=online.check_update(self.lib,'track');self.assertEqual(r['state'],'available');self.assertEqual(r['preview']['metadata']['version'],'8');self.assertEqual(r['preview']['metadata']['al'],'album')
        self.assertEqual(self.dest.read_bytes(),old)
        self.dest.write_text('[00:01.00]local')
        with patch.object(online,'lyric_json') as call:
            self.assertEqual(online.check_update(self.lib,'track')['state'],'unavailable');call.assert_not_called()
    def test_priority_unchanged(self):
        side=self.music/'test.lrc';side.write_text('[00:01.00]sidecar')
        cfg=self.lib.settings.config();cfg['lyrics']['priority']=['sidecar_lrc','directory_lrc','tag','metadata'];self.lib.settings.set_config(cfg);self.save()
        self.assertEqual(resolve(self.lib,'track')['mode'],'sidecar');self.assertEqual(side.read_text(),'[00:01.00]sidecar');self.assertTrue(self.dest.exists())

    def save_metadata_lyrics(self, text):
        with self.lib.database.connect() as c:
            upsert_track(c, 'track', {'meta': {'lyrics': [text]}, 'sources': {'lyrics': 'mora'}})

    def test_metadata_static_lyrics_is_a_priority_source(self):
        self.save_metadata_lyrics('第一行\n第二行')
        result = resolve(self.lib, 'track')
        self.assertEqual(result['mode'], 'metadata')
        self.assertIsNone(result['file'])
        self.assertEqual(result['lines'], [
            {'time_ms': None, 'text': '第一行', 'translation': ''},
            {'time_ms': None, 'text': '第二行', 'translation': ''},
        ])

        cfg = self.lib.settings.config()
        cfg['lyrics']['priority'] = ['sidecar_lrc', 'directory_lrc', 'tag', 'metadata']
        self.lib.settings.set_config(cfg)
        self.assertEqual(resolve(self.lib, 'track')['mode'], 'metadata')

    def test_metadata_lrc_uses_timed_line_contract(self):
        self.save_metadata_lyrics('[00:01.250]第一行\n[00:02.500]第二行')
        self.assertEqual(resolve(self.lib, 'track')['lines'], [
            {'time_ms': 1250, 'text': '第一行', 'translation': ''},
            {'time_ms': 2500, 'text': '第二行', 'translation': ''},
        ])

    def test_flac_embedded_lyrics_support_static_and_lrc_text(self):
        from backend.media import lyrics as lyric_service

        class FakeFlac:
            def __init__(self, value): self.tags = {'LYRICS': [value]}

        cfg = self.lib.settings.config()
        cfg['lyrics']['priority'] = ['tag', 'metadata', 'sidecar_lrc', 'directory_lrc']
        self.lib.settings.set_config(cfg)
        with patch.object(lyric_service, 'FLAC', return_value=FakeFlac('第一行\n第二行')):
            self.assertEqual(resolve(self.lib, 'track')['lines'], [
                {'time_ms': None, 'text': '第一行', 'translation': ''},
                {'time_ms': None, 'text': '第二行', 'translation': ''},
            ])
        with patch.object(lyric_service, 'FLAC', return_value=FakeFlac('[00:01.250]第一行\n[00:02.500]第二行')):
            self.assertEqual(resolve(self.lib, 'track')['lines'], [
                {'time_ms': 1250, 'text': '第一行', 'translation': ''},
                {'time_ms': 2500, 'text': '第二行', 'translation': ''},
            ])

    def test_flac_without_embedded_lyrics_remains_optional(self):
        from backend.media import lyrics as lyric_service

        class EmptyFlac:
            tags = {}

        cfg = self.lib.settings.config()
        cfg['lyrics']['priority'] = ['tag', 'metadata', 'sidecar_lrc', 'directory_lrc']
        self.lib.settings.set_config(cfg)
        with patch.object(lyric_service, 'FLAC', return_value=EmptyFlac()):
            self.assertEqual(resolve(self.lib, 'track')['lines'], [])

    def test_priority_orders_each_lyric_source(self):
        self.save_metadata_lyrics('metadata')
        self.dest.write_text('[00:01.00]directory')
        side = self.music / 'test.lrc'
        side.write_text('[00:01.00]sidecar')
        cfg = self.lib.settings.config()
        for priority, expected in (
                (['metadata', 'sidecar_lrc', 'directory_lrc', 'tag'], 'metadata'),
                (['directory_lrc', 'metadata', 'sidecar_lrc', 'tag'], 'directory'),
                (['sidecar_lrc', 'metadata', 'directory_lrc', 'tag'], 'sidecar')):
            cfg['lyrics']['priority'] = priority
            self.lib.settings.set_config(cfg)
            self.assertEqual(resolve(self.lib, 'track')['mode'], expected)

    def test_priority_contract_rejects_missing_or_duplicate_sources(self):
        cfg = self.lib.settings.config()
        for priority in (['metadata'], ['metadata', 'metadata', 'sidecar_lrc'], ['metadata', 'sidecar_lrc', 'tag']):
            cfg['lyrics']['priority'] = priority
            with self.assertRaises(ValueError):
                self.lib.settings.set_config(cfg)

    def test_metadata_table_is_optional_to_standard_lyrics(self):
        with self.lib.database.connect() as c:
            c.execute('DROP TABLE track_meta')
        self.assertEqual(resolve(self.lib, 'track')['lines'], [])

try:
    from backend.app import create_app
except ModuleNotFoundError:
    create_app=None

@unittest.skipUnless(create_app,'Flask required')
class OnlineLyricsApiTests(unittest.TestCase):
    def test_authenticated_manual_api(self):
        import contextlib,io
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);music=root/'Music';music.mkdir();(music/'track.flac').write_bytes(b'fixture');lyrics=root/'Lyrics';lyrics.mkdir()
            with contextlib.redirect_stdout(io.StringIO()):
                app=create_app({'TESTING':True,'ADMIN_TOKEN':'x'*32,'SECRET_KEY':'s'*64,'SESSION_COOKIE_SECURE':False,'DATA_DIR':str(root/'data'),'CONFIG_FILE':str(root/'data/config.json')})
            self.addCleanup(app.extensions['streaming'].close)
            lib=app.extensions['library'];lib.settings.set_config({'libraries':[{'path':str(music)}],'lyrics':{'directory':str(lyrics)}})
            with lib.database.connect() as c:c.execute('INSERT INTO tracks(id,library_id,rel,title,artist,lyrics_artist,available) VALUES(?,?,?,?,?,?,1)',('track',lib.settings.enabled_libraries()[0]['id'],'track.flac','Title','Artist','Artist'))
            client=app.test_client();h={'Authorization':'Bearer '+'x'*32};path='/api/lyrics/track'
            def dispatch(action, params=None, headers=h):
                return client.post('/api/extensions/dispatch', headers=headers, json={
                    'extension':'netease_lyrics','action':action,'params':{'trackId':'track',**(params or {})}})
            self.assertEqual(dispatch('search',{'keyword':'Artist - Title'},headers={}).status_code,401)
            self.assertIn('netease_lyrics',client.get('/api/extensions',headers=h).json)
            self.assertEqual(client.put(path+'/offset',json={'offset_ms':250}).status_code,401)
            self.assertEqual(client.put(path+'/offset',headers=h,json={'offset_ms':False}).status_code,400)
            self.assertEqual(client.put('/api/lyrics/missing/offset',headers=h,json={'offset_ms':250}).status_code,404)
            self.assertEqual(client.put(path+'/offset',headers=h,json={'offset_ms':-500}).json,{'offset_ms':-500})
            self.assertEqual(client.get(path,headers=h).json['offset_ms'],-500)
            ctx=dispatch('online-context').json['data']
            with patch.object(online,'search',return_value=[]) as search:
                self.assertEqual(dispatch('search',{'keyword':'Artist - Title'}).json,{'ok':True,'data':{'items':[]}})
                search.assert_called_once_with('Artist - Title')
            with patch.object(online,'lyric_json',return_value=DATA):
                result=dispatch('preview',{'result':{'id':'42','artist':'Remote Artist','title':'Remote Title','album':'Remote Album'}})
                self.assertEqual(result.status_code,200);self.assertEqual(result.json['data']['text'],EXPECTED);self.assertEqual(result.json['data']['offset_ms'],-500)
            self.assertFalse(list(lyrics.iterdir()))
            params={'text':EXPECTED,'expected':None,'directory':ctx['directory'],'filename':ctx['filename']}
            r=dispatch('save',params);self.assertEqual(r.status_code,200)
            self.assertEqual(client.get(path,headers=h).json['mode'],'directory');self.assertEqual(r.json['data']['offset_ms'],-500)
            r=dispatch('save',params);self.assertEqual(r.status_code,409);self.assertFalse(r.json['ok'])
            with patch.object(online,'search',side_effect=online.ProviderError('provider unavailable')):
                r=dispatch('search',{'keyword':'Artist - Title'});self.assertEqual(r.status_code,502);self.assertEqual(r.json,{'ok':False,'error':'provider unavailable'})
            with patch.object(online,'lyric_json',return_value=DATA):
                self.assertEqual(dispatch('check-update').json['data']['state'],'current')
            local=client.get(path,headers=h).json
            self.assertTrue(any(line.get('translation') for line in local['lines']))
            toggle='/api/extensions/manage/netease_lyrics'
            self.assertEqual(client.put(toggle,headers=h,json={'enabled':False}).status_code,200)
            self.assertNotIn('netease_lyrics',client.get('/api/extensions',headers=h).json)
            with patch.object(online,'search') as search:
                for action in ('online-context','search','preview','check-update','save'):
                    self.assertEqual(dispatch(action).status_code,404)
                search.assert_not_called()
            self.assertEqual(client.get(path,headers=h).json,local)
            self.assertEqual(client.put(path+'/offset',headers=h,json={'offset_ms':250}).status_code,200)
            self.assertEqual(client.put(toggle,headers=h,json={'enabled':True}).status_code,200)
            self.assertEqual(dispatch('online-context').status_code,200)
            self.assertEqual(client.post(path+'/search',headers=h,json={'keyword':'old'}).status_code,404)

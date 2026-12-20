from listening_fixture import segment
import unittest, tempfile, shutil, subprocess, hashlib, contextlib, io, re
from pathlib import Path
try:
    from backend.app import create_app
except ModuleNotFoundError:
    create_app=None
from mutagen.flac import FLAC

@unittest.skipUnless(create_app and shutil.which('ffmpeg'),'Flask and ffmpeg required')
class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);p=Path(self.tmp.name);music=p/'music';music.mkdir();self.file=music/'test.flac';subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=duration=2:sample_rate=96000','-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',str(self.file)],check=True)
        a=FLAC(self.file);a['title']='Test';a['artist']='Artist';a['album']='Album';a.save()
        self.token='x'*32;output=io.StringIO()
        with contextlib.redirect_stdout(output): self.app=create_app({'TESTING':True,'ADMIN_TOKEN':self.token,'SECRET_KEY':'z'*64,'SESSION_COOKIE_SECURE':False,'DATA_DIR':str(p/'data'),'CONFIG_FILE':str(p/'data/config.json')})
        self.initial=re.search(r'Initial password: (\S+)',output.getvalue())[1];self.addCleanup(self.app.extensions['streaming'].close);self.c=self.app.test_client();self.lib=self.app.extensions['library'];self.lib.settings.set_config({'libraries':[{'name':'Music','path':str(music)}],'lyrics':{}});self.lib.scanner.scan();self.track=self.lib.tracks.tracks()['items'][0];self.h={'X-Resonance-Request':'1'}
    def dispatch(self, extension, action, params, headers=None, client=None):
        return (client or self.c).post('/api/extensions/dispatch',json=dict(extension=extension,action=action,params=params),headers=headers)

    def test_duplicate_finder_dispatch_and_clear(self):
        import time
        h={'Authorization':'Bearer '+self.token};extension='duplicate_audio_finder'
        def call(action,params):
            r=self.dispatch(extension,action,params,headers=h)
            self.assertEqual(r.status_code,200,r.json)
            return r.json['data']
        self.assertIsNone(call('scan.current',{}))
        report=call('scan.start',{'selection':{'albumId':self.track['album_id']},'checks':['identity','streaminfo']})
        deadline=time.monotonic()+5
        while report['state']=='running' and time.monotonic()<deadline:
            time.sleep(.02);report=call('scan.report',{'scanId':report['id'],'kind':'streaminfo'})
        self.assertEqual(report['state'],'complete',report)
        self.assertEqual(report['track_total'],1);self.assertEqual(report['counts']['streaminfo']['groups'],0)
        self.assertIsNone(call('scan.clear',{'scanId':report['id']}))
        self.assertIsNone(call('scan.current',{}))

    def test_waveform_requires_auth_and_keeps_audio_unchanged(self):
        from unittest.mock import patch
        url='/api/waveform/'+self.track['id']; h={'Authorization':'Bearer '+self.token}
        before=hashlib.sha256(self.file.read_bytes()).digest()
        self.assertEqual(self.c.get(url).status_code,401)
        r=self.c.get(url,headers=h);self.assertEqual(r.status_code,200);self.assertTrue(r.json['levels'])
        with patch('backend.media.waveform.extract_levels',side_effect=AssertionError('cache miss')):
            self.assertEqual(self.c.get(url,headers=h).json,r.json)
        self.assertEqual(self.c.get('/api/waveform/unknown',headers=h).status_code,404)
        self.assertEqual(hashlib.sha256(self.file.read_bytes()).digest(),before)

    def test_online_metadata_commit_is_plugin_owned_and_atomic(self):
        from backend.metadata.repository import identifiers_for, get_meta
        from backend.metadata.repository import saved
        h={'Authorization':'Bearer '+self.token}
        aid=self.track['album_id'];tid=self.track['id'];url='/api/albums/'+aid+'/meta'
        payload={'albumId':aid,'meta':{'copyright':'Original'},'sources':{'copyright':'apple'},'links':{'apple':'https://music.apple.com/jp/album/test/123','mora':'https://mora.jp/package/123/CAT/'},'track_changes':[{'id':tid,'meta':{'isrc':['JPABC2512345']},'sources':{'isrc':'apple'}}]}
        commit=lambda value:self.dispatch('online_metadata_manager','metadata.save',value,headers=h)
        self.assertEqual(commit(payload).json['data'],{'meta':payload['meta'],'sources':payload['sources']})
        with self.lib.database.connect() as c:
            before=identifiers_for(c,aid)
            self.assertEqual(before,{'apple':{'id':'123','storefront':'jp'},'mora':{'url':'https://mora.jp/package/123/CAT/'}})
        bad={**payload,'meta':{'copyright':'Invalid'},'links':{'apple':'456','mora':'https://evil.example/package/123/CAT/'}}
        self.assertEqual(commit(bad).status_code,400)
        bad={**payload,'meta':{'copyright':'Invalid'},'links':{'apple':'456'},'track_changes':[{'id':'missing','meta':{},'sources':{}}]}
        self.assertEqual(commit(bad).status_code,400)
        with self.lib.database.connect() as c:
            self.assertEqual(identifiers_for(c,aid),before)
            self.assertEqual(get_meta(c,aid)['meta'],payload['meta'])
            self.assertEqual(saved(c,tid)['sources']['isrc'],'apple')
        self.assertEqual(self.c.put(url,headers=h,json={'meta':{},'sources':{},'links':{'apple':'456'}}).status_code,400)
        self.assertEqual(self.c.get(url+'/identifiers',headers=h).status_code,404)
        self.assertIn(self.c.delete(url+'/identifiers',headers=h,json={}).status_code,(404,405))
        self.assertEqual(self.c.put('/api/extensions/manage/online_metadata_manager',headers=h,json={'enabled':False}).status_code,200)
        self.assertNotEqual(commit(payload).status_code,200)
        self.assertEqual(self.c.put(url,headers=h,json={'meta':{'copyright':'Manual'},'sources':{},'expected_identifiers':before}).status_code,400)
        self.assertEqual(self.c.put(url,headers=h,json={'meta':{'copyright':'Manual'},'sources':{}}).status_code,200)
        with self.lib.database.connect() as c:self.assertEqual(identifiers_for(c,aid),before)

    def test_collection_exchange_routes(self):
        import json
        h={'Authorization':'Bearer '+self.token}
        original=self.lib.playlists.create_playlist('Export test')
        self.lib.playlists.add_items(original['id'],[self.track['id']])
        url=f"/api/collection/export?target=playlist&playlist_id={original['id']}&format=json"
        self.assertEqual(self.c.get(url).status_code,401)
        exported=self.c.get(url,headers=h)
        self.assertEqual(exported.status_code,200)
        document=json.loads(exported.json['text'])
        self.assertEqual(set(document),{'format','name','tracks'})
        self.assertEqual(set(document['tracks'][0]),{'library_id','relative_path','title','artist','album'})
        document['tracks'][0]['library_id']='old-disk'
        document['tracks'][0]['relative_path']='old/path.flac'
        payload=json.dumps(document).encode('utf-8')
        def preview(mode):
            return self.c.post('/api/collection/import/preview',headers=h,data={
                'file':(io.BytesIO(payload),'export.json'),'format':'json','mode':mode})
        self.assertEqual(preview('path').json['entries'][0]['candidates'],[])
        self.assertEqual(preview('metadata').json['entries'][0]['candidates'],[self.track['id']])
        self.assertEqual(len(self.lib.playlists.list()),1)
        write=self.c.post('/api/collection/import',headers=h,json={'target':'new','name':'Restored','track_ids':[self.track['id']]})
        self.assertEqual(write.status_code,200)
        self.assertEqual(write.json['added'],1)
        self.assertEqual(self.lib.playlists.get(write.json['playlist_id'])['items'][0]['id'],self.track['id'])
        self.assertEqual(self.c.post('/api/collection/import',headers=h,json={'target':'favorites','track_ids':[self.track['id']]}).json['added'],1)
        self.assertEqual(self.c.get('/api/collection',headers=h).json['favorites'],[self.track['id']])
        m3u=self.c.get(url.replace('format=json','format=m3u8'),headers=h).json['text']
        self.assertIn(str(self.file),m3u)
        path_preview=self.c.post('/api/collection/import/preview',headers=h,data={
            'file':(io.BytesIO(m3u.encode()),'export.m3u8'),'format':'m3u8','mode':'path'})
        self.assertEqual(path_preview.json['entries'][0]['candidates'],[self.track['id']])

    def test_playlist_batch_remove_route(self):
        h={'Authorization':'Bearer '+self.token}
        pid=self.lib.playlists.create_playlist('Batch')['id']; other=self.lib.playlists.create_playlist('Other')['id']
        for pl in (pid,other): self.lib.playlists.add_items(pl,[self.track['id']])
        item=self.lib.playlists.get(pid)['items'][0]['item_id']; foreign=self.lib.playlists.get(other)['items'][0]['item_id']
        url=f'/api/playlists/{pid}/items'
        self.assertEqual(self.c.delete(url,json={'item_ids':[item]}).status_code,401)
        self.assertEqual(self.c.delete(url,headers=h,json={'item_ids':[item,foreign]}).status_code,400)
        self.assertEqual(len(self.lib.playlists.get(pid)['items']),1)
        result=self.c.delete(url,headers=h,json={'item_ids':[item]})
        self.assertEqual(result.status_code,200);self.assertEqual(result.json['items'],[])
        self.assertEqual(len(self.lib.playlists.get(other)['items']),1);self.assertTrue(self.file.exists())

    def test_global_search_route(self):
        h={'Authorization':'Bearer '+self.token}
        self.assertEqual(self.c.get('/api/search?q=Test').status_code,401)
        overview=self.c.get('/api/search?q=Artist',headers=h)
        self.assertEqual(overview.status_code,200)
        self.assertEqual({k:v['total'] for k,v in overview.json.items()},{'artists':1,'albums':1,'tracks':1})
        page=self.c.get('/api/search?q=Test&type=tracks&limit=1',headers=h)
        self.assertEqual(page.json['items'][0]['id'],self.track['id'])
        self.assertEqual(self.c.get('/api/search?q=Test&type=albums',headers=h).json['total'],0)
        self.assertEqual(self.c.get('/api/search?q=&type=tracks',headers=h).json,{'items':[],'total':0})
        self.assertEqual(self.c.get('/api/search?q=Test&type=invalid',headers=h).status_code,400)

    def test_artist_alias_edit_and_album_summary_routes(self):
        h={'Authorization':'Bearer '+self.token}
        artist=self.lib.artist_queries.facets('artist')[0];path=f"/api/artists/{artist['id']}/aliases"
        self.assertEqual(self.c.put(path,json={'aliases':['Example Alias']}).status_code,401)
        self.assertEqual(self.c.put(path,headers=h,json={'aliases':['Artist']}).status_code,400)
        self.assertEqual(self.c.put(path,headers=h,json={'aliases':['Example Alias']}).json,{'aliases':['Example Alias'],'active':True})
        self.assertEqual(self.c.get(f"/api/artists/{artist['id']}",headers=h).json['artist']['aliases'],['Example Alias'])
        self.lib.favorites.favorite(self.track['id'],True)
        for target in ('artists','albums','tracks','tracks?favorite=1'):
            url='/api/'+target+('&' if '?' in target else '?')+'q=Example+Alias'
            result=self.c.get(url,headers=h);self.assertEqual(result.status_code,200)
            self.assertEqual(len(result.json) if target=='artists' else result.json['total'],1)
        data=self.c.get('/api/tracks',query_string={'album':self.track['album_id'],'limit':1},headers=h).json
        self.assertEqual(data['album_summary']['count'],1)
        self.assertAlmostEqual(data['album_summary']['duration'],2,places=1)
        other=self.file.with_name('other.flac');shutil.copyfile(self.file,other)
        audio=FLAC(other);audio['artist']='sana';audio.save();self.lib.scanner.scan()
        cfg=self.lib.settings.config()
        preview=self.c.put(path,headers=h,json={'aliases':['Example Alias','sana']})
        self.assertEqual(preview.status_code,200);self.assertEqual(preview.json['merge_required'],['sana'])
        self.assertEqual(self.lib.settings.config(),cfg)
        saved=self.c.put(path,headers=h,json={'aliases':['Example Alias','sana'],'confirmed_merges':{'signature':preview.json['merge_plan']['signature']}})
        self.assertEqual(saved.json,{'aliases':['Example Alias','sana'],'active':True})
        self.assertEqual(self.c.get('/api/search?q=sana',headers=h).json['tracks']['total'],2)

    def test_manual_merge_routes(self):
        h={'Authorization':'Bearer '+self.token};old=self.track['id']
        renamed=self.file.with_name('renamed.flac');self.file.rename(renamed);self.lib.scanner.scan()
        new=self.lib.tracks.tracks()['items'][0]['id']
        self.assertEqual(self.c.get('/api/tracks/unavailable').status_code,401)
        self.assertEqual(self.c.get('/api/tracks/unavailable',headers=h).json['items'][0]['id'],old)
        path='/api/tracks/'+old+'/merge';preview=self.c.get(path,query_string={'target':new},headers=h).json
        self.assertEqual(preview['target']['id'],new)
        self.assertEqual(self.c.post(path,json={'target':new,'offsets':[None,None],'signature':preview['signature']},headers=h).status_code,200)
        self.assertEqual(self.c.get('/api/tracks/'+old,headers=h).status_code,404)
        self.assertEqual(self.c.get('/api/tracks/'+new,headers=h).status_code,200)

    def test_album_maintenance_routes_use_unavailable_tracks_and_transfer_album_data(self):
        from backend.library.tracks import repository as tracks_repo
        from backend.metadata import album as album_meta
        from backend.collections.favorites import repository as favorites_repo
        from backend.metadata.read import identifiers_for
        h={'Authorization':'Bearer '+self.token};old='old-album-id';target=self.track['album_id']
        with self.lib.database.connect() as c:
            source=dict(tracks_repo.get(c,self.track['id']))
        source.update(id='old-track-id',album_id=old,available=0,rel='missing.flac',size=4,mtime=0)
        with self.lib.database.connect() as c:
            tracks_repo.upsert(c,source)
            album_meta.put(c,old,{'description':'Saved'},{'description':'custom'},{'mora':{'url':'old'}})
            favorites_repo.insert_album(c,old)
            self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='source_album_moves'").fetchone())
        self.assertEqual(self.c.get('/api/library/maintenance/albums').status_code,401)
        unassigned=dict(source);unassigned.update(id='unassigned-track',album_id=None,rel='unassigned.flac')
        with self.lib.database.connect() as c: tracks_repo.upsert(c,unassigned)
        listing=self.c.get('/api/library/maintenance/albums',headers=h)
        self.assertEqual(listing.status_code,200);self.assertEqual(listing.json['total'],1)
        self.assertEqual(listing.json['counts'],{'all':1,'personal':1,'empty':0})
        self.assertEqual(listing.json['unassigned']['total'],1)
        manual=self.c.get('/api/library/maintenance/albums/search',headers=h,query_string={'q':'Album'})
        self.assertEqual(manual.status_code,200,manual.json)
        self.assertTrue(manual.json['items'][0]['locations'])
        children=self.c.get(f'/api/library/maintenance/albums/{old}/tracks',headers=h)
        self.assertEqual(children.status_code,200);self.assertEqual(children.json['items'][0]['id'],'old-track-id')
        loose=self.c.get('/api/library/maintenance/unassigned-tracks',headers=h)
        self.assertEqual(loose.status_code,200);self.assertEqual(loose.json['items'][0]['id'],'unassigned-track')
        candidates=self.c.get(f'/api/library/maintenance/albums/{old}/targets',headers=h)
        self.assertEqual(candidates.status_code,200,candidates.json)
        self.assertEqual(candidates.json['suggested_target_id'],target)
        self.assertTrue(candidates.json['items'][0]['locations'])
        preview=self.c.post('/api/library/maintenance/albums/preview',headers=h,
            json={'old_id':old,'target_id':target,'mappings':[]})
        self.assertEqual(preview.status_code,200,preview.json);self.assertEqual(preview.json['matched'],1)
        self.assertNotIn('identifier',preview.get_data(as_text=True))
        result=self.c.post('/api/library/maintenance/albums/transfer',headers=h,json={
            'old_id':old,'target_id':target,'signature':preview.json['signature'],
            'mappings':[],'choices':{},'metadata_choice':None})
        self.assertEqual(result.status_code,200,result.json)
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM tracks WHERE album_id=?",(old,)).fetchone()[0],0)
            self.assertEqual(album_meta.snapshot(c,target)['meta'],{'description':'Saved'})
            self.assertEqual(identifiers_for(c,target),{'mora':{'url':'old'}})
            self.assertIsNotNone(favorites_repo.album_favorite(c,target))

    def test_unavailable_cleanup_routes(self):
        h={'Authorization':'Bearer '+self.token};id=self.track['id'];path='/api/tracks/unavailable/remove'
        self.lib.favorites.favorite(id,True);self.file.unlink();self.lib.scanner.scan()
        self.assertEqual(self.c.post(path+'/preview',json={'ids':None}).status_code,401)
        self.assertEqual(self.c.get('/api/tracks/unavailable?personal=personal',headers=h).json['total'],1)
        plan=self.c.post(path+'/preview',json={'ids':None},headers=h).json
        self.assertEqual(plan['ids'],[id]);self.assertEqual(plan['personal'],1)
        self.assertEqual(self.c.post(path,json={'ids':plan['ids'],'safe_only':True,'personal':0},headers=h).status_code,400)
        self.assertEqual(self.c.post(path,json={'ids':plan['ids'],'safe_only':True,'personal':1,'signature':plan['signature']},headers=h).json,{'removed':1,'albums_removed':0})
        self.assertEqual(self.c.get('/api/tracks/'+id,headers=h).status_code,404)
        self.assertEqual(self.lib.collections.state()['favorites'],[])

    def test_sse_auth_capacity_snapshot_and_completion(self):
        import json
        from unittest.mock import patch
        self.assertEqual(self.c.get('/api/events').status_code,401)
        h={'Authorization':'Bearer '+self.token}
        clients=[]
        try:
            for _ in range(4):
                response=self.app.test_client().get('/api/events',headers=h,buffered=False)
                clients.append(response)
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.mimetype,'text/event-stream')
                frame=next(iter(response.response)).decode()
                self.assertTrue(frame.startswith('event: snapshot\n'))
                self.assertFalse(json.loads(frame.split('data: ',1)[1])['scan.state']['running'])
            self.assertEqual(self.c.get('/api/events',headers=h,buffered=False).status_code,503)
            # A full event channel must not block ordinary REST/audio requests.
            self.assertEqual(self.c.get('/api/stats',headers=h).status_code,200)
            self.assertEqual(self.c.get('/api/stream/'+self.track['id'],headers={**h,'Range':'bytes=0-15'}).status_code,206)
            clients.pop().close()
            resumed=self.app.test_client().get('/api/events',headers=h,buffered=False);clients.append(resumed)
            iterator=iter(resumed.response);next(iterator)
            response=self.c.post('/api/scan',headers=h,json={});self.assertEqual(response.status_code,202)
            chunks=[]
            for _ in range(5):
                chunks.append(next(iterator).decode())
                if 'event: library.changed' in chunks[-1]:break
            self.assertIn('event: library.changed',''.join(chunks));self.assertFalse(self.lib.scanner.scan_status()['running'])
        finally:
            for response in clients: response.close()
        self.c.post('/api/login',json={'username':'admin','password':self.initial},headers=self.h)
        self.assertEqual(self.c.get('/api/events').status_code,403)
        self.c.post('/api/password',json={'current_password':self.initial,'new_password':'new-password-123'},headers=self.h)
        stream=self.c.get('/api/events',buffered=False)
        iterator=iter(stream.response);next(iterator)
        try:
            self.c.post('/api/password',json={'current_password':'new-password-123','new_password':'new-password-456'},headers=self.h)
            self.lib.events.publish(**{'scan.state':self.lib.scanner.scan_status()})
            self.assertEqual(list(iterator),[])
        finally:stream.close()

    def test_scan_scope_api(self):
        import time
        h={'Authorization':'Bearer '+self.token};root=self.track['library_id']
        for body,status in [({'root':root},400),({'folder':'x'},400),({'library_id':'unknown'},404),({'library_id':root,'folder':'../outside'},400),({'library_id':root,'folder':'missing'},404)]:
            self.assertEqual(self.c.post('/api/scan',headers=h,json=body).status_code,status)
        response=self.c.post('/api/scan',headers=h,json={'library_id':root,'force':False})
        self.assertEqual(response.status_code,202)
        deadline=time.monotonic()+5
        while self.lib.scanner.scan_status()['running'] and time.monotonic()<deadline:time.sleep(.01)
        self.assertFalse(self.lib.scanner.scan_status()['running']);self.assertEqual(self.lib.scanner.scan_status()['processed'],1)

    def test_library_read_and_scan_parameter_contracts(self):
        h={'Authorization':'Bearer '+self.token};library_id=self.track['library_id']
        url='/api/folders/'+library_id
        self.assertEqual(self.c.get(url,headers=h,query_string={'path':'','q':'test'}).status_code,200)
        self.assertEqual(self.c.get(url,headers=h,query_string={'rel':''}).status_code,400)
        result=self.c.get('/api/tracks',headers=h,query_string={'library_id':library_id,'limit':'1','offset':'0','favorite':'0'})
        self.assertEqual(result.status_code,200);self.assertEqual(result.json['total'],1)
        self.assertEqual(self.c.get('/api/tracks',headers=h,query_string={'root':library_id}).status_code,400)
        for params in ({'force':1},{'library_id':None},{'library_ids':None},{'folder':None},{'library_ids':'bad'},{'root':library_id}):
            self.assertEqual(self.c.post('/api/scan',headers=h,json=params).status_code,400)
            self.assertFalse(self.lib.lock.locked())

    def test_qobuz_extension_dispatch_and_enable(self):
        h={'Authorization':'Bearer '+self.token};plugin='qobuz_downloader'
        result=self.dispatch(plugin,'settings.get',{},h)
        self.assertEqual(result.status_code,200);self.assertFalse(result.json['data']['has_token'])
        cfg={'app_id':'798273057','app_secret':'fixture-secret','token':'fixture-token'}
        result=self.dispatch(plugin,'settings.save',cfg,h)
        self.assertEqual(result.status_code,200);self.assertTrue(result.json['data']['has_token']);self.assertNotIn('token',result.json['data'])
        self.assertEqual(self.c.put('/api/extensions/manage/'+plugin,headers=h,json={'enabled':False}).status_code,200)
        self.assertEqual(self.dispatch(plugin,'settings.get',{},h).status_code,404)
        self.assertEqual(self.c.put('/api/extensions/manage/'+plugin,headers=h,json={'enabled':True}).status_code,200)
        self.assertTrue(self.dispatch(plugin,'settings.get',{},h).json['data']['has_secret'])
        self.assertEqual(self.c.get('/api/stats',headers=h).json['libraries'],self.lib.settings.enabled_libraries())
        root=self.lib.settings.enabled_libraries()[0]['id']
        self.assertEqual(self.c.get('/api/folders/'+root,headers=h).status_code,200)
        self.assertEqual(self.dispatch(plugin,'library.list',{},h).status_code,404)
        self.assertEqual(self.dispatch(plugin,'library.folders',{'library_id':root},h).status_code,404)

    def test_extensions_demo(self):
        from unittest.mock import patch
        h={'Authorization':'Bearer '+self.token}; params={'trackId':self.track['id']}
        original=self.file.read_bytes()
        self.assertEqual(self.c.get('/api/extensions').status_code,401)
        self.assertEqual(self.dispatch('demo','track.info',params).status_code,401)
        self.c.post('/api/login',json={'username':'admin','password':self.initial},headers=self.h)
        self.assertEqual(self.dispatch('demo','track.info',params,self.h).status_code,403)
        self.assertEqual(self.c.get('/api/extensions',headers=h).json,['demo','audio_integrity','duplicate_audio_finder','mora_tag_validator','apple_artist_artwork','qobuz_downloader','album_organizer','online_metadata_manager','netease_lyrics','flac_manager','audio_visualizer','spectrogram'])
        with patch.object(self.lib.tracks,'track',wraps=self.lib.tracks.track) as track:
            result=self.dispatch('demo','track.info',params,h)
            self.assertEqual(result.status_code,200); track.assert_called_once_with(self.track['id'])
        self.assertEqual(result.json,{'ok':True,'data':self.lib.tracks.track(self.track['id'])})
        self.assertNotIn('tags',result.json['data'])
        for extension,action,args in [('demo','track.info',{'trackId':'missing'}),('missing','track.info',params),('demo','close',{})]:
            result=self.dispatch(extension,action,args,h);self.assertEqual(result.status_code,404);self.assertFalse(result.json['ok'])
        roots=self.dispatch('demo','library.list',{},h).json['data'];self.assertEqual(roots,self.lib.settings.enabled_libraries())
        self.assertEqual(self.dispatch('demo','library.folders',{'library_id':roots[0]['id']},h).json['data'],[])
        self.assertEqual(self.file.read_bytes(),original)
        self.c.post('/api/password',json={'current_password':self.initial,'new_password':'new-password-123'},headers=self.h)
        self.assertEqual(self.dispatch('demo','track.info',params).status_code,403)
        self.assertEqual(self.dispatch('demo','track.info',params,self.h).json['data']['id'],self.track['id'])
        self.c.post('/api/logout',json={},headers=self.h)
        self.assertEqual(self.dispatch('demo','track.info',params,self.h).status_code,401)

    def test_apple_artwork_dispatch(self):
        from unittest.mock import patch
        from PIL import Image
        h={'Authorization':'Bearer '+self.token};plugin='apple_artist_artwork'
        artist=self.lib.artist_queries.facets('artist')[0]['id'];target='https://music.apple.com/jp/artist/test/123'
        meta={'data':[{'id':'123','type':'artists','attributes':{'name':'Test','url':target,'artwork':{'url':'https://is1.mzstatic.com/image/thumb/a/{w}x{h}bb.jpg','width':12,'height':8}}}]}
        params={'artistId':artist,'url':target};raw=io.BytesIO();Image.new('RGB',(12,8),'red').save(raw,'PNG')
        self.assertEqual(self.dispatch(plugin,'artist.preview',params).status_code,401)
        with patch('backend.extensions.apple_artist_artwork.service.AppleArtistArtwork.catalog',return_value=meta):
            result=self.dispatch(plugin,'artist.preview',params,h)
        self.assertEqual(result.status_code,200);handle=result.json['data']['previewId'];self.assertTrue(handle)
        with patch('backend.extensions.apple_artist_artwork.service.fetch',return_value=(raw.getvalue(),'')):
            self.assertEqual(self.dispatch(plugin,'artist.apply',{'artistId':artist,'previewId':handle},h).status_code,200)
        self.assertEqual(self.c.get(f'/api/artists/{artist}/avatar',headers=h).data,raw.getvalue())
        self.assertEqual(self.c.put('/api/extensions/manage/'+plugin,headers=h,json={'enabled':False}).status_code,200)
        result=self.dispatch(plugin,'artist.preview',params,h);self.assertEqual(result.status_code,404);self.assertFalse(result.json['ok'])
        self.assertEqual(self.c.get(f'/api/artists/{artist}/avatar',headers=h).data,raw.getvalue())
        self.assertEqual(self.c.put('/api/extensions/manage/'+plugin,headers=h,json={'enabled':True}).status_code,200)
        self.assertIn(plugin,self.c.get('/api/extensions',headers=h).json)

    def scan_report(self, plugin, h):
        import time
        selection={'albumId':self.track['album_id']}
        self.assertEqual(self.dispatch(plugin,'scan.start',selection).status_code,401)
        self.assertEqual(self.dispatch(plugin,'scan.start',{},h).status_code,400)
        result=self.dispatch(plugin,'scan.start',selection,h);self.assertEqual(result.status_code,200)
        params={'scanId':result.json['data']['id'],'filter':'all'};deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            report=self.dispatch(plugin,'scan.report',params,h).json['data']
            if report['state']!='running': break
            time.sleep(.03)
        self.assertEqual(report['state'],'complete')
        for q,count in [('TEST',1),('missing',0)]:
            self.assertEqual(self.dispatch(plugin,'scan.report',{**params,'q':q},h).json['data']['result_total'],count)
        self.assertEqual(self.dispatch(plugin,'scan.report',params).status_code,401)
        self.assertEqual(self.dispatch(plugin,'scan.cancel',params,h).status_code,200)
        return report,params

    @unittest.skipUnless(shutil.which('flac'),'flac required')
    def test_integrity_extension_scan(self):
        original=self.file.read_bytes();h={'Authorization':'Bearer '+self.token}
        report,_=self.scan_report('audio_integrity',h)
        self.assertEqual(report['counts']['passed'],1);self.assertEqual(report['items'][0]['id'],self.track['id'])
        self.assertEqual(self.file.read_bytes(),original)

    def test_mora_extension_scan_skips_non_mora(self):
        original=self.file.read_bytes();h={'Authorization':'Bearer '+self.token}
        report,params=self.scan_report('mora_tag_validator',h)
        self.assertEqual(report['counts']['skipped'],1)
        self.assertEqual(self.dispatch('mora_tag_validator','scan.report',{**params,'filter':'problems','q':'TEST'},h).json['data']['result_total'],0)
        self.assertEqual(self.dispatch('audio_integrity','scan.report',params,h).status_code,404)
        self.assertEqual(self.file.read_bytes(),original)

    def test_mora_structure_validation_dispatch(self):
        h={'Authorization':'Bearer '+self.token};id=self.track['id']
        snap=self.dispatch('flac_manager','inspect',{'id':id},h).json['data']
        self.assertNotIn('mora',snap);params={'trackId':id,'token':snap['token']}
        self.assertEqual(self.dispatch('mora_tag_validator','structure.validate',params).status_code,401)
        self.assertEqual(self.dispatch('mora_tag_validator','structure.validate',params,h).json['data'],{'applicable':False})
        self.assertEqual(self.c.put('/api/extensions/manage/mora_tag_validator',headers=h,json={'enabled':False}).status_code,200)
        self.assertEqual(self.dispatch('mora_tag_validator','structure.validate',params,h).status_code,404)
        self.assertEqual(self.dispatch('flac_manager','inspect',{'id':id},h).json['data'],snap)
        self.assertEqual(self.c.put('/api/extensions/manage/mora_tag_validator',headers=h,json={'enabled':True}).status_code,200)
        self.assertEqual(self.dispatch('mora_tag_validator','structure.validate',params,h).json['data'],{'applicable':False})
        self.assertEqual(self.c.put('/api/extensions/manage/flac_manager',headers=h,json={'enabled':False}).status_code,200)
        self.assertEqual(self.dispatch('flac_manager','inspect',{'id':id},h).status_code,404)
        self.assertEqual(self.dispatch('mora_tag_validator','structure.validate',params,h).json['data'],{'applicable':False})

    def test_extension_registration_can_be_removed(self):
        from unittest.mock import patch
        from backend.extensions.registry import discover_extensions
        with patch('backend.extensions.registry.discover_extensions',return_value={}): app=create_app(dict(self.app.config))
        self.addCleanup(app.extensions['streaming'].close)
        client=app.test_client();h={'Authorization':'Bearer '+self.token}
        self.assertEqual(client.get('/api/extensions',headers=h).json,[])
        self.assertEqual(self.dispatch('demo','track.info',{'trackId':self.track['id']},h,client).status_code,404)

    def test_extension_management_persistence_and_registration(self):
        from unittest.mock import patch
        from backend.extensions.registry import discover_extensions
        h={'Authorization':'Bearer '+self.token};url='/api/extensions/manage';params={'trackId':self.track['id']}
        config=self.lib.settings.config()
        self.assertEqual(self.c.get(url).status_code,401)
        self.assertEqual(self.c.put(url+'/demo',json={'enabled':False}).status_code,401)
        self.assertEqual(len(self.c.get(url,headers=h).json),len(discover_extensions()))
        self.assertEqual(self.c.put(url+'/unknown',headers=h,json={'enabled':False}).status_code,404)
        self.assertEqual(self.c.put(url+'/demo',headers=h,json={'enabled':'false'}).status_code,400)
        self.assertEqual(self.c.put(url+'/demo',headers=h,json={'enabled':False}).json[0],{'id':'demo','enabled':False,'state':'disabled'})
        self.assertNotIn('demo',self.c.get('/api/extensions',headers=h).json)
        self.assertEqual(self.dispatch('demo','track.info',params,h).status_code,404)
        self.assertEqual(self.lib.settings.config(),config)
        calls=[];factories=discover_extensions();factory=factories['demo']
        def tracked_factory(library):
            calls.append(library)
            return factory(library)
        with patch('backend.extensions.registry.discover_extensions',return_value={**factories,'demo':tracked_factory}): app=create_app(dict(self.app.config))
        self.assertEqual(calls,[])
        self.addCleanup(app.extensions['streaming'].close);c=app.test_client()
        self.assertFalse(any(b.startswith('extension_') for b in app.blueprints))
        self.assertEqual(self.dispatch('demo','track.info',params,h,c).status_code,404)
        self.assertEqual(c.get(url,headers=h).json[0],{'id':'demo','enabled':False,'state':'disabled'})
        self.assertEqual(c.put(url+'/demo',headers=h,json={'enabled':True}).json[0],{'id':'demo','enabled':True,'state':'enabled'})
        self.assertEqual(len(calls),1)
        self.assertEqual(self.dispatch('demo','track.info',params,h,c).status_code,200)
        self.assertEqual(self.c.get('/api/extensions/demo/tracks/'+self.track['id'],headers=h).status_code,404)
        self.assertEqual(self.c.post('/api/extensions/audio_integrity/scans',headers=h,json={}).status_code,404)

    def test_auth_range_and_original_bytes(self):
        path='/api/stream/'+self.track['id'];self.assertEqual(self.c.get(path).status_code,401);self.assertEqual(self.c.post('/api/login',json={'token':self.token},headers=self.h).status_code,401);self.assertEqual(self.c.post('/api/login',json={'username':'admin','password':self.initial},headers=self.h).status_code,200);self.assertTrue(self.c.get('/api/session').json['must_change_password']);self.assertEqual(self.c.get(path).status_code,403);self.assertEqual(self.c.post('/api/password',json={'current_password':self.initial,'new_password':'new-password-123'}).status_code,403);self.assertEqual(self.c.post('/api/password',json={'current_password':self.initial,'new_password':'new-password-123'},headers=self.h).status_code,200);self.assertFalse(self.c.get('/api/session').json['must_change_password']);r=self.c.get(path,headers={'Range':'bytes=0-99'});self.assertEqual(r.status_code,206);self.assertEqual(r.data,self.file.read_bytes()[:100]);self.assertEqual(r.headers['Content-Type'],'audio/flac');r.close();r=self.c.get(path);self.assertEqual(hashlib.sha256(r.data).hexdigest(),hashlib.sha256(self.file.read_bytes()).hexdigest());r.close()
        self.assertEqual(self.c.post('/api/playlists',json={'name':'Test'}).status_code,403);r=self.c.post('/api/playlists',json={'name':'Test'},headers=self.h);self.assertEqual(r.status_code,201);self.assertEqual(self.c.post('/api/playlists/'+str(r.json['id'])+'/items',json={'track_ids':[self.track['id']]},headers=self.h).status_code,200)
        self.assertEqual(self.c.post('/api/logout',json={},headers=self.h).status_code,200);self.assertEqual(self.c.get(path).status_code,401);self.assertEqual(self.c.get(path,headers={'Authorization':'Bearer '+self.token,'Range':'bytes=0-9'}).status_code,206)
    def test_original_attachment_download(self):
        url='/api/download/'+self.track['id']
        self.assertEqual(self.c.get(url).status_code,401)
        self.c.post('/api/login',json={'username':'admin','password':self.initial},headers=self.h)
        self.assertEqual(self.c.get(url).status_code,403)
        self.c.post('/api/password',json={'current_password':self.initial,'new_password':'new-password-123'},headers=self.h)
        original=self.file.read_bytes()
        with self.c.get(url) as r:
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.data,original)
            self.assertIn('attachment;',r.headers['Content-Disposition'])
            self.assertIn('test.flac',r.headers['Content-Disposition'])
        with self.c.get(url,headers={'Range':'bytes=10-99'}) as r:
            self.assertEqual(r.status_code,206)
            self.assertEqual(r.data,original[10:100])
        self.assertEqual(self.c.get('/api/download/missing').status_code,404)
        with self.lib.database.connect() as c: c.execute('UPDATE tracks SET available=0 WHERE id=?',(self.track['id'],))
        self.assertEqual(self.c.get(url).status_code,404)
        self.assertEqual(self.file.read_bytes(),original)

    def test_track_artist_cover(self):
        from PIL import Image
        url='/api/tracks/'+self.track['id']+'/artist-cover'
        h={'Authorization':'Bearer '+self.token}
        self.assertEqual(self.c.get(url).status_code,401)
        self.assertEqual(self.c.get(url,headers=h).json,{'cover':None})
        artist=self.lib.artist_queries.facets('artist')[0]['id']
        raw=io.BytesIO();Image.new('RGB',(16,16),'red').save(raw,'PNG')
        self.lib.artist_artwork.replace(artist,raw.getvalue(),'avatar.png')
        self.assertEqual(self.c.get(url,headers=h).json,{'cover':'artist-'+hashlib.sha256(raw.getvalue()).hexdigest()})
        self.lib.artist_artwork.delete(artist)
        self.assertEqual(self.c.get(url,headers=h).json,{'cover':None})

    def test_artist_avatar_upload_and_delete(self):
        from PIL import Image
        import os
        raw=io.BytesIO(); Image.frombytes('RGB',(900,900),os.urandom(900*900*3)).save(raw,'PNG'); image=raw.getvalue()
        self.assertGreater(len(image),1024*1024)  # Per-route upload limit, not the normal JSON limit.
        url=f"/api/artists/{self.lib.artist_queries.facets('artist')[0]['id']}/avatar"; h={'Authorization':'Bearer '+self.token}
        self.assertEqual(self.c.post(url,data={'image':(io.BytesIO(image),'a.png')}).status_code,401)
        original=self.file.read_bytes(); previous=self.c.get('/api/artists',headers=h).json[0]['cover']
        self.assertEqual(self.c.post(url,data={'image':(io.BytesIO(image),'a.png')},headers=h).status_code,200)
        row=self.c.get('/api/artists',headers=h).json[0];self.assertTrue(row['custom_avatar'])
        self.assertEqual(self.c.post(url,data={'image':(io.BytesIO(b'invalid'),'bad.png')},headers=h).status_code,400)
        self.assertEqual(self.c.get('/api/artists',headers=h).json[0]['cover'],row['cover'])
        with self.c.get('/api/artwork/'+row['cover'],headers=h) as response:
            self.assertEqual(response.status_code,200)
            with Image.open(io.BytesIO(response.data)) as im: self.assertEqual(im.size,(640,640))
        with self.c.get(url,headers=h) as response:
            self.assertEqual(response.data,image);self.assertIn('attachment',response.headers['Content-Disposition'])
        self.assertEqual(self.c.delete(url,headers=h).status_code,200)
        self.assertEqual(self.c.get('/api/artwork/'+row['cover'],headers=h).status_code,404)
        self.assertEqual(self.c.get(url,headers=h).status_code,404)
        self.assertEqual(self.c.get('/api/artists',headers=h).json[0]['cover'],previous)
        self.assertEqual(self.file.read_bytes(),original)

    def test_artist_pin_roundtrip(self):
        url=f"/api/artists/{self.lib.artist_queries.facets('artist')[0]['id']}/pin"; h={'Authorization':'Bearer '+self.token}
        payload={'pinned':True}
        self.assertEqual(self.c.put(url,json=payload).status_code,401)
        self.assertEqual(self.c.put(url,json=payload,headers=h).status_code,200)
        self.assertTrue(self.c.get('/api/artists',headers=h).json[0]['pinned'])
        self.assertEqual(self.c.put(url,json={**payload,'pinned':'false'},headers=h).status_code,400)
        self.assertEqual(self.c.put('/api/artists/999999/pin',json=payload,headers=h).status_code,404)
        self.assertEqual(self.c.put(url,json={**payload,'pinned':False},headers=h).json,{'pinned':False})
        self.assertFalse(self.c.get('/api/artists',headers=h).json[0]['pinned'])

    def test_artist_identity_rules_and_filter(self):
        h={'Authorization':'Bearer '+self.token}
        row=self.c.get('/api/artists',headers=h).json[0]
        cfg=self.c.get('/api/settings',headers=h).json
        cfg['artist_rules']={'aliases':{'Artist':'Display'},'separators':[],'protected_names':[]}
        preview=self.c.put('/api/settings',headers=h,json=cfg).json
        cfg['artist_merge']={'signature':preview['merge_plan']['signature']}
        self.assertEqual(self.c.put('/api/settings',headers=h,json=cfg).status_code,200)
        result=self.c.get('/api/artists',headers=h).json[0]
        self.assertEqual(result['name'],'Display');self.assertNotEqual(result['id'],row['id'])
        page=self.c.get('/api/tracks?artist_id='+str(result['id']),headers=h).json
        self.assertEqual(page['artist_name'],'Display');self.assertEqual(page['total'],1)
        self.assertEqual(page['items'][0]['artist'],'Artist')
        self.assertEqual(self.c.put('/api/artist-pin',headers=h,json={'artist':'Artist','pinned':True}).status_code,404)
        self.assertEqual(self.c.get('/api/artist-avatar?artist=Artist',headers=h).status_code,404)

    def test_artist_detail_route_and_large_photo(self):
        h={'Authorization':'Bearer '+self.token}
        artist=self.lib.artist_queries.facets('artist')[0]
        url='/api/artists/'+str(artist['id'])
        self.assertEqual(self.c.get(url).status_code,401)
        detail=self.c.get(url,headers=h).json
        self.assertEqual(detail['artist']['id'],artist['id'])
        self.assertEqual(len(detail['primary']),1)
        self.assertEqual(detail['appearances'],[])
        self.assertEqual(self.c.get('/api/artists?scope=all',headers=h).json[0]['id'],artist['id'])
        self.assertEqual(self.c.get('/api/artists?scope=invalid',headers=h).status_code,400)
        self.assertEqual(self.c.get('/api/artists/999999',headers=h).status_code,404)
        raw=io.BytesIO();Image.new('RGB',(1000,800),'blue').save(raw,'PNG')
        self.lib.artist_artwork.replace(artist['id'],raw.getvalue(),'test.png')
        photo=self.c.get(url,headers=h).json['artist']['photo']
        response=self.c.get('/api/artwork/'+photo,headers=h)
        self.assertEqual(response.status_code,200)
        with Image.open(io.BytesIO(response.data)) as image:self.assertEqual(image.size,(1000,800))
        self.assertEqual(self.c.get(url+'/avatar',headers=h).data,raw.getvalue())
        payload=dict(mode='avatar',x=25,y=15,blur=12,photo=photo)
        self.assertEqual(self.c.put(url+'/presentation',json=payload).status_code,401)
        self.assertEqual(self.c.put(url+'/presentation',headers=h,json=payload).status_code,200)
        self.assertEqual(self.c.get(url,headers=h).json['artist']['presentation'],dict(mode='avatar',x=25,y=15,blur=12))
        self.assertEqual(self.c.put(url+'/presentation',headers=h,json=dict(payload,y=101)).status_code,400)

    def test_related_route(self):
        url='/api/tracks/'+self.track['id']+'/related'
        self.assertEqual(self.c.get(url).status_code,401)
        h={'Authorization':'Bearer '+self.token}
        self.assertEqual(self.c.get(url,headers=h).json,[])
        with self.lib.database.connect() as c:
            c.execute("INSERT INTO tracks(id,library_id,rel,artist,title,album,album_id,available) VALUES('other','r','other.flac','Artist','Test','Other','other-album',1)")
        self.assertEqual([x['id'] for x in self.c.get(url,headers=h).json],['other'])
        self.assertEqual(self.c.get('/api/tracks/missing/related',headers=h).status_code,404)

    def test_transcoded_range_and_cache(self):
        import time
        h={'Authorization':'Bearer '+self.token};tid=self.track['id'];payload={'track_id':tid,'quality':'aac256'}
        self.assertEqual(self.c.post('/api/stream/prepare',json=payload).status_code,401)
        r=self.c.post('/api/stream/prepare',json=payload,headers=h);self.assertEqual(r.status_code,200);d=r.json
        for _ in range(300):
            if d['state'] not in ('queued','running'):break
            time.sleep(.05);d=self.c.get('/api/stream/status/'+d['key']+'?lease=1',headers=h).json
        self.assertEqual(d['state'],'ready',d);self.assertEqual(d['stream']['codec'],'AAC');self.assertEqual(self.c.get(d['url']).status_code,401)
        r=self.c.get(d['url'],headers={**h,'Range':'bytes=0-99'});self.assertEqual(r.status_code,206);self.assertEqual(len(r.data),100);self.assertEqual(r.headers['Content-Type'],'audio/mp4');r.close()
        r=self.c.get(d['url'],headers=h);self.assertEqual(len(r.data),d['stream']['size']);r.close()
        self.assertTrue(self.c.post('/api/stream/prepare',json=payload,headers=h).json['cache_hit'])
        self.assertEqual(self.c.delete('/api/cache/audio',headers=h).json['files'],1)
    def test_playlist_duplicate_conflict(self):
        h={'Authorization':'Bearer '+self.token};t=self.track['id']
        pl=self.c.post('/api/playlists',json={'name':'Duplicates'},headers=h).json
        url='/api/playlists/'+str(pl['id'])+'/items'
        self.assertEqual(self.c.post(url,json={'track_ids':[t]},headers=h).status_code,200)
        r=self.c.post(url,json={'track_ids':[t]},headers=h)
        self.assertEqual(r.status_code,409);self.assertEqual(r.json['code'],'duplicate_playlist_track')
        self.assertEqual(len(self.c.get('/api/playlists/'+str(pl['id']),headers=h).json['items']),1)
    def test_collections_api(self):
        import uuid
        h={'Authorization':'Bearer '+self.token};id=self.track['id']
        self.assertEqual(self.c.get('/api/collection').status_code,401)
        self.assertEqual(self.c.put('/api/favorites/'+id,json={'favorite':True},headers=h).status_code,200)
        self.assertEqual(self.c.get('/api/tracks?favorite=1',headers=h).json['total'],1)
        payload={'track_id':id,'session_id':str(uuid.uuid4()),'segments':[segment(2)]}
        self.assertEqual(self.c.post('/api/play-events',json=payload,headers=h).json['count'],0)
        payload['segments']=[segment(15)]
        self.assertEqual(self.c.post('/api/play-events',json=payload,headers=h).json['count'],1)
        self.assertEqual(self.c.post('/api/play-events',json=payload,headers=h).json['count'],1)
        self.assertEqual(self.c.get('/api/collection',headers=h).json['favorites'],[id])
        self.assertEqual(self.c.put('/api/favorites/'+id,json={'favorite':False},headers=h).status_code,200)
        self.assertEqual(self.c.get('/api/tracks?favorite=1',headers=h).json['total'],0)
    def test_album_favorites_api(self):
        h={'Authorization':'Bearer '+self.token};aid=self.track['album_id'];url='/api/albums/'+aid+'/favorite'
        self.assertEqual(self.c.put(url,json={'favorite':True}).status_code,401)
        self.assertEqual(self.c.put(url,json={'favorite':True},headers=h).status_code,200)
        self.assertEqual(self.c.get('/api/albums?favorite=1',headers=h).json['total'],1)
        state=self.c.get('/api/collection',headers=h).json
        self.assertEqual(state['album_favorites'],[aid]);self.assertEqual(state['favorites'],[])
        self.assertEqual(self.c.put(url,json={'favorite':False},headers=h).status_code,200)
        self.assertEqual(self.c.get('/api/albums?favorite=1',headers=h).json['total'],0)

    def test_history_fallback(self):
        dist=Path(self.tmp.name)/'dist';dist.mkdir();(dist/'assets').mkdir()
        (dist/'index.html').write_text('<html>RESONANCE</html>')
        (dist/'assets/app.js').write_text('console.log(1)')
        self.app.config['DIST']=str(dist)
        for url in ('/','/albums','/albums/abc','/info?id=abc','/signal?id=abc','/lyrics','/folders','/playlists/1','/settings'):
            r=self.c.get(url);self.assertEqual(r.status_code,200,url);self.assertIn(b'RESONANCE',r.data);r.close()
        r=self.c.get('/assets/app.js');self.assertEqual(r.status_code,200);self.assertIn(b'console.log',r.data);r.close()
        self.assertEqual(self.c.get('/assets/missing.js').status_code,404)
        self.assertEqual(self.c.get('/api').status_code,404)
        self.assertEqual(self.c.get('/api/missing',headers={'Authorization':'Bearer '+self.token}).status_code,404)

    def test_offline_shell_cache_only_at_root(self):
        dist=Path(self.tmp.name)/'offline-dist';dist.mkdir();(dist/'offline').mkdir()
        (dist/'index.html').write_text('ONLINE')
        (dist/'offline/index.html').write_text('OFFLINE SHELL')
        self.app.config['DIST']=str(dist)
        with self.c.get('/') as r:
            self.assertEqual(r.status_code,200);self.assertEqual(r.data,b'OFFLINE SHELL');self.assertEqual(r.headers['X-Resonance-Offline-Shell'],'1');self.assertEqual(r.headers['Cache-Control'],'private, max-age=31536000, immutable')
        for path in ('/albums','/downloads','/lyrics'):
            with self.c.get(path) as r:
                self.assertEqual(r.data,b'ONLINE');self.assertNotIn('immutable',r.headers['Cache-Control'])
        with self.c.get('/api/session') as r:
            self.assertEqual(r.headers['Cache-Control'],'private, no-store');self.assertFalse(r.json['authenticated'])

    def test_public_offline_shell_does_not_refresh_session_cookie(self):
        dist=Path(self.tmp.name)/'session-dist';dist.mkdir();(dist/'offline').mkdir()
        (dist/'index.html').write_text('ONLINE')
        shell=dist/'offline/index.html';shell.write_text('PUBLIC OFFLINE SHELL')
        self.app.config['DIST']=str(dist)
        with self.c.get('/') as r:
            self.assertEqual(r.data,b'PUBLIC OFFLINE SHELL')
            etag=r.headers['ETag']
            self.assertNotIn('Set-Cookie',r.headers)
            self.assertNotIn('cookie',r.headers.get('Vary','').lower())
        with self.c.post('/api/login',json={'username':'admin','password':self.initial},headers=self.h) as r:
            self.assertEqual(r.status_code,200);self.assertIn('Set-Cookie',r.headers)
        with self.c.post('/api/password',json={'current_password':self.initial,'new_password':'new-password-123'},headers=self.h) as r:
            self.assertEqual(r.status_code,200);self.assertIn('Set-Cookie',r.headers)
        for method,headers,status in [('GET',{},200),('HEAD',{},200),('GET',{'If-None-Match':etag},304)]:
            with self.c.open('/',method=method,headers=headers) as r:
                self.assertEqual(r.status_code,status)
                self.assertEqual(r.headers['X-Resonance-Offline-Shell'],'1')
                self.assertEqual(r.headers['Cache-Control'],'private, max-age=31536000, immutable')
                self.assertNotIn('Set-Cookie',r.headers)
                self.assertNotIn('cookie',r.headers.get('Vary','').lower())
                if method=='GET' and status==200:self.assertEqual(r.data,b'PUBLIC OFFLINE SHELL')
        with self.c.get('/api/session') as r:
            self.assertTrue(r.json['authenticated']);self.assertIn('Set-Cookie',r.headers)
            self.assertIn('cookie',r.headers.get('Vary','').lower())
            self.assertEqual(r.headers['Cache-Control'],'private, no-store')
        with self.c.get('/albums') as r:
            self.assertEqual(r.data,b'ONLINE');self.assertIn('Set-Cookie',r.headers)
        shell.unlink()
        with self.c.get('/') as r:
            self.assertEqual(r.data,b'ONLINE');self.assertIn('Set-Cookie',r.headers)
            self.assertNotIn('X-Resonance-Offline-Shell',r.headers)
        with self.c.post('/api/logout',json={},headers=self.h) as r:
            self.assertEqual(r.status_code,200);self.assertIn('Set-Cookie',r.headers)
        self.assertEqual(self.c.get('/api/stats').status_code,401)

    def test_external_token_and_session_rotation(self):
        token={'Authorization':'Bearer '+self.token}
        self.assertEqual(self.c.get('/api/stats',headers=token).status_code,200)
        self.assertFalse(self.c.get('/api/session',headers=token).json['authenticated'])
        self.assertEqual(self.c.post('/api/password',json={'new_password':'new-password-123'},headers={**token,**self.h}).status_code,401)
        other=self.app.test_client()
        for client in (self.c,other):
            self.assertEqual(client.post('/api/login',json={'username':'admin','password':self.initial},headers=self.h).status_code,200)
        self.assertEqual(self.c.post('/api/password',json={'current_password':self.initial,'new_password':'new-password-123'},headers=self.h).status_code,200)
        self.assertFalse(other.get('/api/session').json['authenticated'])
        self.assertEqual(other.get('/api/stats').status_code,401)
        self.assertEqual(other.post('/api/login',json={'username':'admin','password':self.initial},headers=self.h).status_code,401)
        self.assertEqual(other.post('/api/login',json={'username':'admin','password':'new-password-123'},headers=self.h).status_code,200)
        self.assertEqual(other.get('/api/stats').status_code,200)
if __name__=='__main__':unittest.main()

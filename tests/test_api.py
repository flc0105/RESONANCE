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
        self.initial=re.search(r'Initial password: (\S+)',output.getvalue())[1];self.addCleanup(self.app.extensions['streaming'].close);self.c=self.app.test_client();self.lib=self.app.extensions['library'];self.lib.set_config({'roots':[{'name':'Music','path':str(music)}],'lyrics':{}});self.lib.scan();self.track=self.lib.tracks()['items'][0];self.h={'X-Resonance-Request':'1'}
    def test_extensions_demo(self):
        from unittest.mock import patch
        path='/api/extensions/demo/tracks/'+self.track['id']
        h={'Authorization':'Bearer '+self.token}
        original=self.file.read_bytes()
        for url in ('/api/extensions',path):
            self.assertEqual(self.c.get(url).status_code,401)
        self.c.post('/api/login',json={'username':'admin','password':self.initial},headers=self.h)
        self.assertEqual(self.c.get(path).status_code,403)
        self.assertEqual(self.c.get('/api/extensions',headers=h).json,['demo','integrity','mora'])
        with patch.object(self.lib,'track',wraps=self.lib.track) as track:
            result=self.c.get(path,headers=h)
            self.assertEqual(result.status_code,200)
            track.assert_called_once_with(self.track['id'])
        self.assertEqual(result.json,self.lib.track(self.track['id']))
        self.assertNotIn('tags',result.json)
        self.assertEqual(self.c.get('/api/extensions/demo/tracks/missing',headers=h).status_code,404)
        self.assertEqual(self.c.get('/api/extensions/missing/tracks/'+self.track['id'],headers=h).status_code,404)
        self.assertEqual(self.file.read_bytes(),original)
        self.c.post('/api/password',json={'current_password':self.initial,'new_password':'new-password-123'},headers=self.h)
        self.assertEqual(self.c.get(path).json['id'],self.track['id'])
        self.c.post('/api/logout',json={},headers=self.h)
        self.assertEqual(self.c.get(path).status_code,401)

    @unittest.skipUnless(shutil.which('flac'),'flac required')
    def test_integrity_extension_scan(self):
        import time
        h={'Authorization':'Bearer '+self.token}
        url='/api/extensions/integrity/scans'
        original=self.file.read_bytes()
        selection={'albumId':self.track['album_id']}
        self.assertEqual(self.c.post(url,json=selection).status_code,401)
        self.assertEqual(self.c.post(url,json={},headers=h).status_code,400)
        result=self.c.post(url,json=selection,headers=h)
        self.assertEqual(result.status_code,202)
        path=url+'/'+result.json['id']
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            report=self.c.get(path+'?filter=all',headers=h).json
            if report['state']!='running': break
            time.sleep(.03)
        self.assertEqual(report['state'],'complete')
        self.assertEqual(report['counts']['passed'],1)
        self.assertEqual(report['items'][0]['id'],self.track['id'])
        self.assertEqual(self.c.get(path+'?filter=all&q=TEST',headers=h).json['result_total'],1)
        self.assertEqual(self.c.get(path+'?filter=all&q=missing',headers=h).json['result_total'],0)
        self.assertEqual(self.c.get(path).status_code,401)
        self.assertEqual(self.c.delete(path,headers=h).status_code,200)
        self.assertEqual(self.file.read_bytes(),original)

    def test_mora_extension_scan_skips_non_mora(self):
        import time
        h={'Authorization':'Bearer '+self.token}; url='/api/extensions/mora/scans'
        original=self.file.read_bytes(); selection={'albumId':self.track['album_id']}
        self.assertEqual(self.c.post(url,json=selection).status_code,401)
        result=self.c.post(url,json=selection,headers=h); self.assertEqual(result.status_code,202)
        path=url+'/'+result.json['id']; deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            report=self.c.get(path+'?filter=all',headers=h).json
            if report['state']!='running': break
            time.sleep(.03)
        self.assertEqual(report['state'],'complete'); self.assertEqual(report['counts']['skipped'],1)
        self.assertEqual(self.c.get(path+'?filter=all&q=TEST',headers=h).json['result_total'],1)
        self.assertEqual(self.c.get(path+'?q=TEST',headers=h).json['result_total'],0)
        self.assertEqual(self.c.get(path+'?filter=all&q=missing',headers=h).json['result_total'],0)
        self.assertEqual(self.c.get(path).status_code,401)
        self.assertEqual(self.c.get('/api/extensions/integrity/scans/'+result.json['id'],headers=h).status_code,404)
        self.assertEqual(self.file.read_bytes(),original)

    def test_extension_registration_can_be_removed(self):
        from unittest.mock import patch
        from backend.extensions.registry import EXTENSIONS
        with patch.dict(EXTENSIONS,clear=True):
            app=create_app(dict(self.app.config))
        self.addCleanup(app.extensions['streaming'].close)
        client=app.test_client(); h={'Authorization':'Bearer '+self.token}
        self.assertEqual(client.get('/api/extensions',headers=h).json,[])
        self.assertEqual(client.get('/api/extensions/demo/tracks/'+self.track['id'],headers=h).status_code,404)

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
        with self.lib.db() as c: c.execute('UPDATE tracks SET available=0 WHERE id=?',(self.track['id'],))
        self.assertEqual(self.c.get(url).status_code,404)
        self.assertEqual(self.file.read_bytes(),original)

    def test_track_artist_cover(self):
        from PIL import Image
        url='/api/tracks/'+self.track['id']+'/artist-cover'
        h={'Authorization':'Bearer '+self.token}
        self.assertEqual(self.c.get(url).status_code,401)
        self.assertEqual(self.c.get(url,headers=h).json,{'cover':None})
        artist=self.lib.facets('artist')[0]['id']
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
        url=f"/api/artists/{self.lib.facets('artist')[0]['id']}/avatar"; h={'Authorization':'Bearer '+self.token}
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
        url=f"/api/artists/{self.lib.facets('artist')[0]['id']}/pin"; h={'Authorization':'Bearer '+self.token}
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
        self.assertEqual(self.c.put('/api/settings',headers=h,json=cfg).status_code,200)
        result=self.c.get('/api/artists',headers=h).json[0]
        self.assertEqual((result['id'],result['name']),(row['id'],'Display'))
        page=self.c.get('/api/tracks?artist_id='+str(result['id']),headers=h).json
        self.assertEqual(page['artist_name'],'Display');self.assertEqual(page['total'],1)
        self.assertEqual(page['items'][0]['artist'],'Artist')
        self.assertEqual(self.c.put('/api/artist-pin',headers=h,json={'artist':'Artist','pinned':True}).status_code,404)
        self.assertEqual(self.c.get('/api/artist-avatar?artist=Artist',headers=h).status_code,404)

    def test_related_route(self):
        url='/api/tracks/'+self.track['id']+'/related'
        self.assertEqual(self.c.get(url).status_code,401)
        h={'Authorization':'Bearer '+self.token}
        self.assertEqual(self.c.get(url,headers=h).json,[])
        with self.lib.db() as c:
            c.execute("INSERT INTO tracks(id,root,rel,artist,title,album,album_id,available) VALUES('other','r','other.flac','Artist','Test','Other','other-album',1)")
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
        payload={'track_id':id,'session_id':str(uuid.uuid4()),'listened':2}
        self.assertEqual(self.c.post('/api/play-events',json=payload,headers=h).json['count'],1)
        self.assertEqual(self.c.post('/api/play-events',json=payload,headers=h).json['count'],1)
        self.assertEqual(self.c.get('/api/collection',headers=h).json['favorites'],[id])
        self.assertEqual(self.c.put('/api/favorites/'+id,json={'favorite':False},headers=h).status_code,200)
        self.assertEqual(self.c.get('/api/tracks?favorite=1',headers=h).json['total'],0)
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

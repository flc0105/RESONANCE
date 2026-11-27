import unittest, tempfile, shutil, subprocess, hashlib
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
        self.token='x'*32;self.app=create_app({'TESTING':True,'ADMIN_TOKEN':self.token,'SECRET_KEY':'z'*64,'SESSION_COOKIE_SECURE':False,'DATA_DIR':str(p/'data'),'CONFIG_FILE':str(p/'data/config.json')});self.c=self.app.test_client();self.lib=self.app.extensions['library'];self.lib.set_config({'roots':[{'name':'Music','path':str(music)}],'lyrics':{}});self.lib.scan();self.track=self.lib.tracks()['items'][0];self.h={'X-Resonance-Request':'1'}
    def test_auth_range_and_original_bytes(self):
        path='/api/stream/'+self.track['id'];self.assertEqual(self.c.get(path).status_code,401);self.assertEqual(self.c.post('/api/login',json={'token':self.token},headers=self.h).status_code,200);self.assertTrue(self.c.get('/api/session').json['authenticated']);r=self.c.get(path,headers={'Range':'bytes=0-99'});self.assertEqual(r.status_code,206);self.assertEqual(r.data,self.file.read_bytes()[:100]);self.assertEqual(r.headers['Content-Type'],'audio/flac');r.close();r=self.c.get(path);self.assertEqual(hashlib.sha256(r.data).hexdigest(),hashlib.sha256(self.file.read_bytes()).hexdigest());r.close()
        self.assertEqual(self.c.post('/api/playlists',json={'name':'Test'}).status_code,403);r=self.c.post('/api/playlists',json={'name':'Test'},headers=self.h);self.assertEqual(r.status_code,201);self.assertEqual(self.c.post('/api/playlists/'+str(r.json['id'])+'/items',json={'track_ids':[self.track['id']]},headers=self.h).status_code,200)
        self.assertEqual(self.c.post('/api/logout',json={},headers=self.h).status_code,200);self.assertEqual(self.c.get(path).status_code,401);self.assertEqual(self.c.get(path,headers={'Authorization':'Bearer '+self.token,'Range':'bytes=0-9'}).status_code,206)
if __name__=='__main__':unittest.main()

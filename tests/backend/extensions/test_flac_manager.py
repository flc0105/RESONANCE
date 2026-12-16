import base64, hashlib, io, os, shutil, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from backend.library.service import Library
from backend.media.flac.reader import read, tags, Block, Conflict, streaminfo, picture
from backend.extensions.flac_manager.writer import frame_hash,make_picture
from mutagen.flac import FLAC, VCFLACDict

# Raw fixture creation only: exercise unusual metadata layouts that Mutagen normalizes.
def encode_tags(vendor,rows):
    tags=VCFLACDict(); tags.vendor=vendor; tags.extend(tuple(row) for row in rows); return tags.write()
def picture_payload(change): return make_picture(change).write()
def serialize(blocks):
    return b"fLaC"+b"".join(bytes([b.code | (128 if i==len(blocks)-1 else 0)])+len(b.data).to_bytes(3,"big")+b.data for i,b in enumerate(blocks))
from backend.extensions.flac_manager.service import Manager
from backend.extensions.mora_tag_validator.validators import MARKER,LAST
from backend.extensions.mora_tag_validator.service import MoraScanner

@unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg for fixture')
class ManagerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(); cls.fixture=Path(cls.temp.name)/'fixture.flac'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=duration=1:sample_rate=96000','-ac','2','-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',str(cls.fixture)],check=True)
        s=read(cls.fixture); cls.frames=cls.fixture.read_bytes()[s.audio_offset:]; cls.stream=s.blocks[0]
        buf=io.BytesIO();Image.new('RGB',(16,16),'green').save(buf,format='PNG');cls.image=base64.b64encode(buf.getvalue()).decode()
    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.base=Path(tmp.name);self.music=self.base/'music';self.music.mkdir();self.paths=[]
        for i in range(2):
            p=self.music/f'{i}.flac';self.paths.append(p)
            rows=[['ARTIST','A'],['ARTIST',f'B{i}'],['artist','C'],['TITLE',f'Title {i}'],['ALBUM','Album'],['ALBUMARTIST','Album Artist'],[MARKER,'10006001'],[LAST[0],'x']]
            blocks=[self.stream,Block(4,encode_tags('Original vendor',rows)),Block(6,picture_payload({'data':self.image})),Block(1,b'\0'*8244),Block(2,b'TESTopaque'),Block(6,picture_payload({'data':self.image,'type':4})),Block(1,b'\0'*40)]
            p.write_bytes(serialize(blocks)+self.frames)
        self.lib=Library(self.base/'data',self.base/'config.json');self.lib.settings.set_config({'libraries':[{'path':str(self.music),'name':'Music'}]});self.lib.scanner.scan();self.ids=[x['id'] for x in self.lib.tracks.tracks()['items']];self.m=Manager(self.lib)
        self.original=[p.read_bytes() for p in self.paths]
    def edit(self,i=0,**change):
        s=self.m.inspect(self.ids[i]);return {'id':s['id'],'token':s['token'],'changes':change}
    def assertUnchanged(self):
        self.assertEqual([p.read_bytes() for p in self.paths],self.original);self.assertEqual(sorted(p.name for p in self.music.iterdir()),['0.flac','1.flac'])
    def test_extension_actions_and_shared_reader_independent_lifecycle(self):
        from copy import deepcopy
        from backend.extensions.state import ExtensionState
        from backend.extensions.flac_manager.actions import FlacManager
        from backend.extensions.audio_integrity.service import IntegrityScanner
        state=ExtensionState(self.base/'extensions.json',{'flac_manager':FlacManager,'mora':MoraScanner,'integrity':IntegrityScanner},self.lib)
        call=lambda a,p:state.dispatch('flac_manager',a,p)
        id=self.ids[0];s=call('inspect',{'id':id});token=s['token']
        self.assertEqual(call('files',{'scope':'track','id':id})['items'][0]['id'],id)
        result=call('picture',{'id':id,'token':token,'index':2})
        self.assertEqual(result['filename'],'picture-2.png');self.assertEqual(result['mime'],'image/png');self.assertEqual(result['base64'],self.image)
        self.assertEqual(call('checksums',{'id':id,'token':token})['file_md5'],hashlib.md5(self.paths[0].read_bytes()).hexdigest())
        cover=self.music/'cover.png';cover.write_bytes(base64.b64decode(self.image))
        self.assertEqual(call('directory-artwork',{'id':id,'token':token})['meta']['name'],'cover.png')
        self.assertEqual(call('directory-artwork',{'id':id,'token':token,'image':True})['base64'],self.image);cover.unlink()
        payload={'edits':[self.edit(picture={'index':2,'upload':0,'description':'dispatch'})],'images':[self.image]}
        preview=call('preview',deepcopy(payload));self.assertUnchanged()
        self.assertEqual(state.request_limit('flac_manager','preview',1048576),32*1048576)
        self.assertEqual(state.request_limit('flac_manager','inspect',1048576),1048576)
        old=state.services['flac_manager']
        state.set_enabled('flac_manager',False)
        for a in old.actions:
            with self.assertRaises(KeyError):call(a,{})
        with self.assertRaises(KeyError):state.request_limit('flac_manager','preview',1048576)
        self.assertTrue(state.dispatch('mora','structure.validate',{'trackId':id,'token':token})['applicable'])
        self.assertIn('integrity',state.available());self.assertUnchanged()
        state.set_enabled('flac_manager',True)
        self.assertIsNot(state.services['flac_manager'],old)
        # A preview is owned by its live service; re-enable requires a new preview.
        with self.assertRaises(Conflict):state.services['flac_manager'].manager.save([self.edit(picture={'index':2,'data':self.image,'description':'dispatch'})],preview['token'],True)
        self.assertUnchanged()
        preview=call('preview',deepcopy(payload))
        result=call('save',{**deepcopy(payload),'token':preview['token'],'confirmed':True})
        self.assertEqual(len(result['saved']),1);self.assertEqual(picture(read(self.paths[0]).blocks[2].data)[0]['description'],'dispatch')
        for name in state.available():state.set_enabled(name,False)

    def test_inspect_and_preview_are_read_only(self):
        s=self.m.inspect(self.ids[0]);self.assertEqual(s['tags'][:3],[['ARTIST','A'],['ARTIST','B0'],['artist','C']]);self.assertNotIn('mora',s);self.assertEqual(s['info']['audio_md5'],streaminfo(self.stream)['audio_md5']);self.assertEqual(s['blocks'][4]['detail']['application_id_hex'],'54455354')
        result=MoraScanner(self.lib).validate_action({'trackId':s['id'],'token':s['token']});self.assertTrue(result['applicable']);self.assertFalse(result['passed'])
        e=self.edit(vendor='New');pr=self.m.preview([e]);self.assertIn('vendor',pr['files'][0]['diff']);self.m.checksums(s['id'],s['token'],True);self.m.image(s['id'],2,s['token']);self.assertUnchanged()
        for token,confirmed in [(pr['token'],False),('',True)]:
            with self.assertRaises(ValueError):self.m.save([e],token,confirmed)
            self.assertUnchanged()
    def test_multiple_comments_are_readable_but_not_editable(self):
        from backend.extensions.flac_manager.writer import plan
        from backend.extensions.audio_integrity.service import scan_batch
        path = self.paths[0]
        snap = read(path)
        path.write_bytes(serialize([*snap.blocks, Block(4,encode_tags('Second', [['ARTIST','Another']]))])+self.frames)
        before = path.read_bytes()
        snap = read(path)
        self.assertEqual(sum(b.code==4 for b in snap.blocks),2)
        with self.assertRaisesRegex(ValueError,'Multiple VORBIS COMMENT'):
            self.m.inspect(self.ids[0])
        with self.assertRaisesRegex(ValueError,'Multiple VORBIS COMMENT'):
            plan(snap,{'vendor':'Changed'})
        result = scan_batch(self.lib,[self.lib.tracks.track(self.ids[0])],None,lambda:False)
        self.assertEqual(result[0]['header'],'failed')
        self.assertEqual(result[0]['status'],'failed')
        self.assertEqual(path.read_bytes(),before)

    def test_explicit_save_preserves_frames_and_other_blocks(self):
        before=self.lib.tracks.track(self.ids[0]);album_added=self.lib.albums.albums()['items'][0]['added_at']
        s=read(self.paths[0]);v,rows=tags(s);rows[3][1]='New title';rows=rows[2:3]+rows[:2]+rows[3:]+[['ARTIST','D']]
        e=self.edit(tags=rows,vendor='New',padding={'index':3,'length':8192});preview=self.m.preview([e]);self.assertUnchanged();result=self.m.save([e],preview['token'],True);self.assertEqual(len(result['saved']),1);self.assertIsNone(result['failure']);n=read(self.paths[0]);self.assertEqual(tags(n),('New',rows));self.assertEqual(n.blocks[0].data,s.blocks[0].data);self.assertEqual([(b.code,b.data) for b in n.blocks if b.code not in (1,4)],[(b.code,b.data) for b in s.blocks if b.code not in (1,4)]);self.assertEqual(len(n.blocks[-1].data),8232);self.assertIn('padding_layout',preview['files'][0]['diff']);self.assertEqual(self.paths[0].read_bytes()[n.audio_offset:],self.frames);self.assertEqual(self.lib.tracks.track(self.ids[0])['title'],'New title');self.assertEqual(self.paths[1].read_bytes(),self.original[1]);self.assertEqual(result['saved'][0]['audio_frame_sha256'],hashlib.sha256(self.frames).hexdigest());self.assertEqual(self.m.checksums(self.ids[0],n.token,True)['verification']['status'],'verified')
        self.assertEqual(self.lib.tracks.track(self.ids[0])['added_at'],before['added_at'])
        self.assertEqual(self.lib.albums.albums()['items'][0]['added_at'],album_added)
    def test_artist_memberships_refresh_after_explicit_save(self):
        old={r['name']:r for r in self.lib.artist_queries.facets('artist','all')}
        self.assertEqual(old['B0']['count'],1)
        self.assertEqual([r['name'] for r in self.lib.artist_queries.facets('artist')],['Album Artist'])
        rows=self.m.inspect(self.ids[0])['tags'];rows[1][1]='New Artist';rows[5][1]='New Album Artist'
        edit=self.edit(tags=rows);preview=self.m.preview([edit]);result=self.m.save([edit],preview['token'],True)
        self.assertEqual(result['warnings'],[])
        current={r['name']:r for r in self.lib.artist_queries.facets('artist','all')}
        self.assertEqual({r['name'] for r in self.lib.artist_queries.facets('artist')},{'Album Artist','New Album Artist'})
        self.assertEqual(self.lib.artist_queries.artist_detail(current['New Album Artist']['id'])['primary'][0]['count'],1)
        self.assertNotIn('B0',current)
        self.assertEqual(self.lib.tracks.tracks(artist_id=current['New Artist']['id'])['items'][0]['id'],self.ids[0])
        self.assertEqual(current['A']['id'],old['A']['id'])

    def test_mutagen_save_only_on_confirmed_commit(self):
        # Use a normal single terminal padding layout with repeated tags.
        original=read(self.paths[0]); self.paths[0].write_bytes(serialize([b for b in original.blocks if b.code!=1]+[Block(1,b'\0'*8244)])+self.frames)
        self.original[0]=self.paths[0].read_bytes(); before=read(self.paths[0]); e=self.edit(vendor='New vendor')
        real_save=FLAC.save; calls=[]
        def tracked_save(obj,*args,**kwargs):
            calls.append(str(obj.filename)); return real_save(obj,*args,**kwargs)
        with patch.object(FLAC,'save',tracked_save):
            pr=self.m.preview([e]); self.assertUnchanged(); self.assertEqual(calls,[])
            self.assertNotIn('padding_layout',pr['files'][0]['diff'])
            with self.assertRaises(ValueError): self.m.save([e],pr['token'],False)
            self.assertEqual(calls,[])
            r=self.m.save([e],pr['token'],True); self.assertEqual(len(r['saved']),1)
        self.assertEqual(len(calls),1); self.assertNotEqual(calls[0],str(self.paths[0])); self.assertIn('.resonance-flac-',calls[0])
        after=read(self.paths[0]); self.assertEqual([b.code for b in after.blocks],[b.code for b in before.blocks]); self.assertEqual(tags(after)[1],tags(before)[1]); self.assertEqual(after.blocks[-1].data,before.blocks[-1].data)
        self.assertEqual([b.data for b in after.blocks if b.code!=4],[b.data for b in before.blocks if b.code!=4]); self.assertEqual(frame_hash(self.paths[0],after.audio_offset),hashlib.sha256(self.frames).hexdigest())
    def test_mutagen_failed_verification_refuses_source_replace(self):
        e=self.edit(vendor='New vendor'); pr=self.m.preview([e])
        real_save=FLAC.save
        def wrong_save(obj,*args,**kwargs):
            obj.tags.vendor='unexpected'; return real_save(obj,*args,**kwargs)
        with patch.object(FLAC,'save',wrong_save):
            with self.assertRaises(ValueError): self.m.save([e],pr['token'],True)
        self.assertUnchanged()
    def test_batch_preserves_per_file_rows_and_collections(self):
        p=self.lib.playlists.create_playlist('Test');self.lib.playlists.add_items(p['id'],self.ids);self.lib.favorites.favorite(self.ids[0],True)
        edits=[]
        for i in range(2):
            rows=self.m.inspect(self.ids[i])['tags'];rows[4][1]='New album';edits.append(self.edit(i,tags=rows))
        pr=self.m.preview(edits);r=self.m.save(edits,pr['token'],True);self.assertEqual(len(r['saved']),2);self.assertEqual([tags(read(p))[1][1][1] for p in self.paths],['B0','B1']);self.assertEqual([x['id'] for x in self.lib.playlists.get(p['id'])['items']],self.ids);self.assertIn(self.ids[0],self.lib.collections.state()['favorites'])
    def test_picture_replacement_is_targeted(self):
        s=read(self.paths[0]);e=self.edit(picture={'index':2,'data':self.image,'description':'new cover','width':20});pr=self.m.preview([e]);self.m.save([e],pr['token'],True);n=read(self.paths[0]);self.assertEqual(picture(n.blocks[2].data)[0]['width'],20);self.assertEqual([b.data for b in n.blocks if b.code==6][1],s.blocks[5].data);self.assertEqual(len(n.blocks[-1].data),8284);self.assertIn('padding_layout',pr['files'][0]['diff'])
    def test_stale_and_tampered_preview(self):
        e=self.edit(vendor='New');pr=self.m.preview([e]);e['changes']['vendor']='tampered'
        with self.assertRaises(Conflict):self.m.save([e],pr['token'],True)
        self.assertUnchanged();e['changes']['vendor']='New';os.utime(self.paths[0],None)
        with self.assertRaises(Conflict):self.m.save([e],pr['token'],True)
        self.assertUnchanged()
    def test_stage_failure_before_first_replacement(self):
        from backend.extensions.flac_manager.writer import stage
        edits=[self.edit(i,vendor='changed') for i in range(2)];pr=self.m.preview(edits)
        def fail(s,m):
            if s.path==self.paths[1]:raise OSError('disk full')
            return stage(s,m)
        with patch('backend.extensions.flac_manager.service.stage',side_effect=fail):
            with self.assertRaises(OSError):self.m.save(edits,pr['token'],True)
        self.assertUnchanged()
    def test_invalid_operations_no_write(self):
        for change in [{'padding':{'index':0,'length':0}},{'tags':[['bad=key','v']]},{'picture':{'index':0,'data':self.image}},{'streaminfo':'tampered'},{'vendor':'Original vendor'}]:
            with self.assertRaises(ValueError):self.m.preview([self.edit(**change)])
            self.assertUnchanged()
    def test_directory_cover_readonly(self):
        cover=self.music/'cover.png';cover.write_bytes(base64.b64decode(self.image));s=self.m.inspect(self.ids[0]);meta,data=self.m.directory_artwork(s['id'],s['token']);self.assertEqual(meta['name'],'cover.png');self.assertEqual(data,cover.read_bytes());cover.unlink();self.assertUnchanged()
    def layout(self,i=0):
        return [dict(index=b['index'],code=b['code']) for b in self.m.inspect(self.ids[i])['blocks']]
    def test_block_layout_reorder_insert_delete_and_multiple_pictures(self):
        original=read(self.paths[0]); layout=self.layout()
        layout[1]['tags']=[['ARTIST','A'],['ARTIST','B'],['artist','C'],['TITLE','Layout edit']]
        layout[1]['vendor']='New vendor'
        layout[2]['picture']={'description':'first'}
        layout[5]['picture']={'description':'second'}
        layout=[layout[0],layout[5],layout[1],layout[2],{'index':None,'code':6,'picture':{'data':self.image,'type':5}}, {'index':None,'code':1,'length':8192}]
        e=self.edit(layout=layout)
        real_save=FLAC.save
        with patch.object(FLAC,'save',autospec=True,side_effect=real_save) as save:
            pr=self.m.preview([e]); self.assertUnchanged(); self.assertEqual(save.call_count,0)
            self.assertIn('block_layout',pr['files'][0]['diff']);self.assertIn('padding_layout',pr['files'][0]['diff'])
            self.m.save([e],pr['token'],True); self.assertEqual(save.call_count,1)
        after=read(self.paths[0]);self.assertEqual([b.code for b in after.blocks],[0,6,4,6,6,1]);self.assertEqual(tags(after),('New vendor',layout[2]['tags']))
        self.assertEqual([picture(b.data)[0]['description'] for b in after.blocks if b.code==6],['second','first',''])
        self.assertEqual(len(after.blocks[-1].data),8192);self.assertEqual(after.blocks[0].data,original.blocks[0].data);self.assertEqual(self.paths[0].read_bytes()[after.audio_offset:],self.frames)
    def test_block_layout_remove_vorbis_and_padding_then_insert(self):
        e=self.edit(layout=[r for r in self.layout() if r['code'] not in (1,4)])
        pr=self.m.preview([e]);self.assertUnchanged(); self.m.save([e],pr['token'],True)
        s=read(self.paths[0]);self.assertNotIn(4,[b.code for b in s.blocks]);self.assertEqual(len(s.blocks[-1].data),0)
        layout=self.layout();layout.insert(1,{'index':None,'code':4,'tags':[['TITLE','Restored']],'vendor':'Custom'})
        e=self.edit(layout=layout);pr=self.m.preview([e]);self.m.save([e],pr['token'],True)
        self.assertEqual(tags(read(self.paths[0])),('Custom',[['TITLE','Restored']]))
    def test_layout_rejects_invalid_and_noop_edits(self):
        layout=self.layout()
        for bad in [layout,layout[1:],layout+[layout[0]],layout+[{'index':None,'code':6}],layout+[{'index':None,'code':4}],layout+[{'index':None,'code':3}], [dict(layout[0],tags=[])]+layout[1:]]:
            with self.assertRaises(ValueError):self.m.preview([self.edit(layout=bad)])
            self.assertUnchanged()
    def test_layout_deleting_seektable_does_not_restore_it(self):
        s=read(self.paths[0]);self.paths[0].write_bytes(serialize([s.blocks[0],Block(3,b'\0'*18),*s.blocks[1:]])+self.frames)
        e=self.edit(layout=[r for r in self.layout() if r['code']!=3]);pr=self.m.preview([e]);self.m.save([e],pr['token'],True)
        self.assertNotIn(3,[b.code for b in read(self.paths[0]).blocks])
    def test_scope(self):
        t=self.lib.tracks.track(self.ids[0]);self.assertEqual(len(self.m.files('album',album=t['album_id'])),2);self.assertEqual(len(self.m.files('folder',library_id=t['library_id'],folder='')),2);self.assertEqual(len(self.m.files('track',id=t['id'])),1)
    def test_non_original_source_is_not_a_write_gate(self):
        # mora marker is present: no source-based prohibition.
        e=self.edit(vendor='changed');r=self.m.save([e],self.m.preview([e])['token'],True);self.assertEqual(len(r['saved']),1)

try:
    from backend.app import create_app
except ModuleNotFoundError:
    create_app=None

@unittest.skipUnless(create_app and shutil.which('ffmpeg'),'Flask and FFmpeg needed')
class ManagerApiTests(unittest.TestCase):
    def test_explicit_save_endpoint_and_auth(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); music=p/'music';music.mkdir();f=music/'test.flac'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=duration=1','-c:a','flac',str(f)],check=True)
            app=create_app({'TESTING':True,'ADMIN_TOKEN':'x'*32,'SECRET_KEY':'z'*64,'DATA_DIR':str(p/'data'),'CONFIG_FILE':str(p/'data/config.json')});self.addCleanup(app.extensions['streaming'].close)
            lib=app.extensions['library'];lib.settings.set_config({'libraries':[{'path':str(music)}]});lib.scanner.scan();id=lib.tracks.tracks()['items'][0]['id'];c=app.test_client();h={'Authorization':'Bearer '+'x'*32};before=f.read_bytes()
            def call(action,params,headers=h,**extra):
                return c.post('/api/extensions/dispatch',json={'extension':'flac_manager','action':action,'params':params},headers={**headers,**extra})
            self.assertEqual(c.get('/api/flac-manager/'+id,headers=h).status_code,404)
            self.assertEqual(call('inspect',{'id':id},{}).status_code,401)
            s=call('inspect',{'id':id}).json['data'];payload={'edits':[{'id':id,'token':s['token'],'changes':{'tags':[['TITLE','New']]}}]}
            self.assertEqual(call('save',payload).status_code,400);pr=call('preview',payload);self.assertEqual(pr.status_code,200);self.assertEqual(f.read_bytes(),before)
            token=pr.json['data']['token']
            self.assertEqual(call('save',{**payload,'token':token,'confirmed':False}).status_code,400);self.assertEqual(f.read_bytes(),before)
            r=call('save',{**payload,'token':token,'confirmed':True});self.assertEqual(r.status_code,200);self.assertEqual(lib.tracks.track(id)['title'],'New');self.assertNotEqual(f.read_bytes(),before)
            self.assertEqual(call('inspect',{'id':id,'padding':'x'*(1024*1024)}).status_code,413)
            big={'edits':[], 'images':['x'*(1024*1024)]}
            declared={'X-Resonance-Extension':'flac_manager','X-Resonance-Action':'preview'}
            # The larger body reaches only the declared Action (invalid edits are 400, not 413).
            self.assertEqual(call('preview',big,**declared).status_code,400)
            self.assertEqual(call('inspect',big,**declared).status_code,400)
            self.assertEqual(call('inspect',{'id':id,'padding':'x'*(1024*1024)},**{'X-Resonance-Extension':'flac_manager','X-Resonance-Action':'inspect'}).status_code,413)
            self.assertEqual(c.put('/api/extensions/manage/flac-manager',headers=h,json={'enabled':False}).status_code,200)
            self.assertEqual(call('preview',big,**declared).status_code,404)
            self.assertEqual(call('inspect',{'id':id}).status_code,404)

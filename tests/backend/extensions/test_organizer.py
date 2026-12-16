from listening_fixture import legacy_play, segment
import errno
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import unicodedata
import uuid
from pathlib import Path
from unittest.mock import patch
from mutagen.flac import FLAC
from PIL import Image
from backend.extensions.catalog.registry import registry_for
from backend.extensions.catalog.identifiers import normalize_links
from backend.library.service import Library
from backend.core.identity import ident
from backend.library.locations import relocate_files, same_location
from backend.media.lyrics import save_lyric_offset, resolve
from backend.extensions.album_organizer.service import AlbumOrganizer, spec_label
from backend.extensions.online_metadata_manager.service import MetadataManager
from backend.extensions.state import ExtensionState
from backend.extensions.catalog import mora
from backend.extensions.album_organizer.rules import source_for, validate_rules, year_for
from backend.library.sources import MORA_MARKER as MARKER, MORA_PRODUCT as PRODUCT, MORA_TRACK as TRACK


def initial_rules():
    return json.loads((Path(__file__).resolve().parents[3]/'backend/extensions/album_organizer/settings.json').read_text())['rules']


class OrganizerRulesTests(unittest.TestCase):
    def test_sources_and_years(self):
        for tags,label in [({MARKER:['10006001']},'mora'),({'comment':['Brought to you by OTOTOY.JP text']},'OTOTOY'),({'description':['Interprètes ...']},'Qobuz'),({'comment':['https://play.qobuz.com/album/id']},'Qobuz'),({'comment':['https://music.amazon.co.jp/albums/id']},'Amazon Music')]:
            self.assertEqual(source_for(tags,initial_rules()),label)
        self.assertEqual(source_for({'comment':['https://music.amazon.com.evil.test/albums/id']},initial_rules()),'')
        self.assertEqual(source_for({},[]),'')
        rules=validate_rules([dict(tag='CUSTOM',op='starts_with',value='store:',source='Custom'),dict(tag='CUSTOM',op='equals',value='store:abc',source='mora')])
        self.assertEqual(source_for({'custom':['ignored','store:abc']},rules),'Custom')
        with self.assertRaises(ValueError):validate_rules([dict(tag='A',op='equals',value='B',source='../x')])
        self.assertEqual(year_for({'albumreleasedate':['2021-03-04'],'date':['1999']},'Qobuz'),'2021')
        self.assertEqual(year_for({'date':['2021']},'mora'),'')
        self.assertEqual(year_for({'year':['2001']},'OTOTOY'),'2001')
        self.assertEqual(spec_label([(24,48000),(16,44100),(24,48000)]),'16-44+24-48')

    def test_default_streaming_hosts_are_exact(self):
        defaults=initial_rules()
        self.assertEqual(len(defaults),5)
        self.assertEqual({r['value'] for r in defaults if r['op']=='url_host'}, {'music.amazon.co.jp','play.qobuz.com'})
        for host in ('music.amazon.com','amazon.jp','music.amazon.de','amazon.com','music.amazon.co.jp.evil.test','www.amazon.jp','amazon.co.jp','www.amazon.co.jp','music.amazon.co.uk','qobuz.com','open.qobuz.com','www.qobuz.com','play.qobuz.com.evil.test'):
            self.assertEqual(source_for({'comment':[f'https://{host}/album/a']}, defaults),'',host)

    def test_defaults_are_the_only_detection_rules(self):
        defaults=validate_rules(initial_rules())
        tags={MARKER:['10006001']}
        self.assertEqual(source_for(tags,defaults),'mora')
        self.assertEqual(source_for(tags,[]),'')
        defaults[0]['source']='Edited mora'
        self.assertEqual(source_for(tags,defaults),'Edited mora')
        self.assertEqual(source_for(tags,defaults[1:]),'')
        self.assertEqual(source_for({'comment':['source https://play.qobuz.com/album/abc']},defaults),'Qobuz')
        self.assertEqual(source_for({'comment':['https://play.qobuz.com.evil.test/album/abc']},defaults),'')

    def test_custom_labels_preserve_explicit_spelling(self):
        rules=validate_rules([dict(tag='custom',op='equals',value='store',source='My Source')])
        self.assertEqual(source_for({'custom':['store']},rules),'My Source')
        self.assertEqual(validate_rules([dict(tag='custom',op='equals',value='store',source='qobuz')])[0]['source'],'qobuz')

    def test_mora_search_and_confirmed_metadata(self):
        url='https://mora.jp/package/123/ABC/'
        payload={'data':{'packageResult':{'total':1,'list':[{'packagePage':url,'packageTitle':'Album','artistName':'Artist','packageTrack':2}]},'trackResult':{'list':[{'packagePage':url},{'packagePage':'https://evil.test/package/a/b/'}]}}}
        with patch.object(mora,'fetch_text',return_value=json.dumps(payload)) as fetch:
            self.assertEqual([r['url'] for r in mora.search('Artist Album')],[url]);self.assertIn('keyWord=Artist+Album',fetch.call_args.args[0])
        page='<meta name="msapplication-arguments" content=\'{'+'"type":"package","mountPoint":"m","labelId":12,"materialNo":123'+'}\'>'
        raw={'title':'Album','artistName':'Artist','dispStartDate':'2024-02-03','distPartNo':'ABC','trackList':[{'materialNo':1234,'distPartNo':'ABC-S01001','musicId':'PX0000001234','title':'Song'},{'materialNo':1235,'musicId':'PX0000001235'}]}
        with patch.object(mora,'fetch_text',side_effect=[page,'moraCallback('+json.dumps(raw)+');']) as fetch:
            c=mora.candidate(url,{'native':{'catalogs':['ABC']},'trackRows':[{'tags':json.dumps([(MARKER,'10006001'),(TRACK,'1234'),(PRODUCT,'ABC-S01001')])}]})
            self.assertEqual(c['raw'],'moraCallback('+json.dumps(raw)+');');self.assertEqual(c['catalogMatches'],['ABC']);self.assertEqual(c['matchedTracks'],1);self.assertEqual(c['date'],'2024-02-03');self.assertTrue(fetch.call_args.args[0].endswith('/0000/000/123/packageMeta.jsonp'))
        with self.assertRaises(ValueError):mora.mora_product_url('https://mora.jp.evil.test/package/a/b/')
        with self.assertRaises(ValueError):mora.parse_metadata('evil({});')


@unittest.skipUnless(shutil.which('ffmpeg'),'ffmpeg required')
class OrganizerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);base=Path(tmp.name)
        self.music=base/'music';self.music.mkdir();self.target=base/'target';self.target.mkdir()
        self.source=self.music/'incoming';self.source.mkdir();self.file=self.source/'01.flac'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=1:sample_rate=44100','-c:a','flac',str(self.file)],check=True)
        audio=FLAC(self.file);audio.tags[:]=[('ARTIST','Artist'),('ALBUMARTIST','Artist'),('ALBUM','Album'),('TITLE','Song'),('DATE','1998'),('ALBUMRELEASEDATE','2020-01-01'),('COMMENT','https://play.qobuz.com/album/abc')];audio.save()
        self.lib=Library(base/'data',base/'config.json');self.lib.settings.set_config({'libraries':[{'path':str(self.music)},{'path':str(self.target)}]});self.lib.scanner.scan()
        self.r,self.t=[r['id'] for r in self.lib.settings.enabled_libraries()];self.old=ident(self.r,'incoming/01.flac');self.svc=AlbumOrganizer(self.lib);self.addCleanup(self.svc.close)

    def scan(self):return self.svc.scan({'library_id':self.r,'path':'incoming'})
    def preview(self,scan,edits=None):return self.svc.preview({'scanId':scan['id'],'destination':{'library_id':self.t,'rel':''},'edits':edits or {}})
    def execute(self,plan):
        self.svc.execute({'planId':plan['id']});self.svc.worker.join(10);return self.svc.report({})

    def test_local_scan_and_preview_survive_invalid_online_manifest(self):
        # A separate data directory prevents reuse of an already loaded registry.
        data=self.lib.data.parent/'invalid-provider-data'
        library=Library(data,data/'config.json')
        library.settings.set_config({'libraries':[{'path':str(self.music)},{'path':str(self.target)}]})
        r,t=[root['id'] for root in library.settings.enabled_libraries()]
        manifest=data/'extensions/catalog/providers/mora.json'
        manifest.parent.mkdir(parents=True)
        manifest.write_text('{')
        service=AlbumOrganizer(library)
        self.addCleanup(service.close)
        scan=service.scan({'library_id':r,'path':'incoming'})
        self.assertEqual(scan['errors'],[])
        self.assertEqual(len(scan['groups']),1)
        group=scan['groups'][0]
        self.assertEqual((group['source'],group['year'],group['native']['qobuzId']),('Qobuz','2020','abc'))
        plan=service.preview({'scanId':scan['id'],'destination':{'library_id':t,'rel':''},'edits':{}})
        self.assertTrue(plan['ready'],plan)
        self.assertIsNone(service._metadata)
        params={'scanId':scan['id'],'groupId':group['id']}
        result=service.metadata_context(params)
        self.assertNotIn('mora',result['providers'])
        self.assertIn('qobuz',result['providers'])
        self.assertIn(manifest.name,service.metadata.registry.errors)
        self.assertEqual(manifest.read_text(),'{')
        from backend.extensions.catalog.registry import PRESETS
        manifest.write_bytes((PRESETS/'mora.json').read_bytes())
        service.metadata.registry.reload()
        result=service.metadata_context(params)
        self.assertEqual(result['native']['qobuzId'],'abc')
        self.assertIn('mora',result['providers'])

    def test_release_context_collects_new_source_identity_without_consumer_changes(self):
        from backend.library import sources
        from backend.library.local_music import LocalRelease, LocalTrack
        from unittest.mock import patch
        extra=sources.SourceAdapter('Fixture',lambda f: False,
            release_tags=(('fixtureCodes','fixture-code'),),
            release_links=(('fixtureLink',lambda f: sources.first(f,'fixture-link') or None),))
        row={key: '' for key in LocalTrack.__annotations__}
        row['tags']='[]'
        with patch.object(sources,'ADAPTERS',(*sources.ADAPTERS,extra)):
            release=LocalRelease('Artist','Album')
            release.add(row,{'fixture-code':['X','Y'],'fixture-link':['same']})
            release.add(row,{'fixture-code':['Z'],'fixture-link':['same']})
            self.assertEqual(release.context()['native']['fixtureCodes'],['X','Y','Z'])
            self.assertEqual(release.context()['native']['fixtureLink'],'same')
            release.add(row,{'fixture-code':['Z']})
            self.assertNotIn('fixtureLink',release.context()['native'])
            self.assertEqual(release.context()['native']['catalogs'],[])
            first=LocalRelease('Artist','Album',first_tag_only=True)
            first.add(row,{'fixture-code':['X','Y']})
            self.assertEqual(first.context()['native']['fixtureCodes'],['X'])
            audio=FLAC(self.file)
            audio['fixture-code']=['X','Y'];audio['fixture-link']=['same'];audio.save()
            self.lib.scanner.scan(True)
            manager=MetadataManager(self.lib)
            indexed=manager.metadata_context({'albumId':self.lib.tracks.track(self.old)['album_id'],'field':'identifiers'})
            scan=self.scan();group=scan['groups'][0]
            scanned=self.svc.metadata_context({'scanId':scan['id'],'groupId':group['id']})
            self.assertEqual(indexed['native']['fixtureCodes'],['X','Y'])
            self.assertEqual(scanned['native']['fixtureCodes'],['X'])
            self.assertEqual(indexed['native']['fixtureLink'],scanned['native']['fixtureLink'])
            self.assertEqual(group['native']['fixtureCodes'],scanned['native']['fixtureCodes'])
            self.assertEqual(indexed['native']['qobuzId'],scanned['native']['qobuzId'])

    def test_shared_local_track_facts(self):
        from backend.metadata.track import isrc_tags
        from backend.library.local_music import LocalTrack
        from backend.library.sources import MORA_ISRC
        # The same source and grouping rules are satisfied in both consumers.
        second=self.source/'02.flac'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',
                        'sine=frequency=440:duration=2:sample_rate=96000','-ac','2',
                        '-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',str(second)],check=True)
        for index,path in enumerate((self.file,second),1):
            audio=FLAC(path)
            audio.tags[:]=[('ARTIST','Artist'),('ARTIST','Guest'),('ALBUMARTIST','Artist'),
                           ('ALBUM','Album'),('TITLE',f'Song {index}'),('DISCNUMBER','1/1'),
                           ('TRACKNUMBER',f'{index}/2'),('DATE','1998'),('ALBUMRELEASEDATE','2020-01-01'),
                           ('DESCRIPTION','Interprètes'),('COMMENT','https://play.qobuz.com/album/abc'),
                           ('ISRC',f'USABC251234{index}'),(MORA_ISRC,f'JP-ABC-25-1234{index}'),
                           ('X-Custom','A'),('X-Custom','B')]
            audio.save()
        digests={path:hashlib.sha256(path.read_bytes()).hexdigest() for path in (self.file,second)}
        self.lib.scanner.scan(True)
        manager=MetadataManager(self.lib)
        aid=self.lib.tracks.track(self.old)['album_id']
        indexed=manager.metadata_context({'albumId':aid,'field':'identifiers'},include_tracks=True)
        scan=self.scan();self.assertEqual(scan['errors'],[]);self.assertEqual(len(scan['groups']),1)
        group=scan['groups'][0];self.assertEqual((group['count'],group['spec'],group['year']),(2,'16-44+24-96','2020'))
        scanned=self.svc.metadata_context({'scanId':scan['id'],'groupId':group['id']},include_tracks=True)
        self.assertEqual(indexed['trackRows'],scanned['trackRows'])
        self.assertEqual(indexed['native']['qobuzId'],scanned['native']['qobuzId']);self.assertEqual(scanned['native']['qobuzId'],'abc')
        rows=scanned['trackRows']
        self.assertEqual(set(rows[0]),set(LocalTrack.__annotations__))
        self.assertEqual([(r['title'],r['disc'],r['track'],r['bits'],r['rate'],r['channels'],r['duration']) for r in rows],
                         [('Song 1',1,1,16,44100,1,1.0),('Song 2',1,2,24,96000,2,2.0)])
        self.assertEqual([isrc_tags(r) for r in rows],[['JPABC2512341'],['JPABC2512342']])
        self.assertEqual([v for k,v in json.loads(rows[0]['tags']) if k=='X-Custom'],['A','B'])
        self.assertEqual({path:hashlib.sha256(path.read_bytes()).hexdigest() for path in digests},digests)
        self.assertNotIn('trackRows',group)

    def test_multivalue_native_tag_selection_preserved(self):
        audio=FLAC(self.file)
        audio[PRODUCT]=['CAT1','CAT2'];audio[TRACK]=['T1','T2'];audio.save()
        self.lib.scanner.scan(True)
        manager=MetadataManager(self.lib)
        indexed=manager.metadata_context({'albumId':self.lib.tracks.track(self.old)['album_id'],'field':'identifiers'})
        scan=self.scan();group=scan['groups'][0]
        local=self.svc.metadata_context({'scanId':scan['id'],'groupId':group['id']})
        self.assertEqual((indexed['native']['catalogs'],indexed['native']['trackIds']),(['CAT1','CAT2'],['T1','T2']))
        self.assertEqual((local['native']['catalogs'],local['native']['trackIds']),(['CAT1'],['T1']))
        self.assertEqual((group['native']['catalogs'],group['native']['trackIds']),(local['native']['catalogs'],local['native']['trackIds']))
        self.assertEqual(indexed['native']['qobuzId'],local['native']['qobuzId'])

    def test_hidden_entries_excluded_from_scan_preview_and_execution(self):
        (self.source/'._01.flac').write_bytes(b'AppleDouble')
        (self.source/'.DS_Store').write_bytes(b'Finder')
        hidden=self.source/'.hidden';hidden.mkdir();shutil.copy2(self.file,hidden/'02.flac')
        self.lib.scanner.scan()
        self.assertEqual(self.lib.scanner.scan_status()['error_count'],0)
        self.assertEqual(self.lib.scanner.scan_status()['processed'],1)
        scan=self.scan();self.assertEqual(scan['errors'],[]);self.assertEqual(len(scan['groups']),1)
        self.assertEqual(scan['groups'][0]['count'],1)
        plan=self.preview(scan);self.assertTrue(plan['ready'],plan)
        self.assertEqual([f['rel'] for g in plan['groups'] for f in g['files']],['incoming/01.flac'])
        job=self.execute(plan);self.assertEqual(job['state'],'completed',job)
        self.assertFalse(self.file.exists());self.assertEqual((self.source/'._01.flac').read_bytes(),b'AppleDouble')
        self.assertEqual((self.source/'.DS_Store').read_bytes(),b'Finder');self.assertTrue((hidden/'02.flac').is_file())
        self.assertEqual(self.lib.scanner.scan_status()['error_count'],0)

    def test_product_isrc_preview_uses_unindexed_scan_tags(self):
        from backend.library.sources import MORA_ISRC
        from metadata.test_track_meta import apple_response, apple_song
        audio=FLAC(self.file);audio['tracknumber']='1';audio[MORA_ISRC]='JPABC2512345';audio.save()
        with self.lib.database.connect() as c:c.execute('DELETE FROM tracks WHERE id=?',(self.old,))
        scan=self.scan();group=scan['groups'][0]
        self.assertNotIn('trackRows',group)
        song=apple_song('1','Song',1,isrc='USABC2512345');song['attributes']['durationInMillis']=1000
        with patch.object(self.svc.metadata.adapter('apple').client,'catalog',return_value=apple_response([song])):
            result=self.svc.fetch_metadata(dict(scanId=scan['id'],groupId=group['id'],provider='apple',url='123'))
        self.assertEqual(result['productTracks'],[dict(title='Song',isrc='USABC2512345')])
        self.assertEqual(result['isrcConflicts'],[dict(id=self.old,title='Song',disc=1,track=1,tagIsrc='JPABC2512345',remoteIsrc='USABC2512345')])

    def test_move_personal_data_and_companions(self):
        (self.source/'01.LRC').write_text('[00:00.00]hello');Image.new('RGB',(8,8),'red').save(self.source/'cover.jpg');(self.source/'notes.txt').write_text('retain')
        with self.lib.database.connect() as c: c.execute('UPDATE tracks SET added_at=123456 WHERE id=?',(self.old,))
        digest=hashlib.sha256(self.file.read_bytes()).hexdigest();self.lib.favorites.favorite(self.old,True);legacy_play(self.lib,self.old,1)
        playlist=self.lib.playlists.create_playlist('test')['id'];self.lib.playlists.add_items(playlist,[self.old]);item=self.lib.playlists.get(playlist)['items'][0]['item_id'];save_lyric_offset(self.lib,self.old,123)
        scan=self.scan();self.assertEqual(scan['groups'][0]['year'],'2020');plan=self.preview(scan);self.assertTrue(plan['ready'],plan)
        self.assertEqual(len(plan['groups'][0]['files']),3);self.assertTrue(self.file.exists());self.assertEqual(list(self.target.iterdir()),[])
        job=self.execute(plan);self.assertEqual(job['state'],'completed',job);folder='Artist - Album (2020) [Qobuz] [FLAC 16-44]';dest=self.target/folder/'01.flac';new=ident(self.t,folder+'/01.flac')
        self.assertEqual(hashlib.sha256(dest.read_bytes()).hexdigest(),digest);self.assertFalse(self.file.exists());self.assertTrue((self.source/'cover.jpg').exists());self.assertFalse((self.source/'01.LRC').exists());self.assertTrue((self.source/'notes.txt').exists());self.assertNotEqual((self.source/'cover.jpg').stat().st_ino,(dest.parent/'cover.jpg').stat().st_ino)
        self.assertEqual(self.lib.collections.state(),{'album_favorites':[],'favorites':[new],'counts':{new:1}});self.assertEqual(self.lib.playlists.get(playlist)['items'][0]['item_id'],item);self.assertEqual(self.lib.playlists.get(playlist)['items'][0]['id'],new);self.assertEqual(resolve(self.lib,new)['offset_ms'],123);self.assertEqual(resolve(self.lib,new)['lines'][0]['text'],'hello')
        with self.assertRaises(KeyError):self.lib.tracks.track(self.old)
        self.lib.scanner.scan();self.assertEqual(self.lib.maintenance.unavailable_tracks()['total'],0);self.assertEqual(self.lib.tracks.track(new)['source'],'Qobuz');self.assertEqual(self.lib.tracks.track(new)['added_at'],123456);self.assertEqual(self.lib.albums.albums()['items'][0]['added_at'],123456)
        with self.assertRaises(ValueError):self.svc.execute({'planId':plan['id']})

    def test_directory_labels_do_not_supply_source(self):
        audio=FLAC(self.file);del audio['comment'];audio.save()
        for label in ('QBZ','AMZ','Qobuz','Amazon Music'):
            folder=self.music/f'Album [{label}]';folder.mkdir()
            dest=folder/'01.flac';shutil.copy2(self.file,dest)
            scan=self.svc.scan({'library_id':self.r,'path':folder.name})
            group=scan['groups'][0];self.assertEqual(group['source'],'')
            self.assertFalse(self.preview(scan)['ready'])
            plan=self.preview(scan,{group['id']:{'source':'Qobuz'}})
            self.assertTrue(plan['ready'],plan)
            self.assertIn('[Qobuz]',plan['groups'][0]['folder'])
            audio=FLAC(dest);audio['comment']='https://music.amazon.co.jp/albums/id';audio.save()
            scan=self.svc.scan({'library_id':self.r,'path':folder.name})
            self.assertEqual(scan['groups'][0]['source'],'Amazon Music')

    def test_conflicts_stale_and_rollback(self):
        scan=self.scan();plan=self.preview(scan);dest=self.target/plan['groups'][0]['folder']/'01.flac';dest.parent.mkdir();dest.write_bytes(b'collision')
        with self.assertRaises(ValueError):self.svc.execute({'planId':plan['id']})
        self.assertEqual(dest.read_bytes(),b'collision');self.assertTrue(self.file.exists());dest.unlink()
        scan=self.scan();plan=self.preview(scan);os.utime(self.file,ns=(self.file.stat().st_atime_ns,self.file.stat().st_mtime_ns+1000000))
        with self.assertRaises(ValueError):self.svc.execute({'planId':plan['id']})
        scan=self.scan();plan=self.preview(scan);self.lib.favorites.favorite(self.old,True)
        with self.lib.database.connect() as c:c.execute("CREATE TRIGGER block_move BEFORE DELETE ON tracks BEGIN SELECT RAISE(ABORT,'rollback fixture'); END")
        job=self.execute(plan);self.assertEqual(job['state'],'failed');self.assertTrue(self.file.exists());self.assertFalse(dest.exists());self.assertEqual(self.lib.collections.state()['favorites'],[self.old]);self.assertEqual(self.lib.tracks.track(self.old)['available'],1)
        with self.lib.database.connect() as c:c.execute('DROP TRIGGER block_move')

    def test_json_rules_edit_delete_and_persist(self):
        settings=self.svc.get_settings({})
        self.assertTrue(self.svc.settings_path.is_file())
        self.assertEqual(json.loads(self.svc.settings_path.read_text()),settings)
        self.assertEqual(settings['rules'],initial_rules())
        settings['rules']=[r for r in settings['rules'] if r['source']!='Qobuz']
        self.svc.save_settings({'rules':settings['rules']})
        self.assertEqual(self.scan()['groups'][0]['source'],'')
        self.svc.save_settings({'rules':[]})
        self.assertEqual(self.svc.get_settings({})['rules'],[])
        self.assertEqual(self.scan()['groups'][0]['source'],'')
        self.assertEqual(set(self.svc.get_settings({})),{'rules'})
        reopened=AlbumOrganizer(self.lib);self.addCleanup(reopened.close)
        self.assertEqual(reopened.get_settings({}),{'rules':[]})
        self.assertEqual(json.loads(self.svc.settings_path.read_text()),{'rules':[]})

    def test_online_metadata_shared_context(self):
        audio=FLAC(self.file);audio[PRODUCT]='CAT';audio[TRACK]='T1';audio.save();self.lib.scanner.scan()
        album_id=self.lib.tracks.track(self.old)['album_id']
        scan=self.scan();scope={'scanId':scan['id'],'groupId':scan['groups'][0]['id']};album={'albumId':album_id,'field':'description'}
        manager=MetadataManager(self.lib)
        local=self.svc.metadata_context(scope)
        context=manager.metadata_context(album)
        self.assertEqual(context.pop('providers'),['apple','mora','qobuz','ototoy'])
        self.assertEqual(context['providerDetails'].pop()['role'], 'supplemental')
        self.assertEqual(dict(local,links={},preferredProvider='qobuz',providerDetails=local['providerDetails'],identifiers={}),dict(context,providers=local['providers']))
        for action, params in ((self.svc.search_metadata,dict(scope,provider='ototoy',keyword='Album')),
                               (self.svc.fetch_metadata,dict(scope,provider='ototoy',url='1266083'))):
            with self.assertRaises(ValueError): action(params)
        from backend.metadata.album import save_meta
        save_meta(self.lib,album_id,{'description':'ED'},{'description':'ototoy'},identifier_changes=normalize_links({'ototoy':'1266083'}, registry_for(self.lib.data)))
        self.assertNotIn('ototoy',self.svc.metadata_context(scope).get('links',{}))
        self.assertEqual(manager.metadata_context(album)['links']['ototoy'],'1266083')
        self.assertEqual(local['native']['catalogs'],['CAT']);self.assertEqual(local['native']['trackIds'],['T1'])
        for svc,context in ((self.svc,scope),(manager,album)):
            with patch.object(svc.metadata.adapter('apple'),'search',return_value=[{'title':'Album'}]) as search:
                self.assertEqual(svc.search_metadata(dict(context,provider='apple',keyword=' Artist Album ')),[{'title':'Album'}]);search.assert_called_once()
                self.assertEqual(search.call_args.args,('Artist Album',))
                self.assertEqual(len(search.call_args.kwargs['local']['trackRows']),1)
            with patch('backend.extensions.catalog.mora.candidate',return_value={'date':'2020','raw':'moraCallback({"dispStartDate":"2020","trackList":[]});'}) as candidate:
                url='https://mora.jp/package/123/CAT/'
                origin='online' if svc is self.svc else 'cache'
                result=svc.fetch_metadata(dict(context,provider='mora',url=url));self.assertEqual(result['date'],'2020');self.assertEqual(result['cacheOrigin'],origin);self.assertNotIn('release_date',result['meta']);self.assertEqual(result['albumFieldResults']['release_date']['reason'],'value_invalid')
                args,kwargs=candidate.call_args
                self.assertEqual(args[0],url)
                self.assertEqual(args[1]['native']['catalogs'],['CAT']);self.assertEqual(args[1]['native']['trackIds'],['T1'])
                self.assertEqual(len(args[1]['trackRows']),1)
                product = kwargs.pop('product')
                self.assertEqual(product.raw,result['raw'])
                self.assertEqual(kwargs,{} if origin=='online' else {'raw':'moraCallback({"dispStartDate":"2020","trackList":[]});'})
        with self.assertRaises(ValueError):self.svc.search_metadata(dict(scope,provider='unknown',keyword='test'))
        with self.assertRaises(KeyError):manager.metadata_context({'albumId':'missing','field':'description'})
        self.assertNotIn('qobuz.settings.get',self.svc.actions)
        self.assertNotIn('scan',manager.actions)

    def test_mora_search_uses_scan_time_flac_evidence(self):
        audio=FLAC(self.file)
        audio[MARKER]='10006001';audio[TRACK]='1234';audio[PRODUCT]='ABC-S01001';audio.save()
        scan=self.scan();scope={'scanId':scan['id'],'groupId':scan['groups'][0]['id']}
        url='https://mora.jp/package/123/ABC/'
        item=dict(packagePage=url,packageTitle='Album',artistName='Artist',packageTrack=1,
                  mediaFormatNo=15,bitPerSample='16',samplingFreq=44100,distPartNo='ABC')
        track=dict(item,materialNo=1234,distPartNo='ABC-S01001',trackTitle='Song',duration=1)
        payload=dict(data=dict(packageResult=dict(list=[item]),trackResult=dict(list=[track])))
        self.assertNotIn('trackRows',self.svc.metadata_context(scope))
        with patch.object(mora,'fetch_text',return_value=json.dumps(payload)) as fetch:
            result=self.svc.search_metadata(dict(scope,provider='mora',keyword='Album'))
            self.assertEqual(result[0]['match'],'exact');fetch.assert_called_once()
        self.assertEqual(self.svc.metadata_context(scope).get('links',{}),{})

    def test_organizer_reuses_confirmed_mora_product_and_cache(self):
        from backend.metadata.album import save_meta
        album_id=self.lib.tracks.track(self.old)['album_id']
        url='https://mora.jp/package/43000188/AICL04124B00Z/'
        save_meta(self.lib,album_id,{}, {},identifier_changes=normalize_links({'mora':url}, registry_for(self.lib.data)))
        scan=self.scan();scope={'scanId':scan['id'],'groupId':scan['groups'][0]['id']}
        self.assertEqual(self.svc.metadata_context(scope)['links'],{'mora':url})
        data={'title':'Album','artistName':'Artist','trackList':[{'title':'Song'}]}
        raw='moraCallback('+json.dumps(data)+');'
        with patch.object(mora,'metadata',return_value=(data,raw)) as network:
            params=dict(scope,provider='mora',url=url)
            first=self.svc.fetch_metadata(params);second=self.svc.fetch_metadata(params)
            self.assertEqual(first['cacheOrigin'],'online');self.assertEqual(second['cacheOrigin'],'cache');network.assert_called_once()
            self.svc.fetch_metadata(dict(params,refresh=True));self.assertEqual(network.call_count,2)
        # A different or unindexed group cannot inherit this album's link.
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET available=0 WHERE id=?",(self.old,))
        self.assertNotIn('links',self.svc.metadata_context(scope))

    def test_metadata_and_organizer_disable_independently(self):
        state=ExtensionState(self.lib.data/'test-extensions.json',{'organizer':AlbumOrganizer,'online_metadata_manager':MetadataManager},self.lib)
        album={'albumId':self.lib.tracks.track(self.old)['album_id'],'field':'description'}
        state.set_enabled('organizer',False)
        self.assertEqual(state.dispatch('online_metadata_manager','metadata.context',album)['album'],'Album')
        with self.assertRaises(KeyError):state.dispatch('organizer','scan',{})
        state.set_enabled('organizer',True);state.set_enabled('online_metadata_manager',False)
        self.assertIn('rules',state.dispatch('organizer','settings.get',{}))
        with self.assertRaises(KeyError):state.dispatch('online_metadata_manager','metadata.context',album)
        state.set_enabled('organizer',False)

    def test_cross_device_copy_path_and_settings(self):
        self.svc.save_settings({'rules':[dict(tag='COMMENT',op='starts_with',value='https://play.qobuz',source='Custom')]})
        reopened=AlbumOrganizer(self.lib);self.addCleanup(reopened.close);self.assertEqual(reopened.get_settings({})['rules'][0]['source'],'Custom')
        scan=self.scan();self.assertEqual(scan['groups'][0]['source'],'Custom');plan=self.preview(scan)
        # Simulate EXDEV even on a single-volume test machine; the real exclusive copy runs.
        with patch('backend.library.locations.os.link',side_effect=OSError(errno.EXDEV,'cross-device')):
            job=self.execute(plan)
        self.assertEqual(job['state'],'completed',job);self.assertFalse(self.file.exists())
        self.assertTrue((self.target/plan['groups'][0]['folder']/'01.flac').is_file())

    def test_mora_missing_year_and_mixed_disc(self):
        for name in ('CD1','CD2'):(self.source/name).mkdir()
        self.file.rename(self.source/'CD1'/'01.flac');shutil.copy2(self.source/'CD1'/'01.flac',self.source/'CD2'/'01.flac')
        for path in self.source.rglob('*.flac'):
            a=FLAC(path);a[MARKER]='10006001';a[PRODUCT]='CAT';a[TRACK]='T'+path.parent.name;a.save()
        scan=self.scan();self.assertEqual(len(scan['groups']),1);g=scan['groups'][0];self.assertEqual(g['native']['trackIds'],['TCD1','TCD2']);self.assertFalse(self.preview(scan)['ready']);plan=self.preview(scan,{g['id']:{'year':'2023'}});self.assertTrue(plan['ready'],plan);self.assertEqual({Path(x['target']).parent.name for x in plan['groups'][0]['files']},{'CD1','CD2'})

    def test_album_year_once_with_ten_different_track_catalogs(self):
        for i in range(1,11):
            path=self.source/f'{i:02}.flac'
            if i!=1: shutil.copy2(self.file,path)
            audio=FLAC(path)
            audio[MARKER]='10006001';audio[PRODUCT]=f'CAT{i}';audio[TRACK]=f'T{i}'
            audio['albumid']=f'ID{i}';audio['title']=f'Song {i}';audio.save()
        scan=self.scan();self.assertEqual(len(scan['groups']),1)
        group=scan['groups'][0];self.assertEqual(group['count'],10);self.assertEqual(len(group['native']['trackIds']),10);self.assertEqual(len(group['native']['catalogs']),10)
        self.assertEqual(group['year'],'');self.assertFalse(self.preview(scan)['ready'])
        plan=self.preview(scan,{group['id']:{'year':'2013'}})
        self.assertTrue(plan['ready'],plan);self.assertEqual(len(plan['groups']),1)
        self.assertEqual(len(plan['groups'][0]['files']),10)
        self.assertEqual({Path(f['target']).parent.name for f in plan['groups'][0]['files']},{'Artist - Album (2013) [mora] [FLAC 16-44]'})
        self.assertEqual(self.execute(plan)['state'],'completed')
        self.assertEqual(len(list(self.target.rglob('*.flac'))),10)

    def test_album_conflicting_source_requires_manual_confirmation(self):
        path=self.source/'02.flac';shutil.copy2(self.file,path)
        audio=FLAC(path);audio['comment']='https://music.amazon.com/albums/id';audio.save()
        scan=self.scan();self.assertEqual(len(scan['groups']),1)
        group=scan['groups'][0];self.assertEqual(group['count'],2);self.assertEqual(group['source'],'');self.assertEqual(group['year'],'')
        self.assertTrue(any('未识别' in warning for warning in group['warnings']))
        self.assertFalse(self.preview(scan)['ready'])
        plan=self.preview(scan,{group['id']:{'source':'Qobuz','year':'2020'}})
        self.assertTrue(plan['ready'],plan)

    def test_target_directory_replacement_and_symlink(self):
        scan=self.scan();plan=self.preview(scan);other=self.target.with_name('other');self.target.rename(other);self.target.mkdir()
        with self.assertRaises(ValueError):self.svc.execute({'planId':plan['id']})
        scan=self.scan();plan=self.preview(scan);(self.target/plan['groups'][0]['folder']).symlink_to(other,target_is_directory=True)
        self.assertFalse(self.preview(scan)['ready']);self.assertTrue(self.file.exists())

    def test_already_sorted_noop(self):
        scan=self.scan();plan=self.preview(scan);job=self.execute(plan);self.assertEqual(job['state'],'completed',job)
        scope=self.svc.scan({'library_id':self.t,'path':plan['groups'][0]['folder']});p=self.svc.preview({'scanId':scope['id'],'destination':scope['destination'],'edits':{}});self.assertTrue(p['ready']);self.assertTrue(all(f['unchanged'] for f in p['groups'][0]['files']));self.assertEqual(self.execute(p)['results'][0]['moved'],0)

    def test_unicode_directory_alias_is_unchanged(self):
        # Simulate macOS normalization-insensitive lookup on Linux. The actual
        # FLAC and directory are real; only lookup of the NFC alias is simulated.
        audio=FLAC(self.file);audio['album']='君が笑って仕舞えば';audio.save()
        folder='Artist - 君が笑って仕舞えば (2020) [Qobuz] [FLAC 16-44]'
        actual=self.music/unicodedata.normalize('NFD',folder)
        alias=self.music/folder
        self.assertNotEqual(actual,alias)
        self.source.rename(actual)
        track=actual/'01.flac';before=track.read_bytes()
        scan=self.svc.scan({'library_id':self.r,'path':actual.name})
        original_exists=Path.exists;original_samefile=Path.samefile;original_lexists=os.path.lexists
        def resolve_alias(path):
            path=Path(path)
            return actual/path.relative_to(alias) if path.is_relative_to(alias) else path
        with patch.object(Path,'exists',lambda p: original_exists(resolve_alias(p))), \
             patch.object(Path,'samefile',lambda p,q: original_samefile(resolve_alias(p),resolve_alias(q))), \
             patch('backend.library.locations.os.path.lexists',lambda p: original_lexists(resolve_alias(p))):
            plan=self.svc.preview({'scanId':scan['id'],'destination':scan['destination'],'edits':{}})
            self.assertTrue(plan['ready'],plan)
            self.assertTrue(plan['groups'][0]['files'][0]['unchanged'])
            self.assertEqual(self.execute(plan)['results'][0]['moved'],0)
        self.assertEqual(track.read_bytes(),before)
        self.assertFalse(alias.exists())

    def test_existing_distinct_hardlinks_remain_conflicts(self):
        plan=self.preview(self.scan());dest=self.target/plan['groups'][0]['folder']/'01.flac'
        dest.parent.mkdir();os.link(self.file,dest)
        self.assertTrue(self.file.samefile(dest));self.assertFalse(same_location(self.file,dest))
        other=self.source/'01.FLAC';os.link(self.file,other)
        self.assertFalse(same_location(self.file,other))
        other.unlink()
        blocked=self.preview(self.scan());self.assertFalse(blocked['ready']);self.assertIn('目标冲突',blocked['groups'][0]['error'])
        self.assertTrue(self.file.exists());self.assertTrue(dest.exists())

    def test_interrupted_job_record_retains_confirmed_paths(self):
        plan=self.preview(self.scan());job=self.execute(plan)
        self.assertEqual(job['state'],'completed')
        self.assertEqual(json.loads(self.svc.plan_path.read_text())['id'],plan['id'])
        record=json.loads(self.svc.job_path.read_text());record['state']='running'
        self.svc.job_path.write_text(json.dumps(record))
        reopened=AlbumOrganizer(self.lib);self.addCleanup(reopened.close)
        self.assertEqual(reopened.report({})['state'],'failed')
        self.assertIn('中断',reopened.report({})['error'])
        self.assertTrue((self.target/plan['groups'][0]['folder']/'01.flac').exists())

    def test_two_independent_releases_do_not_merge_silently(self):
        other=self.source/'other';other.mkdir();shutil.copy2(self.file,other/'02.flac')
        scan=self.scan();self.assertEqual(len(scan['groups']),2)
        self.assertFalse(self.preview(scan)['ready'])
        edits={scan['groups'][1]['id']:{'folder':'Different release'}}
        self.assertTrue(self.preview(scan,edits)['ready'])

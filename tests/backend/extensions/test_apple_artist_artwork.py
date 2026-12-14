import base64
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from PIL import Image
from backend.library.service import Library
from backend.extensions.apple_artist_artwork.service import AppleArtistArtwork, catalog_art, cdn_url, image_url, target_url, public_art
from backend.extensions.apple_catalog import BASE, API, token_expiry
from backend.extensions.state import ExtensionState
from backend.media.artist_artwork import MAX_BYTES, MAX_PIXELS

URL = 'https://is1-ssl.mzstatic.com/image/thumb/Music123/asset/{w}x{h}bb.jpg'
ARTIST = BASE+'/jp/artist/test/123'
ALBUM = BASE+'/us/album/test/456'

def png(size=(12, 8), fmt='PNG'):
    f = io.BytesIO()
    Image.new('RGB', size, 'red').save(f, fmt)
    return f.getvalue()

def catalog(kind='artist', aid='123', country='jp', name='Test', width=12, height=8):
    return {'data':[{'id':aid, 'type':kind+'s', 'attributes':{'name':name,'url':f'{BASE}/{country}/{kind}/test/{aid}', 'artwork':{'url':URL,'width':width,'height':height}}}]}

class AppleArtworkTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.path=Path(tmp.name)
        self.lib=Library(self.path/'data',self.path/'config.json')
        with self.lib.database.connect() as c:
            self.artist=self.lib.artists.ensure(c,'Local artist')
            self.other=self.lib.artists.ensure(c,'Other')
        self.service=AppleArtistArtwork(self.lib)

    def preview(self, url=ARTIST, data=None):
        with patch.object(self.service,'catalog',return_value=data or catalog()) as request:
            result=self.service.preview({'artistId':self.artist,'url':url})
        return result,request

    def test_urls_identity_and_host(self):
        self.assertEqual(target_url(ARTIST),('jp','artist','123'))
        self.assertEqual(target_url(ALBUM+'?i=99'),('us','album','456'))
        self.assertEqual(image_url(URL,3000,2000),'https://is1-ssl.mzstatic.com/image/thumb/Music123/asset/3000x2000bb-100.png')
        for url in ('http://is1.mzstatic.com/image/thumb/a/12x8bb.jpg','https://is1.mzstatic.com.evil.test/image/thumb/a/12x8bb.jpg','https://foo@is1.mzstatic.com/image/thumb/a/12x8bb.jpg','https://is1.mzstatic.com:8080/image/thumb/a/12x8bb.jpg','https://is1.mzstatic.com/other/12x8bb.jpg'):
            with self.assertRaises(ValueError):cdn_url(url)
        with self.assertRaises(ValueError):catalog_art(catalog(), 'us','artist','123')
        with self.assertRaises(ValueError):catalog_art(catalog(), 'jp','artist','124')
        with patch('backend.extensions.apple_artist_artwork.service.fetch') as request:
            with self.assertRaises(ValueError):self.service.preview({'artistId':self.artist,'url':'https://127.0.0.1/'})
            request.assert_not_called()

    def test_catalog_search_fallback_dedup(self):
        hit=catalog()['data'][0]
        data={'results':{'artists':{'data':[hit,hit,{'id':'wrong','type':'albums'}]}}}
        with patch.object(self.service,'catalog',return_value=data) as call:
            hits=self.service.search({'term':'テスト & A','country':'jp'})
        self.assertEqual(len(hits),1);self.assertEqual(hits[0]['id'],'123');self.assertEqual(hits[0]['url'],ARTIST)
        self.assertIn('term=%E3%83%86',call.call_args.args[1]);self.assertIn('types=artists',call.call_args.args[1])
        payload={'results':[{'wrapperType':'artist','artistId':123,'artistName':'Test'},{'wrapperType':'artist','artistId':123,'artistName':'Test'}]}
        with patch.object(self.service,'catalog',side_effect=ValueError('offline')),patch('backend.extensions.apple_artist_artwork.service.fetch',return_value=(json.dumps(payload).encode(),'')) as call:
            self.assertEqual(len(self.service.search({'term':'Test'})),1);self.assertIn('itunes.apple.com/search?',call.call_args.args[0])

    def test_preview_direct_and_album_and_public_unknown(self):
        result,request=self.preview(ALBUM,catalog('album','456','us'))
        self.assertEqual(request.call_args.args[:2],('us','albums/456'));self.assertTrue(result['previewId'])
        direct=image_url(URL,3000,2000)
        with patch.object(self.service,'catalog') as request:
            result=self.service.preview({'artistId':self.artist,'url':direct})
            request.assert_not_called()
        self.assertEqual((result['width'],result['height'],result['source']),(3000,2000,'direct'))
        self.assertIn('640x427',result['image'])
        html=f'<link rel="canonical" href="{ARTIST}"><meta property="og:image" content="{image_url(URL,1200,800)}">'
        with patch.object(self.service,'catalog',side_effect=ValueError('offline')),patch('backend.extensions.apple_artist_artwork.service.fetch',return_value=(html.encode(),ARTIST)):
            result=self.service.preview({'artistId':self.artist,'url':ARTIST})
        self.assertIsNone(result['width']);self.assertIsNone(result['previewId']);self.assertEqual(result['source'],'public')
        result,_=self.preview(data=catalog(width=10001,height=10000));self.assertIsNone(result['previewId'])

    def test_token_discovery_cache(self):
        enc=lambda v:base64.urlsafe_b64encode(json.dumps(v).encode()).decode().rstrip('=')
        token='.'.join((enc({'alg':'ES256'}),enc({'exp':time.time()+300}), 'signature'))
        html='<script src="https://evil.example/x.js"></script><link rel="modulepreload" href="https://js-cdn.music.apple.com/index.js">'
        with patch.dict(os.environ,{'AM_DEVELOPER_TOKEN':''}),patch('backend.extensions.apple_catalog.fetch',side_effect=[(html.encode(),BASE+'/jp'),(token.encode(),'')]) as call:
            self.assertEqual(self.service.get_token('jp',time.monotonic()+30),token)
            self.assertEqual(self.service.get_token('jp',time.monotonic()+30),token)
            self.assertEqual(call.call_count,2);self.assertIn('js-cdn.music.apple.com',call.call_args.args[0])
        self.assertGreater(token_expiry(token),time.time());self.assertEqual(token_expiry('bad'),0)

    def test_apply_original_and_preview_binding(self):
        result,_=self.preview();handle=result['previewId'];raw=png()
        with patch('backend.extensions.apple_artist_artwork.service.fetch') as request:
            with self.assertRaises(ValueError):self.service.apply({'artistId':self.other,'previewId':handle})
            request.assert_not_called()
        with patch('backend.extensions.apple_artist_artwork.service.fetch',side_effect=[(png(fmt='JPEG'),''),(raw,'')]) as request:
            self.assertEqual(self.service.apply({'artistId':self.artist,'previewId':handle}),{'ok':True})
        self.assertTrue(request.call_args_list[0].args[0].endswith('/12x8bb-100.png'))
        self.assertTrue(request.call_args_list[1].args[0].endswith('/12x8bb.png'))
        original,name=self.lib.artist_artwork.original(self.artist);self.assertEqual(original.read_bytes(),raw);self.assertEqual(name,'Test.png')
        with self.assertRaises(ValueError):self.service.apply({'artistId':self.artist,'previewId':handle})
        with self.assertRaises(KeyError):self.lib.artist_artwork.original(self.other)

    def test_failed_download_preserves_existing_and_disable_invalidates_preview(self):
        old=png((3,3));self.lib.artist_artwork.replace(self.artist,old,'old.png')
        result,_=self.preview();handle=result['previewId']
        with patch('backend.extensions.apple_artist_artwork.service.fetch',return_value=(png((6,4)),'')):
            with self.assertRaises(ValueError):self.service.apply({'artistId':self.artist,'previewId':handle})
        self.assertEqual(self.lib.artist_artwork.original(self.artist)[0].read_bytes(),old)
        self.service.close();self.assertFalse(self.service.previews)
        state=ExtensionState(self.path/'extensions.json',{'apple_artist_artwork':AppleArtistArtwork},self.lib)
        state.set_enabled('apple_artist_artwork',False)
        with self.assertRaises(KeyError):state.dispatch('apple_artist_artwork','artist.search',{'term':'Test'})
        state.set_enabled('apple_artist_artwork',True)
        self.assertEqual(state.available(),['apple_artist_artwork'])
        self.assertEqual(self.lib.artist_artwork.original(self.artist)[0].read_bytes(),old)

    def test_artist_limits_independent_and_large_png_original(self):
        from backend.media.artwork import MAX_BYTES as album_limit, cache_image
        self.assertEqual(MAX_BYTES,150*1024**2);self.assertEqual(MAX_PIXELS,100_000_000)
        self.assertEqual(album_limit,32*1024**2)
        # Uncompressed valid PNG above the old limit, not padding/trailing data.
        f=io.BytesIO();Image.new('RGB',(3400,3400),'red').save(f,'PNG',compress_level=0);raw=f.getvalue()
        self.assertGreater(len(raw),album_limit)
        self.assertEqual(cache_image(raw,self.lib.art),'')
        self.lib.artist_artwork.replace(self.artist,raw,'large.png')
        self.assertEqual(self.lib.artist_artwork.original(self.artist)[0].read_bytes(),raw)

import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from PIL import Image
import service as svc
from urllib.parse import urlsplit, parse_qs

# Test fixture only; the installed program has no default city.
TEST_LOCATION = {"name":"Lyon", "query":"Lyon", "country_code":"FR", "country":"France", "region":"Auvergne-Rhône-Alpes", "latitude":45.764, "longitude":4.8357, "timezone":"Europe/Paris", "resolved":True}


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.media = self.root / 'media'
        self.media.mkdir()
        self.photo = Image.new('RGB', (1600, 900), '#4a7384')
        out = io.BytesIO(); self.photo.save(out, 'JPEG'); self.raw_photo = out.getvalue()

    def tearDown(self): self.temp.cleanup()

    def png(self, size, color):
        out = io.BytesIO(); Image.new('RGBA', (size, size), color).save(out, 'PNG'); return out.getvalue()

    def test_kde_cache_and_credit(self):
        folder = self.root / 'plasma_engine_potd'; folder.mkdir()
        photo = folder / 'bing:1920:1080.jpeg'; self.photo.save(photo, 'JPEG')
        sidecar = photo.with_suffix('.json')
        sidecar.write_text(json.dumps({'title': 'Lac de test', 'author': 'Alsace (© Auteur Test)', 'infoUrl': 'https://www.bing.com/search?q=alsace'}))
        image, meta, stamp, raw = svc.local_bing(self.root)
        self.assertEqual(image.size, (1600, 900)); self.assertGreater(stamp, 0)
        with patch.object(svc, 'local_bing', return_value=(image, meta, stamp, raw)), patch.object(svc, 'fetch_json') as net:
            wall = svc.get_wallpaper(self.media)
        net.assert_not_called(); self.assertTrue(wall['local']); self.assertEqual(wall['title'], 'Lac de test')
        self.assertEqual(wall['description'], 'Alsace'); self.assertEqual(wall['credit'], '© Auteur Test')
        self.assertTrue((self.media / wall['image'].split('/')[-1]).exists())

    def test_legacy_and_no_false_attribution(self):
        folder = self.root / 'plasmashell' / 'plasma_engine_potd'; folder.mkdir(parents=True)
        self.photo.save(folder/'bing', 'JPEG')
        image, meta, stamp, raw = svc.local_bing(self.root)
        self.assertEqual(image.size, (1600, 900)); self.assertEqual(meta, {})
        with patch.object(svc, 'local_bing', return_value=(image, meta, stamp, raw)), patch.object(svc, 'fetch_json', return_value={'images': [{'title': 'Not our image'}]}), patch.object(svc, 'match_bing', return_value=None):
            info = svc.get_wallpaper(self.media)
        self.assertTrue(info['local']); self.assertEqual(info['title'], ''); self.assertIn('pas disponibles', info['notice'])

    def test_bing_fallback(self):
        data = {'images': [{'title': 'Test Bing', 'copyright': 'Lieu (© Test)', 'urlbase': '/th?id=OHR.Fake'}]}
        with patch.object(svc,'local_bing',return_value=(None,{},0,None)), patch.object(svc,'fetch_json',return_value=data), patch.object(svc,'bing_image',return_value=(self.photo,self.raw_photo)):
            wall = svc.get_wallpaper(self.media)
        self.assertFalse(wall['local']); self.assertIn('non vérifié',wall['notice']); self.assertEqual(wall['title'],'Test Bing'); self.assertEqual(wall['original'],'')

    def test_original_download_exact_and_no_overwrite(self):
        path = svc.thumb(self.photo, self.media)
        original = svc.cache_original(self.media, path, self.raw_photo)
        wall = {'image':path,'original':original,'local':True,'title':'Lac d’été / magnifique','updated':int(time.time())}
        folder = self.root / 'downloads'
        result = svc.save_download(self.root,wall,path,folder)
        target = folder/result['filename']
        self.assertEqual(target.read_bytes(),self.raw_photo)
        with Image.open(target) as im: self.assertEqual(im.size,(1600,900))
        self.assertTrue(svc.save_download(self.root,wall,path,folder)['already_exists'])
        target.write_bytes(b'other content')
        next_result = svc.save_download(self.root,wall,path,folder)
        self.assertNotEqual(next_result['filename'],target.name)
        self.assertEqual(target.read_bytes(),b'other content')
        self.assertRaises(ValueError,svc.save_download,self.root,wall,'/media/other.jpg',folder)
        self.assertRaises(ValueError,svc.save_download,self.root,{**wall,'local':False},path,folder)

    def test_no_default_city_even_migration(self):
        config=svc.load_location_config(self.root/'does-not-exist.json')
        self.assertEqual(config,{'query':'','country_code':''})
        with patch.object(svc,'fetch_json') as network:
            with self.assertRaisesRegex(ValueError,'Ville à configurer'): svc.resolve_location(config,self.root/'resolved.json')
        network.assert_not_called()
        cache=self.root/'cache';state=svc.State(cache/'state.json');state.update('wallpaper',value={'title':'Image'})
        state.update('weather',value={'temp':12});state.update('radar',value={'frames':[{'time':1}]})
        service=svc.DataService(cache,config)
        status=service.state.get()
        self.assertEqual(status['weather'],{});self.assertEqual(status['radar'],{})
        self.assertEqual(status['wallpaper']['title'],'Image');self.assertEqual(status['location']['name'],'Ville à configurer')

    def test_geocoding_and_cached_location(self):
        config={'query':'Lyon','country_code':'FR'}
        fixture={'results':[{'name':'Lyon','country_code':'US','latitude':30,'longitude':-88},
                           {'name':'Lyon','country_code':'FR','country':'France','admin1':'Auvergne-Rhône-Alpes','latitude':45.764,'longitude':4.8357,'timezone':'Europe/Paris','feature_code':'PPLA'}]}
        with patch.object(svc,'fetch_json',return_value=fixture) as fetch:
            loc=svc.resolve_location(config,self.root/'resolved.json')
        params=parse_qs(urlsplit(fetch.call_args.args[0]).query)
        self.assertEqual(params['countryCode'],['FR']);self.assertEqual(loc['longitude'],4.8357)
        with patch.object(svc,'fetch_json') as fetch:
            self.assertEqual(svc.resolve_location(config,self.root/'resolved.json'),loc)
        fetch.assert_not_called()

    def test_postcode_and_invalid_city_no_fallback(self):
        fixture={'results':[{'name':'Paris','country_code':'FR','postcodes':['75001'],'latitude':48.86,'longitude':2.35,'timezone':'Europe/Paris','feature_code':'PPLC'}]}
        with patch.object(svc,'fetch_json',return_value=fixture):
            loc=svc.resolve_location({'query':'75001','country_code':'FR'},self.root/'resolved.json')
            self.assertEqual(loc['name'],'Paris')
            with self.assertRaisesRegex(ValueError,'Ville introuvable'): svc.resolve_location({'query':'Nonexistent','country_code':'FR'},self.root/'resolved.json')

    def test_city_change_clears_weather_radar_only(self):
        path=self.root/'state.json';state=svc.State(path)
        first={'query':'Lyon','country_code':'FR'};second={'query':'Tokyo','country_code':'JP'}
        state.configure_location(first);state.update('wallpaper',value={'title':'Image'});state.update('weather',value={'temp':7});state.update('radar',value={'frames':[{'time':1}]})
        state.configure_location(second);data=state.get()
        self.assertEqual(data['weather'],{});self.assertEqual(data['radar'],{});self.assertEqual(data['wallpaper']['title'],'Image');self.assertEqual(data['location']['name'],'Tokyo')

    def test_weather_url_and_radar_coordinates_follow_city(self):
        tokyo={**TEST_LOCATION,'name':'Tokyo','latitude':35.6762,'longitude':139.6503,'timezone':'Asia/Tokyo'}
        params=parse_qs(urlsplit(svc.weather_url(tokyo)).query)
        self.assertEqual(params['latitude'],['35.6762']);self.assertEqual(params['longitude'],['139.6503']);self.assertEqual(params['timezone'],['Asia/Tokyo'])
        self.assertNotEqual(svc.viewport(tokyo),svc.viewport(TEST_LOCATION))
        self.assertEqual(svc.frame_time(1797279000,tokyo),'05:10')
        # Date-line city wraps tile X to legal world range.
        edge={**tokyo,'longitude':179.99};calls=[]
        svc.assemble(512,lambda x,y:(calls.append((x,y)) or Image.new('RGBA',(512,512))),edge)
        self.assertTrue(all(0<=x<128 and 0<=y<128 for x,y in calls))

    def test_weather(self):
        data={'current':{'temperature_2m':7.3,'apparent_temperature':4.8,'weather_code':61,'is_day':0,'time':'2026-12-14T20:00'},'daily':{'time':['2026-12-14'],'temperature_2m_min':[3],'temperature_2m_max':[8],'precipitation_probability_max':[80],'weather_code':[61]}}
        with patch.object(svc,'fetch_json',return_value=data): weather=svc.get_weather(TEST_LOCATION)
        self.assertEqual(weather['condition'],'Pluie');self.assertEqual(weather['days'][0]['rain'],80);self.assertEqual(weather['temp'],7.3)

    def test_map_projection(self):
        x,y=svc.world_point(TEST_LOCATION["latitude"],TEST_LOCATION["longitude"]);left,top=svc.viewport(TEST_LOCATION)
        self.assertAlmostEqual(x-left, svc.WIDTH/2, delta=0.51);self.assertAlmostEqual(y-top,svc.HEIGHT/2,delta=.51)
        self.assertGreaterEqual(len(svc.tile_indices(512,TEST_LOCATION)),2)
        image=svc.assemble(512,lambda x,y: Image.new('RGBA',(512,512),(x,y,20,255)),TEST_LOCATION)
        expected=(int(x)//512,int(y)//512,20,255)
        self.assertEqual(image.getpixel((svc.WIDTH//2,svc.HEIGHT//2)),expected)

    def test_osm_cache(self):
        with patch.object(svc,'fetch',return_value=(self.png(256,(240,240,240,255)),{'Cache-Control':'max-age=604800','ETag':'abc'})) as net:
            a=svc.osm_tile(self.root,132,88);b=svc.osm_tile(self.root,132,88)
        self.assertEqual(a.tobytes(),b.tobytes());self.assertEqual(net.call_count,1)

    def test_radar_timeline_only_past(self):
        data={'host':'https://tilecache.rainviewer.com','radar':{'past':[{'time':120,'path':'/v2/radar/752417733c97'},{'time':60,'path':'/v2/radar/60'},{'time':90,'path':'/v2/radar/../../invalid'}],'nowcast':[{'time':180,'path':'/v2/radar/180'}]}}
        host,frames=svc.radar_timeline(data);self.assertEqual(len(frames),2);self.assertEqual(frames[0][0],60);self.assertEqual(frames[1][1],'/v2/radar/752417733c97')
        data['host']='https://evil.example';self.assertRaises(ValueError,svc.radar_timeline,data)

    def test_rainviewer_current_response(self):
        paths = ['752417733c97','80a7c85ff431','d84bb4276373','26f0b8a5e193','7c35f499d8fe','a8679fd01baa','331f12e5a502','8c8dfe01a23f','fde1cd87fafb','b976a00fe9d8','b279b05d631e','a3227134141f','6c5726a88aba']
        data={'version':'2.0','host':'https://tilecache.rainviewer.com','radar':{'past':[{'time':1797271800+i*600,'path':'/v2/radar/'+p} for i,p in enumerate(paths)],'nowcast':[]}}
        _, frames=svc.radar_timeline(data)
        self.assertEqual(len(frames),13)
        self.assertEqual(frames[-1],(1797279000,'/v2/radar/6c5726a88aba'))

    def test_radar_composites(self):
        data={'host':'https://tilecache.rainviewer.com','radar':{'past':[{'time':60,'path':'/v2/radar/60'},{'time':120,'path':'/v2/radar/120'}]}}
        base=Image.new('RGBA',(svc.WIDTH,svc.HEIGHT),(20,30,40,255))
        with patch.object(svc,'fetch_json',return_value=data),patch.object(svc,'get_basemap',return_value=(base,'a'*12,'/media/map-'+'a'*12+'.png')),patch.object(svc,'radar_tile',side_effect=lambda cache,host,path,stamp,x,y:Image.new('RGBA',(512,512),(0,stamp,180,120))):
            radar=svc.get_radar(self.root,self.media,location=TEST_LOCATION)
        self.assertEqual([x['time'] for x in radar['frames']],[60,120]);self.assertEqual(len(list(self.media.glob('radar-*.png'))),2)
        self.assertNotEqual((self.media/radar['frames'][0]['image'].split('/')[-1]).read_bytes(),(self.media/radar['frames'][1]['image'].split('/')[-1]).read_bytes())

    def test_map_fallback_still_renders_radar(self):
        data={'host':'https://tilecache.rainviewer.com','radar':{'past':[{'time':60,'path':'/v2/radar/752417733c97'}]}}
        with patch.object(svc,'fetch_json',return_value=data),patch.object(svc,'get_basemap',side_effect=OSError('OSM unavailable')),patch.object(svc,'radar_tile',return_value=Image.new('RGBA',(512,512),(0,90,180,120))):
            radar=svc.get_radar(self.root,self.media,location=TEST_LOCATION)
        self.assertEqual(radar['map_source'],'schematic'); self.assertEqual(len(radar['frames']),1)
        self.assertTrue((self.media/radar['frames'][0]['image'].split('/')[-1]).exists())

    def test_state_last_known_data(self):
        state=svc.State(self.root/'state.json');state.update('weather',value={'temp':5});state.update('weather',error='Indisponible')
        reloaded=svc.State(self.root/'state.json').get();self.assertEqual(reloaded['weather']['temp'],5);self.assertEqual(reloaded['errors']['weather'],'Indisponible')

    def test_refresh_first_request_on_recent_boot(self):
        service = svc.DataService(self.root/'recent-boot-cache', {'query':'','country_code':''})
        with patch.object(svc.time, 'monotonic', side_effect=[0, 119.9, 120, 239.9, 240]):
            self.assertTrue(service.request_refresh())
            self.assertTrue(all(event.is_set() for event in service.events.values()))
            for event in service.events.values(): event.clear()
            self.assertFalse(service.request_refresh())
            self.assertTrue(all(not event.is_set() for event in service.events.values()))
            self.assertTrue(service.request_refresh())
            self.assertFalse(service.request_refresh())
            self.assertTrue(service.request_refresh())

    def test_local_http_and_path_protection(self):
        service=svc.DataService(self.root/'test-cache');service.state.update('weather',value={'temp':7})
        server=svc.LimitedServer(('127.0.0.1',0),svc.Handler);server.data_service=service;server.token='a'*64
        auth={svc.TOKEN_HEADER:server.token}
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base='http://127.0.0.1:'+str(server.server_port)
        def expect_denied(path, headers=None, data=None, code=403):
            with self.assertRaises(HTTPError) as err: urlopen(Request(base+path,headers=headers or {},data=data))
            self.assertEqual(err.exception.code,code)
        try:
            for path in ('/state','/health'):
                expect_denied(path)
                expect_denied(path,{svc.TOKEN_HEADER:'b'*64})
            with urlopen(Request(base+'/state',headers=auth)) as r: self.assertEqual(json.load(r)['weather']['temp'],7)
            expect_denied('/media/../../etc/passwd',auth,code=404)
            expect_denied('/state',{**auth,'Host':'evil.example'})
            expect_denied('/state',{**auth,'Origin':'https://evil.example'})
            expect_denied('/refresh',{'X-Widget-Refresh':'1'},b'')
            expect_denied('/refresh',auth,b'')
            req=Request(base+'/refresh',data=b'',headers={**auth,'X-Widget-Refresh':'1'})
            with urlopen(req) as r: self.assertTrue(json.load(r)['requested'])
            with urlopen(req) as r: self.assertFalse(json.load(r)['requested'])
            image = svc.thumb(self.photo, service.media)
            original = svc.cache_original(service.media,image,self.raw_photo)
            service.state.update('wallpaper',value={'image':image,'original':original,'local':True,'title':'Test'})
            expect_denied(image,auth,code=404)
            payload = json.dumps({'image':image}).encode()
            expect_denied('/download',{'X-Widget-Download':'1'},payload)
            with patch.object(svc,'download_directory',return_value=self.root/'downloads'):
                req=Request(base+'/download',data=payload,headers={**auth,'X-Widget-Download':'1','Content-Type':'application/json'})
                with urlopen(req) as r: result=json.load(r)
            self.assertEqual((self.root/'downloads'/result['filename']).read_bytes(),self.raw_photo)
        finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()

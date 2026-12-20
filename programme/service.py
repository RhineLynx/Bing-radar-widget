#!/usr/bin/env python3
"""Local data service for the configurable Bing & Radar Plasma widget."""
import argparse
import copy
import hashlib
import io
import json
import logging
import math
import os
import re
import subprocess
import unicodedata
import threading
import tempfile
from collections import deque
import time
import ctypes
import resource
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin, urlsplit
from security import VERSION, TOKEN_HEADER, authorized, open_https, read_token, validate_url
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PIL import Image, ImageDraw, ImageFont, ImageOps

PORT = 17844
HOST = '127.0.0.1'
EMPTY_QUERY = {'query': '', 'country_code': ''}
LOCATION_CONFIG = Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'bing-radar-widget' / 'location.json'
TOKEN_PATH = LOCATION_CONFIG.parent / 'access-token'
GEOCODING_URL = 'https://geocoding-api.open-meteo.com/v1/search' 
WIDTH, HEIGHT = 640, 400
OSM_Z, RADAR_Z = 8, 7
CACHE_HOME = Path(os.environ.get('XDG_CACHE_HOME', str(Path.home() / '.cache')))
CACHE = CACHE_HOME / 'bing-radar-widget'
ORIGINAL_RE = re.compile(r'original-[0-9a-f]{16}\.(?:jpg|png|webp)\Z')
MEDIA_RE = re.compile(r'(?:wallpaper-[0-9a-f]{16}\.jpg|map-[0-9a-f]{12}\.png|radar-[0-9]+-[0-9a-f]{12}\.png)\Z')
BING_URL = 'https://www.bing.com/HPImageArchive.aspx?format=js&idx=0&n=8&mkt=fr-FR'
RADAR_URL = 'https://api.rainviewer.com/public/weather-maps.json'
WEATHER_API = 'https://api.open-meteo.com/v1/forecast'
LOG = logging.getLogger('bing-radar-widget')
Image.MAX_IMAGE_PIXELS = 32_000_000
warnings.simplefilter("error", Image.DecompressionBombWarning)


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
        except Exception:
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, data):
    atomic_write(path, json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))


def read_json(path):
    try:
        with path.open('rb') as f:
            raw = f.read(2_000_001)
        if len(raw) > 2_000_000:
            return {}
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except (OSError, UnicodeError, ValueError):
        return {}


# Stay below RainViewer's advertised 100 requests per IP per minute.
RADAR_THROTTLE = threading.Lock()
RADAR_REQUESTS = deque()

def throttle_radar(url):
    if urlsplit(url).hostname not in ('api.rainviewer.com','tilecache.rainviewer.com'): return
    with RADAR_THROTTLE:
        while True:
            now = time.monotonic()
            while RADAR_REQUESTS and now - RADAR_REQUESTS[0] >= 60:
                RADAR_REQUESTS.popleft()
            if len(RADAR_REQUESTS) < 70:
                RADAR_REQUESTS.append(now)
                return
            time.sleep(max(.1, 60 - (now - RADAR_REQUESTS[0])))

def fetch(url, *, limit=6_000_000, headers=None, timeout=12):
    validate_url(url)
    throttle_radar(url)
    with open_https(url, headers=headers, timeout=timeout) as response:
        validate_url(response.geturl())
        content = response.read(limit + 1)
        if len(content) > limit:
            raise ValueError('Réponse trop volumineuse')
        return content, response.headers


def fetch_json(url):
    result = json.loads(fetch(url, limit=1_000_000)[0])
    if not isinstance(result, dict):
        raise ValueError('JSON inattendu')
    return result


def normalize_name(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value)).casefold() if not unicodedata.combining(c)).strip()


def load_location_config(path=LOCATION_CONFIG):
    # On a package upgrade the installer creates this configuration. Defaults only
    # apply when the configuration file is absent, not for unrecognized cities.
    raw = read_json(path)
    if not raw and not path.exists(): return dict(EMPTY_QUERY)
    query = ' '.join(str(raw.get('query', '')).split())[:160]
    country = str(raw.get('country_code', '')).strip().upper()
    if (query and len(query) < 2) or (country and not re.fullmatch(r'[A-Z]{2}', country)):
        raise ValueError('Ville ou pays invalide : ouvrez Configurer Bing & Radar')
    config = {'query': query, 'country_code': country}
    selected = raw.get('selected')
    if query and isinstance(selected, dict) and valid_coordinates(selected) and string(selected.get('name'), 160):
        config['selected'] = selected
    return config


def location_key(config):
    selected = config.get('selected', {})
    coords = '' if not selected else repr((selected.get('latitude'), selected.get('longitude'), selected.get('name'), selected.get('timezone')))
    return hashlib.sha256((normalize_name(config['query']) + '|' + config['country_code'] + '|' + coords).encode()).hexdigest()[:20]


def valid_coordinates(value):
    try:
        lat, lon = value['latitude'], value['longitude']
        return isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and math.isfinite(lat) and math.isfinite(lon) and -85.0511 < lat < 85.0511 and -180 <= lon <= 180
    except (KeyError, TypeError): return False


def geocoding_candidates(config):
    params = {'name': config['query'], 'count': 50, 'language': 'fr', 'format': 'json'}
    if config['country_code']: params['countryCode'] = config['country_code']
    data = fetch_json(GEOCODING_URL + '?' + urlencode(params))
    name = normalize_name(config['query'].split(',')[0])
    candidates = []
    for result in data.get('results', []):
        if not isinstance(result, dict) or not valid_coordinates(result): continue
        if config['country_code'] and result.get('country_code', '').upper() != config['country_code']: continue
        if not string(result.get('name'), 160): continue
        # Don't silently substitute a different city because the entered name is misspelled.
        exact = normalize_name(result.get('name', '')) == name
        postcode = name in [normalize_name(v) for v in result.get('postcodes', [])]
        if exact or postcode: candidates.append(result)
    if not candidates:
        raise ValueError('Ville introuvable : vérifiez son nom, son code postal et le pays.')
    return candidates


def resolve_location(config, cache_file):
    key = location_key(config)
    cached = read_json(cache_file)
    if cached.get('key') == key and cached.get('resolved') and valid_coordinates(cached):
        return cached
    if not config['query']:
        raise ValueError('Ville à configurer : ouvrez Configurer Bing & Radar')
    candidates = [config['selected']] if config.get('selected') and valid_coordinates(config['selected']) else geocoding_candidates(config)
    # The provider orders results by relevance. Prefer populated places and
    # preserve the order among those; the city/region and country are shown.
    selected = next((v for v in candidates if str(v.get('feature_code','')).startswith('PPL')), candidates[0])
    zone = string(selected.get('timezone'),100) or 'UTC'
    try: ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError): zone = 'UTC'
    location = {'query': config['query'], 'country_code': config['country_code'],
                'name': string(selected['name'], 160), 'country': string(selected.get('country'), 100),
                'region': string(selected.get('admin1'), 100), 'latitude': selected['latitude'],
                'longitude': selected['longitude'], 'timezone': zone, 'resolved': True}
    location['key'] = key
    write_json(cache_file, location)
    return location


def weather_url(location):
    return WEATHER_API + '?' + urlencode({
        'latitude': location['latitude'], 'longitude': location['longitude'],
        'current': 'temperature_2m,weather_code,is_day,apparent_temperature',
        'daily': 'temperature_2m_min,temperature_2m_max,precipitation_probability_max,weather_code',
        'timezone': location.get('timezone', 'auto'), 'forecast_days': 3,
    })


def frame_time(stamp, location):
    try: tz = ZoneInfo(location.get('timezone', 'UTC'))
    except (ZoneInfoNotFoundError, ValueError): tz = timezone.utc
    return datetime.fromtimestamp(stamp, tz=tz).strftime('%H:%M')


def safe_url(value):
    if not isinstance(value, str) or not value.strip():
        return ''
    url = urljoin('https://www.bing.com/', value.strip())
    if url.startswith('http://www.bing.com/'):
        url = 'https://' + url[7:]
    parts = urlsplit(url)
    try:
        return validate_url(url) if parts.hostname in ('www.bing.com','bing.com','th.bing.com','cn.bing.com') else ''
    except ValueError:
        return ''


def string(value, maximum=400):
    return ' '.join(value.split())[:maximum] if isinstance(value, str) else ''


def fields(data):
    # KDE versions have serialized the POTD properties in slightly different ways.
    if not isinstance(data, dict):
        return {}
    flattened = {str(k).lower().replace('_', ''): v for k, v in data.items()}
    for key in ('metadata', 'info', 'image', 'data'):
        if isinstance(flattened.get(key), dict):
            flattened.update(fields(flattened[key]))
    return flattened


def extract_wallpaper(data):
    f = fields(data)
    title = string(f.get('title') or f.get('name'), 180)
    copyright_text = string(f.get('copyright') or f.get('author') or f.get('credit'), 500)
    caption = string(f.get('description') or f.get('caption') or f.get('location'), 500)
    # Bing copyright usually contains the location first, then the photographer/agency.
    split = re.match(r'^(.*?)\s*\((©[^)]*)\)\s*$', copyright_text)
    if split:
        caption = caption or split.group(1).strip()
        copyright_text = split.group(2).strip()
    return {'title': title, 'description': caption, 'credit': copyright_text,
            'link': safe_url(f.get('infourl') or f.get('copyrightlink') or f.get('informationurl') or f.get('link'))}


def local_bing(cache_home=CACHE_HOME):
    candidates = []
    for folder in (cache_home / 'plasma_engine_potd', cache_home / 'plasmashell' / 'plasma_engine_potd'):
        if not folder.is_dir():
            continue
        for path in folder.glob('bing*'):
            if path.name.endswith(('.json', '.tmp')) or not path.is_file() or path.suffix.lower() not in ('', '.jpg', '.jpeg', '.png', '.webp'):
                # Old KDE names can contain colons but no suffix.
                continue
            try:
                stat = path.stat()
                if 1000 < stat.st_size <= 32_000_000 and not path.is_symlink():
                    candidates.append((stat.st_mtime, path))
            except OSError:
                continue
    for mtime, path in sorted(candidates, reverse=True):
        try:
            raw = path.read_bytes()
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                image = im.convert('RGB')
        except (OSError, ValueError):
            continue
        meta = {}
        for sidecar in (path.with_suffix('.json'), Path(str(path) + '.json')):
            # Refuse stale metadata rather than claim that another image is current.
            if sidecar.is_file() and abs(sidecar.stat().st_mtime - mtime) < 12 * 3600:
                meta = read_json(sidecar)
                if meta:
                    break
        return image, meta, int(mtime), raw
    return None, {}, 0, None


def thumb(image, media):
    output = io.BytesIO()
    ImageOps.fit(image.convert('RGB'), (900, 350), method=Image.Resampling.LANCZOS).save(output, 'JPEG', quality=89, optimize=True)
    content = output.getvalue()
    name = 'wallpaper-' + hashlib.sha256(content).hexdigest()[:16] + '.jpg'
    if not (media / name).is_file():
        atomic_write(media / name, content)
    return '/media/' + name


def bing_image(entry, size='800x480', with_payload=False):
    base = entry.get('urlbase')
    if isinstance(base, str) and base:
        url = safe_url(base + '_' + size + '.jpg')
    else:
        url = safe_url(entry.get('url'))
    if urlsplit(url).hostname not in ('www.bing.com', 'bing.com', 'th.bing.com', 'cn.bing.com'):
        raise ValueError('Adresse Bing inattendue')
    data = fetch(url, limit=10_000_000)[0]
    with Image.open(io.BytesIO(data)) as im:
        image = im.convert('RGB')
    return (image, data) if with_payload else image


def cache_original(media, image_path, raw):
    if not raw: return ''
    with Image.open(io.BytesIO(raw)) as im:
        extension = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}.get(im.format)
        if not extension: return ''
    name = 'original-' + hashlib.sha256(raw).hexdigest()[:16] + '.' + extension
    if not ORIGINAL_RE.fullmatch(name): return ''
    target = media.parent / 'originals' / name
    if not target.exists(): atomic_write(target, raw)
    return name


def download_directory():
    # Respect KDE/XDG's chosen directory, including localized names.
    try:
        result = subprocess.run(['xdg-user-dir', 'DOWNLOAD'], capture_output=True, text=True, timeout=3, check=True)
        value = result.stdout.strip()
        if value and Path(value).is_absolute(): return Path(value)
    except (OSError, ValueError, subprocess.SubprocessError): pass
    for folder in (Path.home() / 'Téléchargements', Path.home() / 'Downloads'):
        if folder.is_dir(): return folder
    return Path.home() / 'Downloads'


def save_download(cache, wallpaper, requested_image, directory=None):
    if wallpaper.get('local') is not True: raise ValueError('Seule l’image déjà présente dans le cache KDE peut être enregistrée')
    if wallpaper.get('image') != requested_image: raise ValueError('Image modifiée : réessayez')
    name = wallpaper.get('original', '')
    if not ORIGINAL_RE.fullmatch(name): raise ValueError('Image originale indisponible')
    raw = (cache / 'originals' / name).read_bytes()
    destination = directory if directory is not None else download_directory()
    destination.mkdir(parents=True, exist_ok=True)
    title = string(wallpaper.get('title'), 90) or 'Image-du-jour'
    title = unicodedata.normalize('NFKD', title).encode('ascii', 'ignore').decode()
    title = re.sub(r'[^A-Za-z0-9]+', '-', title).strip('-')[:72] or 'Image-du-jour'
    stamp = datetime.fromtimestamp(wallpaper.get('wallpaper_time') or wallpaper.get('updated') or time.time()).strftime('%Y-%m-%d')
    stem = f'Bing-{stamp}-{title}'
    ext = Path(name).suffix
    for i in range(1, 1000):
        target = destination / (stem + (f'-{i}' if i > 1 else '') + ext)
        try:
            with target.open('xb') as f: f.write(raw)
            return {'filename': target.name, 'directory': str(destination), 'already_exists': False}
        except FileExistsError:
            try:
                if target.is_file() and not target.is_symlink() and target.stat().st_size == len(raw) and target.read_bytes() == raw:
                    return {'filename': target.name, 'directory': str(destination), 'already_exists': True}
            except OSError: pass
    raise ValueError('Trop de fichiers portant ce nom')


def dhash(image):
    grey = ImageOps.fit(image.convert('L'), (9, 8), method=Image.Resampling.LANCZOS)
    pixels = list(grey.getdata())
    return sum(int(pixels[y * 9 + x] > pixels[y * 9 + x + 1]) << (y * 8 + x)
               for y in range(8) for x in range(8))


def match_bing(image, entries):
    target = dhash(image)
    for item in entries[:4]:
        try:
            sample = bing_image(item, '1920x1080')
            # Very conservative: no attribution if the cached wallpaper is different.
            if (target ^ dhash(sample)).bit_count() <= 5:
                return item
        except (OSError, ValueError):
            continue
    return None


def get_wallpaper(media, previous=None):
    image, meta, mtime, raw = local_bing()
    if image is not None:
        potd = extract_wallpaper(meta)
        path = thumb(image, media)
        original = cache_original(media, path, raw)
        if not potd['title']:
            # Cache the confirmed match; avoid repeatedly downloading a week's images.
            if previous and previous.get('image') == path and previous.get('title') and previous.get('matched_bing'):
                potd = {key: previous.get(key, '') for key in ('title', 'description', 'credit', 'link')}
                matched = True
            elif previous and previous.get('image') == path and time.time() - previous.get('match_checked', 0) < 3600:
                matched = False
            else:
                matched = False
                try:
                    entries = fetch_json(BING_URL).get('images', [])
                    found = match_bing(image, entries)
                    if found:
                        potd = extract_wallpaper(found)
                        matched = True
                except (OSError, ValueError, TypeError):
                    pass
            checked = previous.get('match_checked', 0) if previous and previous.get('image') == path and time.time() - previous.get('match_checked', 0) < 3600 else int(time.time())
        else:
            matched, checked = False, 0
        return {**potd, 'image': path, 'original': original, 'source': 'Cache de KDE Plasma',
                'notice': '' if potd['title'] else 'Les détails de cette image ne sont pas disponibles.',
                'local': True, 'matched_bing': matched, 'match_checked': checked,
                'wallpaper_time': mtime, 'updated': int(time.time())}
    # Only use Bing's daily feed if KDE's image is absent; identify it as a fallback.
    if previous and previous.get('local') is False and time.time() - previous.get('updated', 0) < 3600 and isinstance(previous.get('image'),str):
        name = previous['image'].removeprefix('/media/')
        if MEDIA_RE.fullmatch(name) and (media / name).is_file():
            return {**previous,'original':''}
    items = fetch_json(BING_URL).get('images')
    if not isinstance(items, list) or not items or not isinstance(items[0], dict):
        raise ValueError('Image Bing non disponible')
    item = items[0]
    image, raw = bing_image(item, '800x480', with_payload=True)
    path = thumb(image, media)
    return {**extract_wallpaper(item), 'image': path, 'original': '', 'local': False,
            'source': 'Bing France', 'notice': 'Aperçu Bing ; fond KDE non vérifié. Enregistrement depuis le cache KDE uniquement.',
            'updated': int(time.time()), 'date': string(item.get('startdate'), 12)}


def weather_text(code, daylight=True):
    code = int(code) if isinstance(code, (int, float)) else -1
    if code == 0: return ('Dégagé', '☀' if daylight else '☾')
    if code in (1, 2): return ('Partiellement nuageux', '⛅')
    if code == 3: return ('Couvert', '☁')
    if code in (45, 48): return ('Brouillard', '≋')
    if code in (51, 53, 55, 56, 57): return ('Bruine', '☂')
    if code in (61, 63, 65, 66, 67, 80, 81, 82): return ('Pluie', '☂')
    if code in (71, 73, 75, 77, 85, 86): return ('Neige', '❄')
    if code in (95, 96, 99): return ('Orage', 'ϟ')
    return ('Conditions inconnues', '·')


def number(value):
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


def get_weather(location):
    data = fetch_json(weather_url(location))
    cur, daily = data['current'], data['daily']
    temp = number(cur.get('temperature_2m'))
    if temp is None:
        raise ValueError('Température non disponible')
    condition, icon = weather_text(cur.get('weather_code'), bool(cur.get('is_day', 1)))
    days = []
    for i, date in enumerate(daily.get('time', [])[:3]):
        vals = {}
        for key in ('temperature_2m_min', 'temperature_2m_max', 'precipitation_probability_max', 'weather_code'):
            values = daily.get(key) or []
            vals[key] = number(values[i]) if i < len(values) else None
        label, sym = weather_text(vals['weather_code'])
        days.append({'date': string(date, 15), 'min': vals['temperature_2m_min'], 'max': vals['temperature_2m_max'],
                     'rain': vals['precipitation_probability_max'], 'condition': label, 'icon': sym})
    return {'temp': temp, 'condition': condition, 'icon': icon, 'feels_like': number(cur.get('apparent_temperature')),
            'observed': string(cur.get('time')), 'days': days, 'updated': int(time.time())}


def world_point(lat, lon, world_size=256 * 2 ** OSM_Z):
    lat = math.radians(max(-85.05112878, min(85.05112878, lat)))
    return (lon + 180) / 360 * world_size, (1 - math.asinh(math.tan(lat)) / math.pi) / 2 * world_size


def viewport(location):
    cx, cy = world_point(location['latitude'], location['longitude'])
    return int(round(cx - WIDTH / 2)), int(round(cy - HEIGHT / 2))


def tile_indices(tile_size, location):
    left, top = viewport(location)
    return [(x, y) for y in range(top // tile_size, (top + HEIGHT - 1) // tile_size + 1)
                   for x in range(left // tile_size, (left + WIDTH - 1) // tile_size + 1)]


def decode_image(data, size):
    with Image.open(io.BytesIO(data)) as im:
        if im.size != (size, size):
            raise ValueError('Taille de tuile inattendue')
        return im.convert('RGBA')


def osm_tile(cache, x, y):
    path = cache / 'osm' / f'{OSM_Z}-{x}-{y}.png'
    meta_path = path.with_suffix('.json')
    meta = read_json(meta_path)
    now = time.time()
    if path.exists() and meta.get('expires', 0) > now:
        return decode_image(path.read_bytes(), 256)
    conditional = {}
    if path.exists():
        if meta.get('etag'): conditional['If-None-Match'] = meta['etag']
        if meta.get('modified'): conditional['If-Modified-Since'] = meta['modified']
    try:
        b, headers = fetch(f'https://tile.openstreetmap.org/{OSM_Z}/{x}/{y}.png', limit=2_000_000, headers=conditional)
        image = decode_image(b, 256)
        atomic_write(path, b)
        maxage = re.search(r'max-age=(\d+)', headers.get('Cache-Control', ''))
        expires = now + int(maxage.group(1)) if maxage else 0
        if not expires and headers.get('Expires'):
            try: expires = parsedate_to_datetime(headers['Expires']).timestamp()
            except (TypeError, ValueError): pass
        write_json(meta_path, {'expires': expires or now + 7 * 86400, 'etag': headers.get('ETag', ''),
                               'modified': headers.get('Last-Modified', '')})
        return image
    except HTTPError as e:
        if e.code == 304 and path.exists():
            # Honor a renewed max-age when supplied; otherwise use the 7-day default.
            maxage = re.search(r'max-age=(\d+)', e.headers.get('Cache-Control', ''))
            meta['expires'] = now + (int(maxage.group(1)) if maxage else 7 * 86400)
            write_json(meta_path, meta)
            return decode_image(path.read_bytes(), 256)
        if path.exists(): return decode_image(path.read_bytes(), 256)
        raise
    except (OSError, ValueError):
        if path.exists(): return decode_image(path.read_bytes(), 256)
        raise


def assemble(tile_size, loader, location):
    left, top = viewport(location)
    target = Image.new('RGBA', (WIDTH, HEIGHT), (0, 0, 0, 0))
    indices = tile_indices(tile_size, location)
    # Web Mercator wraps at the date line; requests outside polar limits are skipped.
    limit = (256 * 2 ** OSM_Z) // tile_size
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [((x,y), pool.submit(loader, x % limit, y)) for x,y in indices if 0 <= y < limit]
        for (x, y), future in futures:
            tile = future.result()
            target.paste(tile, (x * tile_size - left, y * tile_size - top))
    return target


def dark_map(image):
    # Turn the OSM map into a dark, readable, blue-gray map under the radar.
    lum = ImageOps.invert(ImageOps.grayscale(image.convert('RGB')))
    r = lum.point(lambda v: min(230, 25 + round(v * .72)))
    g = lum.point(lambda v: min(238, 35 + round(v * .72)))
    b = lum.point(lambda v: min(245, 45 + round(v * .73)))
    return Image.merge('RGB', (r, g, b)).convert('RGBA')


def draw_pin(image, location):
    # Map projection and crop put the selected city exactly at center (rounding < 1 px).
    d = ImageDraw.Draw(image)
    x, y = WIDTH // 2, HEIGHT // 2
    d.ellipse((x - 11, y - 11, x + 11, y + 11), fill='#f66682', outline='white', width=2)
    d.ellipse((x - 3, y - 3, x + 3, y + 3), fill='#1a2530')
    font_path = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
    try: font = ImageFont.truetype(font_path, 20)
    except OSError: font = ImageFont.load_default()
    name = location['name']
    limit = WIDTH-x-24
    if d.textlength(name, font=font) > limit:
        name = name[:80]
        while name and d.textlength(name + '…', font=font) > limit: name = name[:-1]
        name += '…'
    d.text((x + 16, y - 14), name, font=font, fill='white', stroke_width=3, stroke_fill='#10181f')
    return image


def save_png(image, path):
    buffer = io.BytesIO()
    image.save(buffer, 'PNG', optimize=True)
    atomic_write(path, buffer.getvalue())


def get_basemap(cache, media, location):
    base = dark_map(assemble(256, lambda x, y: osm_tile(cache, x, y), location))
    digest = hashlib.sha256(base.tobytes() + repr((location['name'], location['latitude'], location['longitude'])).encode()).hexdigest()[:12]
    filename = 'map-' + digest + '.png'
    if not (media / filename).exists():
        save_png(draw_pin(base.copy(), location), media / filename)
    return base, digest, '/media/' + filename


def radar_tile(cache, host, path, stamp, x, y):
    revision = hashlib.sha256(path.encode()).hexdigest()[:10]
    filename = cache / 'radar-tiles' / f'{stamp}-{revision}-{RADAR_Z}-{x}-{y}.png'
    if filename.exists():
        try: return decode_image(filename.read_bytes(), 512)
        except (OSError, ValueError): filename.unlink(missing_ok=True)
    payload = fetch(f'{host}{path}/512/{RADAR_Z}/{x}/{y}/2/1_1.png', limit=2_000_000)[0]
    image = decode_image(payload, 512)
    atomic_write(filename, payload)
    return image


def radar_timeline(data):
    host = data.get('host', '')
    parsed = urlsplit(host)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.hostname != 'tilecache.rainviewer.com' or parsed.path not in ('', '/') or parsed.port is not None or parsed.username:
        raise ValueError('Serveur radar inattendu')
    host = host.rstrip('/')
    frames = {}
    for v in data.get('radar', {}).get('past', []):
        if not isinstance(v, dict): continue
        stamp, path = v.get('time'), v.get('path')
        if isinstance(stamp, int) and stamp > 0 and isinstance(path, str) and re.fullmatch(r'/v2/radar/[0-9A-Za-z_-]{1,128}', path):
            frames[stamp] = path
    if not frames:
        raise ValueError('Aucune image radar disponible')
    return host, sorted(frames.items())[-13:]


def schematic_map(media, location):
    # Geographic graticule centred on the chosen city, not invented geography.
    base = Image.new('RGBA', (WIDTH, HEIGHT), '#213442')
    d = ImageDraw.Draw(base)
    left, top = viewport(location)
    lat0, lon0 = location['latitude'], location['longitude']
    for n in range(-4, 5):
        lat = math.floor(lat0 * 2) / 2 + n * .5
        _, y = world_point(lat, lon0); y -= top
        if 0 < y < HEIGHT: d.line((0, y, WIDTH, y), fill='#395564', width=1)
    for n in range(-6, 7):
        lon = math.floor(lon0 * 2) / 2 + n * .5
        x, _ = world_point(lat0, lon); x -= left
        if 0 < x < WIDTH: d.line((x, 0, x, HEIGHT), fill='#395564', width=1)
    digest = hashlib.sha256(base.tobytes() + repr((location['name'], lat0, lon0)).encode()).hexdigest()[:12]
    filename = 'map-' + digest + '.png'
    if not (media / filename).exists(): save_png(draw_pin(base.copy(), location), media / filename)
    return base, digest, '/media/' + filename


def get_radar(cache, media, publish=None, *, location):
    host, frames = radar_timeline(fetch_json(RADAR_URL))
    LOG.info('RainViewer : %s images historiques disponibles', len(frames))
    map_source = 'osm'
    try:
        base, digest, base_path = get_basemap(cache, media, location)
    except (OSError, ValueError) as exc:
        LOG.warning('Fond OpenStreetMap indisponible : %s ; carte simplifiée', exc)
        base, digest, base_path = schematic_map(media, location)
        map_source = 'schematic'
    results = []
    problems = 0
    for stamp, path in reversed(frames):
        revision = hashlib.sha256((digest + path).encode()).hexdigest()[:12]
        name = f'radar-{stamp}-{revision}.png'
        target = media / name
        try:
            if not target.exists():
                layer = assemble(512, lambda x, y: radar_tile(cache, host, path, stamp, x, y), location)
                layer.putalpha(layer.getchannel('A').point(lambda alpha: round(alpha * .90)))
                save_png(draw_pin(Image.alpha_composite(base, layer), location), target)
            results.append({'time': stamp, 'local_time': frame_time(stamp, location), 'image': '/media/' + name})
        except (OSError, ValueError) as exc:
            problems += 1
            LOG.warning('Image radar %s indisponible : %s', stamp, exc)
        # Show the latest available frame immediately, then fill in the history.
        if publish and results and len(results) == 1:
            publish({'base': base_path, 'frames': sorted(results, key=lambda x:x['time']),
                     'updated': int(time.time()), 'partial': True, 'map_source': map_source})
    if not results:
        raise ValueError('Les tuiles radar ne sont pas disponibles')
    return {'base': base_path, 'frames': sorted(results, key=lambda x: x['time']),
            'updated': int(time.time()), 'partial': bool(problems), 'map_source': map_source}


class State:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        previous = read_json(path)
        self.data = {'schema': 1, 'version': VERSION, 'wallpaper': {}, 'weather': {}, 'radar': {}, 'location': {}, 'errors': {}}
        for key in ('wallpaper', 'weather', 'radar', 'location', 'errors'):
            if isinstance(previous.get(key), dict): self.data[key] = previous[key]

    def configure_location(self, config):
        key = location_key(config)
        with self.lock:
            if self.data['location'].get('key') != key:
                self.data['weather'] = {}; self.data['radar'] = {}
                for name in ('weather', 'radar', 'location'): self.data['errors'].pop(name, None)
                self.data['location'] = {**config, 'key': key, 'name': config['query'] or 'Ville à configurer', 'resolved': False}
                write_json(self.path, self.data)

    def apply_location(self, location):
        with self.lock:
            old = self.data['location']
            if old.get('key') != location['key'] or (old.get('resolved') and (old.get('latitude'), old.get('longitude')) != (location['latitude'], location['longitude'])):
                self.data['weather'] = {}; self.data['radar'] = {}
                for name in ('weather','radar'): self.data['errors'].pop(name,None)
            self.data['location'] = location
            self.data['errors'].pop('location', None)
            write_json(self.path, self.data)

    def get(self):
        with self.lock: return copy.deepcopy(self.data)

    def update(self, key, value=None, error=None):
        with self.lock:
            if value is not None:
                self.data[key] = value
                self.data['errors'].pop(key, None)
            if error: self.data['errors'][key] = error
            write_json(self.path, self.data)


class DataService:
    def __init__(self, cache=CACHE, location_config=None):
        self.cache = cache
        self.media = cache / 'media'
        self.media.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.state = State(cache / 'state.json')
        self.location_config = location_config if location_config is not None else load_location_config()
        self.state.configure_location(self.location_config)
        self.location_lock = threading.Lock()
        self.resolved_location = None
        self.location_attempt = 0
        self.location_error = ''
        self.events = {key: threading.Event() for key in ('wallpaper', 'weather', 'radar')}
        self.last_refresh = None
        self.refresh_lock = threading.Lock()

    def get_location(self):
        with self.location_lock:
            if self.resolved_location is not None: return self.resolved_location
            if self.location_error and time.monotonic() - self.location_attempt < 60:
                raise ValueError(self.location_error)
            self.location_attempt = time.monotonic()
            try:
                location = resolve_location(self.location_config, self.cache / 'resolved-location.json')
                self.resolved_location = location
                self.state.apply_location(location)
                LOG.info('Lieu météo configuré')
                return location
            except Exception as exc:
                self.location_error = string(str(exc), 160) or 'Ville indisponible'
                self.state.update('location', error=self.location_error)
                raise ValueError(self.location_error) from exc

    def request_refresh(self):
        with self.refresh_lock:
            now = time.monotonic()
            if self.last_refresh is not None and now - self.last_refresh < 120: return False
            self.last_refresh = now
            for e in self.events.values(): e.set()
            return True

    def work(self, key, period, function):
        while True:
            try:
                value = function()
                self.state.update(key, value=value)
                LOG.info('%s : actualisé', key)
            except Exception as e:
                LOG.warning('%s : %s', key, e)
                self.state.update(key, error=string(str(e), 180) or 'Source temporairement indisponible')
            self.events[key].wait(period)
            self.events[key].clear()

    def start(self):
        jobs = [('wallpaper', 300, lambda: get_wallpaper(self.media, self.state.get().get('wallpaper'))),
                ('weather', 900, lambda: get_weather(self.get_location())),
                ('radar', 600, lambda: get_radar(self.cache, self.media,
                                  lambda result: self.state.update('radar', value=result) if not self.state.get()['radar'].get('frames') else None, location=self.get_location()))]
        for key, period, func in jobs:
            threading.Thread(target=self.work, args=(key, period, func), daemon=True, name=key).start()
        threading.Thread(target=self.cleanup, daemon=True, name='cleanup').start()

    def cleanup(self):
        while True:
            now = time.time()
            state = self.state.get()
            keep = {state.get('wallpaper', {}).get('image'), state.get('radar', {}).get('base')}
            keep.update(frame.get('image') for frame in state.get('radar', {}).get('frames', []))
            keep.add('/media/' + state.get('wallpaper', {}).get('original', ''))
            for folder, age in ((self.media, 7 * 86400), (self.cache / 'radar-tiles', 86400), (self.cache / 'osm', 30 * 86400), (self.cache / 'originals', 7 * 86400)):
                try:
                    for p in folder.iterdir():
                        try:
                            if p.is_file() and now - p.stat().st_mtime > age and '/media/' + p.name not in keep:
                                p.unlink(missing_ok=True)
                        except OSError: pass
                except OSError: pass
            time.sleep(3600)


class LimitedServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 12

    def __init__(self, address, handler):
        super().__init__(address, handler)
        self.slots = threading.BoundedSemaphore(8)

    def get_request(self):
        conn, addr = super().get_request()
        conn.settimeout(4)
        return conn, addr

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

class Handler(BaseHTTPRequestHandler):
    server_version = 'BingRadar'
    sys_version = ''
    def authenticated(self):
        return self.valid_host() and self.headers.get('Origin') in (None, 'null') and authorized(getattr(self.server, 'token', None), self.headers.get(TOKEN_HEADER))
    def log_message(self, *_): pass
    def valid_host(self):
        return self.headers.get('Host', '') in (f'{HOST}:{self.server.server_port}', f'localhost:{self.server.server_port}')
    def send_payload(self, status, payload, mime='application/json; charset=utf-8', cache='no-store'):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', cache)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        try: self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError): pass
    def reply(self, status, data):
        self.send_payload(status, json.dumps(data, ensure_ascii=False).encode())
    def do_GET(self):
        if not self.authenticated(): return self.reply(403, {'error': 'Accès non autorisé'})
        path = urlsplit(self.path).path
        if path == '/health': return self.reply(200, {'service': 'bing-radar-widget', 'version': VERSION})
        if path == '/state': return self.reply(200, self.server.data_service.state.get())
        self.reply(404, {'error': 'Introuvable'})
    def do_POST(self):
        if not self.authenticated(): return self.reply(403, {'error': 'Accès non autorisé'})
        route = urlsplit(self.path).path
        if route == '/refresh' and self.headers.get('X-Widget-Refresh') == '1':
            accepted = self.server.data_service.request_refresh()
            return self.reply(202 if accepted else 200, {'requested': accepted})
        if route == '/download' and self.headers.get('X-Widget-Download') == '1':
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 1024: raise ValueError('Requête invalide')
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict): raise ValueError('Requête invalide')
                service = self.server.data_service
                result = save_download(service.cache, service.state.get()['wallpaper'], data.get('image'))
                return self.reply(200, result)
            except (OSError, ValueError, TypeError) as exc:
                LOG.warning('Téléchargement : %s', exc)
                return self.reply(409, {'error': str(exc)[:180] if isinstance(exc, ValueError) else 'Impossible d’enregistrer le fichier'})
        self.reply(403, {'error': 'Requête non autorisée'})


def main():
    parser = argparse.ArgumentParser(description='Service local du widget KDE Bing & Radar')
    parser.add_argument('--serve', action='store_true', help='Lancer le service en premier plan')
    parser.add_argument('--port', type=int, default=PORT, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if os.getuid() == 0:
        parser.error('Ce service doit être lancé par votre utilisateur, jamais avec sudo.')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    os.umask(0o077)
    try:
        if ctypes.CDLL(None,use_errno=True).prctl(38,1,0,0,0) != 0: # PR_SET_NO_NEW_PRIVS
            raise OSError('Protection locale non disponible')
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        resource.setrlimit(resource.RLIMIT_NOFILE,(min(soft,128) if soft >= 0 else 128,hard))
        token = read_token(TOKEN_PATH)
        service = DataService()
        server = LimitedServer((HOST, args.port), Handler)
        server.token = token
    except (OSError, ValueError) as exc:
        LOG.error('Impossible de démarrer le service : %s', exc)
        return 1
    server.data_service = service
    service.start()
    LOG.info('Service local prêt sur http://%s:%s', HOST, args.port)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
    return 0

if __name__ == '__main__':
    raise SystemExit(main())

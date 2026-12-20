"""Network and local authentication helpers, with no external dependencies."""
import hmac
import os
import stat
import re
import secrets
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

VERSION = '2.1.0'
TOKEN_HEADER = 'X-Bing-Radar-Token'
TOKEN_PATTERN = re.compile(r'[a-f0-9]{64}\Z')
ALLOWED_HOSTS = frozenset({
    'www.bing.com', 'bing.com', 'th.bing.com', 'cn.bing.com',
    'geocoding-api.open-meteo.com', 'api.open-meteo.com',
    'api.rainviewer.com', 'tilecache.rainviewer.com',
    'tile.openstreetmap.org',
})

def validate_url(url):
    p = urlsplit(url)
    if (p.scheme != 'https' or p.hostname not in ALLOWED_HOSTS or
            p.username is not None or p.password is not None or p.port not in (None, 443)):
        raise ValueError('Adresse réseau non autorisée')
    return url

class StrictRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def open_https(url, *, timeout=12, headers=None):
    validate_url(url)
    # No automatic environment proxies: requests go only to approved services.
    opener = build_opener(ProxyHandler({}), StrictRedirect())
    return opener.open(Request(url, headers={'User-Agent':'BingRadar/'+VERSION, 'Accept':'*/*', **(headers or {})}), timeout=timeout)

def valid_token(token):
    return isinstance(token,str) and TOKEN_PATTERN.fullmatch(token) is not None

def read_token(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError('Clé locale non privée')
        token = os.read(fd, 129).decode('ascii').strip()
        if not valid_token(token): raise ValueError('Clé locale invalide')
        return token
    finally:
        os.close(fd)

def new_token():
    return secrets.token_hex(32)

def authorized(expected, supplied):
    return valid_token(expected) and valid_token(supplied) and hmac.compare_digest(expected,supplied)

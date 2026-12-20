import os
import unittest
from pathlib import Path
import tempfile
from unittest.mock import patch, Mock
from urllib.request import Request
from security import authorized, new_token, read_token, validate_url, StrictRedirect, open_https
import service as svc

class SecurityTests(unittest.TestCase):
    def test_unique_keys(self):
        a,b=new_token(),new_token()
        self.assertNotEqual(a,b);self.assertEqual(len(a),64)
        self.assertTrue(authorized(a,a))
        for value in (b, '', None, 'a'*63, 'é'*64):self.assertFalse(authorized(a,value))

    def test_token_permission_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'token';p.write_text(new_token())
            p.chmod(0o644)
            with self.assertRaises(ValueError):read_token(p)
            p.chmod(0o600);self.assertEqual(read_token(p),p.read_text())
            link=p.with_name('link');link.symlink_to(p)
            with self.assertRaises(OSError):read_token(link)

    def test_domains_and_ports(self):
        for url in ('https://api.open-meteo.com/v1/forecast','https://tilecache.rainviewer.com/v2/radar/1',
                    'https://tile.openstreetmap.org/8/1/2.png','https://www.bing.com/th?id=test'):
            self.assertEqual(validate_url(url),url)
        for url in ('http://www.bing.com','https://www.bing.com.evil.example','https://127.0.0.1',
                    'https://evil.example','https://user@www.bing.com','https://www.bing.com:8888'):
            with self.assertRaises(ValueError):validate_url(url)

    def test_redirect_is_checked_before_network_request(self):
        req=Request('https://www.bing.com')
        rule=StrictRedirect()
        for bad in ('http://www.bing.com/x','https://evil.example/x','https://127.0.0.1'):
            with self.assertRaises(ValueError):rule.redirect_request(req,None,302,'',{},bad)
        self.assertEqual(rule.redirect_request(req,None,302,'',{},'https://th.bing.com/img').full_url,
                         'https://th.bing.com/img')

    def test_request_validation_before_opener(self):
        with patch('security.build_opener') as opener:
            with self.assertRaises(ValueError):open_https('https://unapproved.example/')
            opener.assert_not_called()

    def test_rate_limit(self):
        from collections import deque
        q=deque([0.0]*70)
        with patch.object(svc,'RADAR_REQUESTS',q),patch.object(svc.time,'monotonic',side_effect=[1.0,61.0]),patch.object(svc.time,'sleep') as sleep:
            svc.throttle_radar('https://tilecache.rainviewer.com/v2/radar/1')
            sleep.assert_called_once_with(59.0)
            self.assertEqual(list(q),[61.0])

    def test_refuse_non_bing_click_links(self):
        self.assertEqual(svc.safe_url('https://evil.example/'),'')
        self.assertEqual(svc.safe_url('https://www.bing.com/search?q=lake'),'https://www.bing.com/search?q=lake')

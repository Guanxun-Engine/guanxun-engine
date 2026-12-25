"""Offline regression checks for VPN DNS, including redirect targets."""
import os
import unittest
from unittest.mock import patch

import requests
import news_transport as transport


class DnsTests(unittest.TestCase):
    url = "https://corp.rakuten.co.jp/news/press/"

    def setUp(self):
        self.enterContext(patch.dict(os.environ, MARKET_NEWS_VPN_DNS="1"))
        self.dns = self.enterContext(patch.object(transport.socket, "getaddrinfo"))
        self.answers("198.18.0.47")

    def answers(self, *ips):
        self.dns.return_value = [(0, 0, 0, "", (ip, 443)) for ip in ips]

    def test_publisher(self):
        transport._validate(self.url)
        self.answers("198.19.1.2", "2606:4700:4700::1111")
        transport._validate(self.url)
        self.answers("1.1.1.1")
        transport._validate("https://example.org")

    def test_restricted_origins(self):
        for url in ("http://corp.rakuten.co.jp", "https://corp.rakuten.co.jp:80",
                    "https://corp.rakuten.co.jp.example.org", "https://198.18.0.47",
                    "https://localhost", "https://example.org"):
            with self.subTest(url=url), self.assertRaises(transport.Deferred):
                transport._validate(url)
        with self.assertRaises(transport.Deferred):
            transport._validate(self.url, verify=False)
        os.environ["MARKET_NEWS_VPN_DNS"] = "0"
        with self.assertRaises(transport.Deferred):
            transport._validate(self.url)

    def test_mixed_answers(self):
        for ip in ("::1", "127.0.0.1", "10.1.2.3", "192.168.1.1", "169.254.169.254",
                   "fd00::1", "224.0.0.1", "::ffff:127.0.0.1"):
            self.answers("198.18.0.47", ip)
            with self.subTest(ip=ip), self.assertRaises(transport.Deferred):
                transport._validate(self.url)

    def test_redirect_checked_before_second_request(self):
        with requests.Session() as session:
            session._ignore_robots = True
            response = requests.Response()
            response.status_code = 302
            response.headers["Location"] = "https://example.org/"
            with patch.object(session, "get", return_value=response) as get, \
                    patch("insight_memory.page_key", return_value=""):
                with self.assertRaisesRegex(transport.Deferred, "invalid_destination"):
                    transport.Gate().fetch(session, self.url, max_bytes=1024,
                                           check=lambda: None, remaining=lambda: 5,
                                           timed_out=TimeoutError)
                get.assert_called_once()

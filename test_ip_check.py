"""Test otomatis untuk ip_check.py (Activity 4).

Dijalankan dengan:  python3 -m unittest test_ip_check.py -v
Semua panggilan API dipalsukan (mock), jadi test jalan tanpa internet
dan tanpa kena rate limit.
"""

import csv
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import ip_check


def fake_response(payload, status=200):
    """Buat objek respons palsu untuk urllib."""
    body = io.BytesIO(json.dumps(payload).encode("utf-8"))
    response = mock.MagicMock()
    response.read.return_value = body.read()
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    response.status = status
    return response


class TestValidIp(unittest.TestCase):
    def test_ipv4_valid(self):
        self.assertTrue(ip_check.valid_ip("8.8.8.8"))

    def test_ipv6_valid(self):
        self.assertTrue(ip_check.valid_ip("2001:4860:4860::8888"))

    def test_bukan_ip(self):
        self.assertFalse(ip_check.valid_ip("bukan-ip"))
        self.assertFalse(ip_check.valid_ip("999.999.999.999"))
        self.assertFalse(ip_check.valid_ip(""))


class TestFetchInfo(unittest.TestCase):
    @mock.patch("ip_check.urllib.request.urlopen")
    def test_lookup_berhasil(self, mock_open):
        mock_open.return_value = fake_response({
            "ip": "8.8.8.8", "city": "Mountain View", "country": "US",
            "org": "AS15169 Google LLC", "timezone": "America/Los_Angeles",
        })
        data = ip_check.fetch_info("8.8.8.8")
        self.assertEqual(data["ip"], "8.8.8.8")
        self.assertEqual(data["city"], "Mountain View")

    @mock.patch("ip_check.urllib.request.urlopen")
    def test_ip_sendiri_tanpa_argumen(self, mock_open):
        mock_open.return_value = fake_response({"ip": "1.2.3.4", "country": "ID"})
        data = ip_check.fetch_info()
        self.assertEqual(data["ip"], "1.2.3.4")

    def test_ip_tidak_valid_ditolak_sebelum_api(self):
        with self.assertRaises(ValueError):
            ip_check.fetch_info("999.999.999.999")

    @mock.patch("ip_check.urllib.request.urlopen")
    def test_api_404_jadi_pesan_jelas(self, mock_open):
        import urllib.error
        mock_open.side_effect = urllib.error.HTTPError(
            "https://ipinfo.io/1.1.1.1/json", 404, "Not Found", {}, None)
        with self.assertRaises(ValueError):
            ip_check.fetch_info("1.1.1.1")

    @mock.patch("ip_check.urllib.request.urlopen")
    def test_tidak_ada_internet(self, mock_open):
        import urllib.error
        mock_open.side_effect = urllib.error.URLError("tidak ada jaringan")
        with self.assertRaises(ConnectionError):
            ip_check.fetch_info("8.8.8.8")


class TestFormatDanCsv(unittest.TestCase):
    def test_tabel_memuat_kota_dan_negara(self):
        text = ip_check.format_table({"ip": "8.8.8.8", "city": "Mountain View", "country": "US"})
        self.assertIn("Mountain View", text)
        self.assertIn("US", text)
        self.assertIn("-", text)  # kolom yang kosong tampil sebagai -

    def test_simpan_csv_tulis_judul_lalu_baris(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "hasil.csv")
            ip_check.save_csv({"ip": "8.8.8.8", "city": "Mountain View", "country": "US"}, path)
            ip_check.save_csv({"ip": "1.1.1.1", "city": "Brisbane", "country": "AU"}, path)
            with open(path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["ip"], "8.8.8.8")
            self.assertEqual(rows[1]["city"], "Brisbane")


if __name__ == "__main__":
    unittest.main()

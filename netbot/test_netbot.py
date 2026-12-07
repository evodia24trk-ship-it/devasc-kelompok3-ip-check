"""Unit test Netbot — semuanya memakai mock, tanpa perangkat dan internet."""

import os
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

import netbot
from netbot import (
    Chatbot,
    MockPerangkat,
    baca_konfigurasi,
    daftar_payload,
    kirim_webex,
    payload_rollback,
    susun_pesan_webex,
    terapkan_rollback,
    verifikasi_perubahan,
)

KONFIG_SIMULASI = {
    "host": "192.168.1.1 (simulasi)",
    "webex_token": "TOKEN-UJI",
    "webex_room_id": "ROOM-UJI",
}


def buat_bot():
    perangkat = MockPerangkat()
    terkirim = []

    def pengirim_tiruan(token, room_id, pesan):
        terkirim.append({"token": token, "room_id": room_id, "pesan": pesan})
        return True

    return Chatbot(perangkat, KONFIG_SIMULASI, pengirim_webex=pengirim_tiruan), perangkat, terkirim


class TestPerintahChatbot(unittest.TestCase):
    def test_perintah_tidak_dikenali_ditolak(self):
        bot, _, _ = buat_bot()
        jawaban, lanjut = bot.tangani("hapus semua config")
        self.assertIn("tidak dikenali", jawaban)
        self.assertTrue(lanjut)
        self.assertFalse(bot.menunggu_konfirmasi)

    def test_bantuan_menampilkan_daftar_perintah(self):
        bot, _, _ = buat_bot()
        jawaban, _ = bot.tangani("bantuan")
        for perintah in ["lihat config", "jalankan perubahan", "YA", "BATAL", "keluar"]:
            self.assertIn(perintah, jawaban)

    def test_status_sebelum_dijalankan(self):
        bot, _, _ = buat_bot()
        jawaban, _ = bot.tangani("status")
        self.assertIn("Belum ada perubahan", jawaban)

    def test_keluar_menghentikan_chatbot(self):
        bot, _, _ = buat_bot()
        _jawaban, lanjut = bot.tangani("keluar")
        self.assertFalse(lanjut)


class TestKonfirmasi(unittest.TestCase):
    def test_jalankan_perubahan_minta_konfirmasi_dulu(self):
        bot, perangkat, _ = buat_bot()
        jawaban, _ = bot.tangani("jalankan perubahan")
        self.assertTrue(bot.menunggu_konfirmasi)
        self.assertIn("Loopback100", jawaban)
        self.assertIn("192.168.100.0/24", jawaban)
        # Belum ada yang berubah di perangkat sebelum YA.
        self.assertEqual(
            verifikasi_perubahan(perangkat.get_config().data_xml),
            [("1. Deskripsi interface", False),
             ("2. Loopback baru", False),
             ("3. Static route baru", False)],
        )

    def test_ya_tanpa_konfirmasi_tidak_menjalankan(self):
        bot, perangkat, terkirim = buat_bot()
        jawaban, _ = bot.tangani("YA")
        self.assertIn("Tidak ada perubahan yang menunggu", jawaban)
        self.assertFalse(bot.sudah_dijalankan)
        self.assertEqual(terkirim, [])
        self.assertNotIn("Loopback100", perangkat.get_config().data_xml)

    def test_batal_membatalkan_pengajuan(self):
        bot, perangkat, _ = buat_bot()
        bot.tangani("jalankan perubahan")
        jawaban, _ = bot.tangani("BATAL")
        self.assertIn("dibatalkan", jawaban)
        self.assertFalse(bot.menunggu_konfirmasi)
        jawaban, _ = bot.tangani("YA")
        self.assertIn("Tidak ada perubahan yang menunggu", jawaban)
        self.assertNotIn("Loopback100", perangkat.get_config().data_xml)

    def test_ya_setelah_pengajuan_menjalankan_perubahan(self):
        bot, perangkat, terkirim = buat_bot()
        bot.tangani("jalankan perubahan")
        jawaban, _ = bot.tangani("YA")
        self.assertTrue(bot.sudah_dijalankan)
        self.assertIn("OK", jawaban)
        self.assertEqual(len(terkirim), 1)
        hasil = verifikasi_perubahan(perangkat.get_config().data_xml)
        self.assertTrue(all(lolos for _nama, lolos in hasil))


class TestPayloadXML(unittest.TestCase):
    def test_tiga_payload_xml_valid_dan_lengkap(self):
        payloads = daftar_payload()
        self.assertEqual(len(payloads), 3)
        semua_xml = "\n".join(xml for _nama, _penjelasan, xml in payloads)
        for potongan in [
            "GigabitEthernet1",
            "NETBOT-LAB-UPLINK",
            "Loopback100",
            "10.100.100.1",
            "192.168.100.0/24",
        ]:
            self.assertIn(potongan, semua_xml)
        for _nama, _penjelasan, xml in payloads:
            # Harus bisa di-parse dan memakai namespace YANG yang benar.
            ET.fromstring(xml)
        self.assertIn("urn:ietf:params:xml:ns:yang:ietf-interfaces",
                      payloads[0][2])
        self.assertIn("urn:ietf:params:xml:ns:yang:ietf-interfaces",
                      payloads[1][2])
        self.assertIn("urn:ietf:params:xml:ns:yang:ietf-ip",
                      payloads[1][2])
        self.assertIn("urn:ietf:params:xml:ns:yang:ietf-routing",
                      payloads[2][2])
        self.assertIn("urn:ietf:params:xml:ns:yang:ietf-ipv4-unicast-routing",
                      payloads[2][2])

    def test_rollback_menghapus_ketiga_perubahan(self):
        bot, perangkat, _ = buat_bot()
        bot.tangani("jalankan perubahan")
        bot.tangani("YA")
        self.assertTrue(all(l for _n, l in verifikasi_perubahan(
            perangkat.get_config().data_xml)))
        terapkan_rollback(perangkat)
        hasil = verifikasi_perubahan(perangkat.get_config().data_xml)
        self.assertEqual(
            hasil,
            [("1. Deskripsi interface", False),
             ("2. Loopback baru", False),
             ("3. Static route baru", False)],
        )
        self.assertEqual(payload_rollback().count("operation=\"delete\""), 3)


class TestVerifikasi(unittest.TestCase):
    def test_verifikasi_mendeteksi_perubahan_yang_hilang(self):
        perangkat = MockPerangkat()
        sebelum = verifikasi_perubahan(perangkat.get_config().data_xml)
        self.assertEqual([l for _n, l in sebelum], [False, False, False])

        bot, _, _ = buat_bot()
        # Pakai perangkat yang sama dengan bot agar alurnya satu jalur.
        bot.perangkat = perangkat
        bot.tangani("jalankan perubahan")
        bot.tangani("YA")
        sesudah = verifikasi_perubahan(perangkat.get_config().data_xml)
        self.assertEqual([l for _n, l in sesudah], [True, True, True])

        # Hapus route saja: verifikasi harus menangkap route yang hilang,
        # sementara dua perubahan lain tetap lolos.
        perangkat.routes = []
        sebagian = verifikasi_perubahan(perangkat.get_config().data_xml)
        self.assertEqual([l for _n, l in sebagian], [True, True, False])

    def test_verifikasi_xml_rusak_tidak_crash(self):
        hasil = verifikasi_perubahan("<bukan xml yang valid>")
        self.assertEqual([l for _n, l in hasil], [False, False, False])


class TestWebex(unittest.TestCase):
    def test_webex_membentuk_pesan_yang_benar(self):
        hasil = [
            ("1. Deskripsi interface", True),
            ("2. Loopback baru", True),
            ("3. Static route baru", True),
        ]
        pesan = susun_pesan_webex(hasil, "192.168.1.1")
        self.assertIn("192.168.1.1", pesan)
        self.assertIn("terverifikasi", pesan)
        self.assertIn("Semua perubahan terverifikasi", pesan)

        with patch("netbot.requests.post") as mock_post:
            mock_post.return_value.status_code = 200
            terkirim = kirim_webex("TOKEN-UJI", "ROOM-UJI", pesan)
            self.assertTrue(terkirim)
            args, kwargs = mock_post.call_args
            self.assertEqual(args[0], "https://webexapis.com/v1/messages")
            self.assertEqual(
                kwargs["headers"]["Authorization"], "Bearer TOKEN-UJI"
            )
            self.assertEqual(kwargs["json"]["roomId"], "ROOM-UJI")
            self.assertIn("Loopback", kwargs["json"]["markdown"])

    def test_webex_gagal_tidak_dianggap_terkirim(self):
        with patch("netbot.requests.post") as mock_post:
            mock_post.return_value.status_code = 401
            self.assertFalse(kirim_webex("TOKEN-SALAH", "ROOM-UJI", "tes"))


class TestKonfigurasi(unittest.TestCase):
    def test_konfigurasi_wajib_harus_lengkap(self):
        with self.assertRaises(ValueError) as ctx:
            baca_konfigurasi({})
        self.assertIn("NETBOT_HOST", str(ctx.exception))
        self.assertIn("WEBEX_TOKEN", str(ctx.exception))

    def test_konfigurasi_lengkap_dibaca_dari_environment(self):
        lingkungan = {
            "NETBOT_HOST": "192.168.1.1",
            "NETBOT_USER": "admin",
            "NETBOT_PASS": "rahasia",
            "WEBEX_TOKEN": "token",
            "WEBEX_ROOM_ID": "room",
        }
        konfigurasi = baca_konfigurasi(lingkungan)
        self.assertEqual(konfigurasi["host"], "192.168.1.1")
        self.assertEqual(konfigurasi["port"], 830)  # nilai default


class TestAlurSimulasi(unittest.TestCase):
    def test_alur_end_to_end_dengan_mock(self):
        bot, perangkat, terkirim = buat_bot()
        for perintah in ["jalankan perubahan", "YA"]:
            bot.tangani(perintah)
        # Config sebelum tidak punya perubahan, config sesudah punya ketiganya.
        self.assertNotIn("Loopback100", bot.config_sebelum)
        self.assertIn("Loopback100", bot.config_sesudah)
        self.assertIn("192.168.100.0/24", bot.config_sesudah)
        self.assertEqual(len(terkirim), 1)
        self.assertEqual(terkirim[0]["room_id"], "ROOM-UJI")
        self.assertIn("terverifikasi", terkirim[0]["pesan"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

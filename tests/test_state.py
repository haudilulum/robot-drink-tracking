"""Tes state machine tanpa Raspberry Pi dan tanpa kamera.

Jalankan: python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config as C
import hardware as hw_mod
import vision
from main import Robot


class Jam:
    """Jam palsu: waktu hanya maju saat tes memintanya."""

    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t

    def maju(self, dt):
        self.t += dt


class DetUji:
    """Detektor yang daftar deteksinya bisa diubah kapan saja."""

    def __init__(self, daftar=()):
        self.daftar = list(daftar)
        self.target = None
        self.read_count = 0
        self.generasi = 0
        self.naik_generasi = True

    def set_target(self, target):
        self.target = target

    def read(self):
        self.read_count += 1
        return object()

    def detect(self, _frame):
        if self.naik_generasi:
            self.generasi += 1      # tiap panggilan = deteksi baru
        return list(self.daftar)

    def close(self):
        pass


# Lebar kotak diturunkan dari config, bukan angka tetap: W_BERHENTI ikut dataset.
W_JAUH = C.W_MULAI_PELAN * 0.8                        # masih jauh, gas penuh
W_TENGAH = (C.W_MULAI_PELAN + C.W_BERHENTI) / 2       # sedang memperlambat
W_LEWAT = C.W_BERHENTI * 1.3                          # sudah melewati ambang


def kotak(label="teh", cx=0.5, w=W_JAUH, conf=0.9):
    return vision.Deteksi(label, cx, 0.5, w, w * 0.8, conf)


def robot_uji(det=None):
    hw = hw_mod.FakeHardware()
    jam = Jam()
    r = Robot(hw=hw, det=det or DetUji(), verbose=False, jam=jam,
              tidur=lambda _s: None)
    return r, hw, jam


def jalankan(r, jam, langkah, dt=0.05):
    for _ in range(langkah):
        r.step(None)
        jam.maju(dt)


class TesMulai(unittest.TestCase):
    def test_pb_teh_masuk_cari(self):
        r, hw, jam = robot_uji()
        hw.tekan("teh")
        r.step(None)
        self.assertEqual(r.state, "CARI")
        self.assertEqual(r.target, "teh")

    def test_pb_fanta_memilih_target_fanta(self):
        r, hw, _ = robot_uji()
        hw.tekan("fanta")
        r.step(None)
        self.assertEqual(r.target, "fanta")

    def test_tombol_sama_saat_jalan_menghentikan(self):
        # perilaku tombol momentary (tekan-lepas)
        with mock.patch.object(C, "PB_LATCHING", False):
            r, hw, jam = robot_uji(DetUji([kotak(w=W_JAUH)]))
            hw.tekan("teh")
            r.step(None)
            jalankan(r, jam, 3)
            self.assertEqual(r.state, "DEKATI")
            hw.tekan("teh")
            r.step(None)
            self.assertEqual(r.state, "IDLE")
            self.assertEqual(hw.drive_terakhir, (0.0, 0.0))
            self.assertIn(("stop",), hw.aksi)

    def test_tombol_lain_mengganti_target(self):
        r, hw, jam = robot_uji(DetUji([kotak("teh", w=W_JAUH)]))
        hw.tekan("teh")
        r.step(None)
        jalankan(r, jam, 3)
        hw.tekan("fanta")
        r.step(None)
        self.assertEqual(r.state, "CARI")
        self.assertEqual(r.target, "fanta")


class TesLatching(unittest.TestCase):
    """Saklar latching: posisi saklar = perintah (ON cari, OFF berhenti)."""

    def setUp(self):
        p = mock.patch.object(C, "PB_LATCHING", True)
        p.start()
        self.addCleanup(p.stop)

    def test_saklar_off_menghentikan(self):
        r, hw, jam = robot_uji(DetUji([kotak(w=W_JAUH)]))
        hw.tekan("teh")
        jalankan(r, jam, 4)
        self.assertEqual(r.state, "DEKATI")
        hw.lepas("teh")
        r.step(None)
        self.assertEqual(r.state, "IDLE")
        self.assertEqual(hw.drive_terakhir, (0.0, 0.0))

    def test_saklar_on_berulang_tidak_menghentikan(self):
        # pantulan kontak yang lolos debounce tidak boleh dibaca sebagai "stop"
        r, hw, jam = robot_uji(DetUji([kotak(w=W_JAUH)]))
        hw.tekan("teh")
        jalankan(r, jam, 4)
        hw.tekan("teh")
        r.step(None)
        self.assertEqual(r.state, "DEKATI")

    def test_off_setelah_sampai_diabaikan(self):
        r, hw, jam = robot_uji(DetUji([kotak(w=W_LEWAT)]))
        hw.tekan("teh")
        jalankan(r, jam, 1 + C.FRAME_STABIL + 4)
        self.assertEqual(r.state, "IDLE")             # sudah sampai
        hw.lepas("teh")                               # pengguna mematikan saklar
        r.step(None)
        self.assertEqual(r.state, "IDLE")
        hw.tekan("teh")                               # pesanan berikutnya
        r.step(None)
        self.assertEqual(r.state, "CARI")

    def test_off_saklar_lain_tidak_mengganggu(self):
        r, hw, jam = robot_uji(DetUji([kotak(w=W_JAUH)]))
        hw.tekan("teh")
        jalankan(r, jam, 4)
        hw.lepas("fanta")
        r.step(None)
        self.assertEqual(r.target, "teh")
        self.assertEqual(r.state, "DEKATI")

    def test_off_saat_saklar_lain_masih_on_pindah_target(self):
        r, hw, jam = robot_uji(DetUji([kotak(w=W_JAUH)]))
        hw.tekan("teh")
        jalankan(r, jam, 2)
        hw.tekan("fanta")                             # dua saklar ON, fanta terakhir
        r.step(None)
        self.assertEqual(r.target, "fanta")
        hw.tombol_aktif = lambda: ["teh"]             # fanta dimatikan, teh masih ON
        hw.lepas("fanta")
        r.step(None)
        self.assertEqual((r.state, r.target), ("CARI", "teh"))


class TesUltrasonik(unittest.TestCase):
    """Jarak berhenti dari HC-SR04; lebar kotak hanya cadangan."""

    def dekati(self, w=W_JAUH, cx=0.5, jarak=None):
        r, hw, jam = robot_uji(DetUji([kotak(cx=cx, w=w)]))
        hw.jarak = jarak
        hw.tekan("teh")
        jalankan(r, jam, 4)
        self.assertEqual(r.state, "DEKATI")
        return r, hw, jam

    def test_berhenti_saat_ultrasonik_dekat_walau_kotak_kecil(self):
        r, hw, jam = self.dekati()
        hw.jarak = C.JARAK_BERHENTI_CM - 1
        r.step(None)
        self.assertEqual(r.state, "IDLE")
        self.assertEqual(hw.drive_terakhir, (0.0, 0.0))

    def test_kotak_besar_tidak_menghentikan_kalau_sensor_masih_agak_jauh(self):
        # sensor 25 cm (di zona pelan) lebih dipercaya dari lebar kotak
        r, hw, jam = self.dekati(
            w=W_LEWAT, jarak=(C.JARAK_BERHENTI_CM + C.JARAK_MULAI_PELAN_CM) / 2)
        jalankan(r, jam, C.W_FILTER_N + 1)
        self.assertEqual(r.state, "DEKATI")
        self.assertGreater(sum(hw.drive_terakhir), 0)

    def test_kotak_besar_menghentikan_kalau_sensor_tidak_ada_pantulan(self):
        r, hw, jam = self.dekati(w=W_LEWAT, jarak=C.JARAK_MULAI_PELAN_CM - 1)
        hw.jarak = None
        jalankan(r, jam, C.W_FILTER_N + 1)
        self.assertEqual(r.state, "IDLE")

    def test_kotak_besar_menghentikan_kalau_sensor_meleset_ke_dinding(self):
        r, hw, jam = self.dekati(w=W_LEWAT, jarak=C.JARAK_MULAI_PELAN_CM - 1)
        hw.jarak = C.JARAK_MULAI_PELAN_CM + 60
        jalankan(r, jam, C.W_FILTER_N + 1)
        self.assertEqual(r.state, "IDLE")

    def test_gas_turun_saat_ultrasonik_mendekat(self):
        r, hw, jam = self.dekati()
        hw.jarak = C.JARAK_MULAI_PELAN_CM + 20
        r.step(None)
        jauh = sum(hw.drive_terakhir)
        hw.jarak = C.JARAK_BERHENTI_CM + 2
        r.step(None)
        dekat = sum(hw.drive_terakhir)
        self.assertGreater(jauh, dekat)
        self.assertGreater(dekat, 0)

    def test_rintangan_di_depan_saat_botol_di_samping(self):
        r, hw, jam = self.dekati(cx=0.5 + C.US_TENGAH + 0.1)
        hw.jarak = C.JARAK_BERHENTI_CM - 3
        r.step(None)
        self.assertEqual(r.state, "IDLE")
        self.assertEqual(hw.drive_terakhir, (0.0, 0.0))

    def test_botol_hilang_dari_kamera_tapi_ultrasonik_dekat(self):
        det = DetUji([kotak(w=W_TENGAH)])
        r, hw, jam = robot_uji(det)
        hw.tekan("teh")
        jalankan(r, jam, 4)
        self.assertEqual(r.state, "DEKATI")
        det.daftar = []                        # kamera kehilangan botol
        hw.jarak = C.JARAK_BERHENTI_CM - 2
        r.step(None)
        self.assertEqual(r.state, "IDLE")


class TesSampai(unittest.TestCase):
    def test_menemukan_lalu_dekati_lalu_berhenti(self):
        det = DetUji([kotak(w=W_JAUH)])
        r, hw, jam = robot_uji(det)
        hw.tekan("teh")
        jalankan(r, jam, 1)          # step pertama: mulai
        jalankan(r, jam, C.FRAME_STABIL)
        self.assertEqual(r.state, "DEKATI")
        r.step(None)                 # satu langkah lagi: baru motor digerakkan
        self.assertTrue(any(a[0] == "drive" and a[1] > 0 for a in hw.aksi))

        det.daftar = [kotak(w=C.W_BERHENTI + 0.02)]
        r.step(None)
        self.assertEqual(r.state, "IDLE")
        self.assertEqual(hw.drive_terakhir, (0.0, 0.0))
        self.assertIn(("stop",), hw.aksi)

    def test_gas_turun_saat_mendekat(self):
        r, hw, jam = robot_uji(DetUji([kotak(w=W_JAUH)]))
        hw.tekan("teh")
        jalankan(r, jam, 1)
        jalankan(r, jam, C.FRAME_STABIL)
        r.step(None)
        gas_jauh = hw.drive_terakhir[0]

        r.det.daftar = [kotak(w=C.W_BERHENTI - 0.01)]
        r.step(None)
        gas_dekat = hw.drive_terakhir[0]
        self.assertLess(gas_dekat, gas_jauh)

    def test_belok_ke_arah_target(self):
        r, hw, jam = robot_uji(DetUji([kotak(cx=0.85, w=W_JAUH)]))
        hw.tekan("teh")
        jalankan(r, jam, 1)
        jalankan(r, jam, C.FRAME_STABIL)
        r.step(None)
        kiri, kanan = hw.drive_terakhir
        self.assertGreater(kiri, kanan, "target di kanan -> roda kiri harus lebih cepat")


class TesGagal(unittest.TestCase):
    def test_timeout_cari_menyerah(self):
        r, hw, jam = robot_uji(DetUji([]))
        hw.tekan("teh")
        r.step(None)
        jalankan(r, jam, int(C.TIMEOUT_CARI_S / 0.05) + 5)
        self.assertEqual(r.state, "IDLE")
        self.assertEqual(hw.drive_terakhir, (0.0, 0.0))

    def test_timeout_dekati_menyerah(self):
        r, hw, jam = robot_uji(DetUji([kotak(w=W_JAUH)]))
        hw.tekan("teh")
        jalankan(r, jam, 1)
        jalankan(r, jam, int(C.TIMEOUT_DEKATI_S / 0.05) + 5)
        self.assertEqual(r.state, "IDLE")
        self.assertEqual(hw.drive_terakhir, (0.0, 0.0))

    def test_target_hilang_saat_dekati_kembali_cari(self):
        det = DetUji([kotak(w=W_TENGAH)])
        r, hw, jam = robot_uji(det)
        hw.tekan("teh")
        jalankan(r, jam, 1)
        jalankan(r, jam, C.FRAME_STABIL)
        self.assertEqual(r.state, "DEKATI")

        det.daftar = []
        langkah_grace = int(C.GRACE_HILANG_S / 0.05) + 2
        jalankan(r, jam, langkah_grace)
        self.assertEqual(r.state, "CARI")
        self.assertEqual(hw.drive_terakhir, (0.0, 0.0))


class TesCariPutar(unittest.TestCase):
    def test_tidak_ketemu_memutar_badan(self):
        r, hw, jam = robot_uji(DetUji([]))
        hw.tekan("teh")
        r.step(None)
        langkah = int((C.JEDA_AWAL_S + C.JEDA_PERIKSA_S + C.MIN_PUTAR_S) / 0.05) + 6
        jalankan(r, jam, langkah)
        self.assertEqual(r.state, "CARI")
        putar = [a for a in hw.aksi if a[0] == "drive" and a[1] * a[2] < 0]
        self.assertTrue(putar, "roda harus berlawanan arah saat memutar badan")

    def test_arah_putar_berbalik_setelah_satu_putaran(self):
        r, hw, jam = robot_uji(DetUji([]))
        hw.tekan("teh")
        r.step(None)
        arah_awal = r.arah
        for _ in range(C.LANGKAH_PER_ARAH):
            r._langkah_berikut()
        self.assertNotEqual(r.arah, arah_awal)
        self.assertEqual(r.langkah, 0)


class TesDuty(unittest.TestCase):
    def test_deadband_dan_batas_minimal(self):
        r, _, _ = robot_uji()
        self.assertEqual(r._duty(0.02), 0.0)
        self.assertAlmostEqual(r._duty(0.10), C.SPEED_MIN)
        self.assertAlmostEqual(r._duty(-0.10), -C.SPEED_MIN)
        self.assertAlmostEqual(r._duty(0.80), 0.80)


class TesFakeDetector(unittest.TestCase):
    def test_target_membesar_sampai_ambang(self):
        det = vision.FakeDetector(jeda_s=0, langkah=0.05)
        det.set_target("teh")
        w_awal = None
        for _ in range(20):
            d = det.detect(None)
            if d:
                w_awal = w_awal if w_awal is not None else d[0].w
                terakhir = d[0]
        self.assertGreater(terakhir.w, w_awal)
        self.assertGreaterEqual(terakhir.w, C.W_BERHENTI)

    def test_target_kosong_sebelum_tombol(self):
        det = vision.FakeDetector(jeda_s=0)
        self.assertEqual(det.detect(None), [])


if __name__ == "__main__":
    unittest.main()


class TesTargetStatis(unittest.TestCase):
    """Botol tidak bergerak: deteksi putus sesaat bukan alasan berhenti."""

    def test_hilang_sesaat_tetap_maju(self):
        det = DetUji([kotak(w=W_TENGAH)])
        r, hw, jam = robot_uji(det)
        hw.jarak = 120.0          # sensor masih melihat jauh -> aman lanjut
        hw.tekan("teh")
        jalankan(r, jam, 1 + C.FRAME_STABIL + 2)      # masuk DEKATI lalu menggas
        self.assertEqual(r.state, "DEKATI")
        self.assertNotEqual(hw.drive_terakhir, (0.0, 0.0))
        sebelum = hw.drive_terakhir

        det.daftar = []                                # satu-dua frame buram
        r.step(None)
        self.assertEqual(r.state, "DEKATI", "jangan langsung cari ulang")
        self.assertEqual(hw.drive_terakhir, sebelum,
                         "perintah terakhir harus dilanjutkan, bukan stop")

    def test_hilang_sesaat_tanpa_sensor_tidak_maju(self):
        """Kamera buta DAN sensor buta saat dekat: tahan, jangan maju buta."""
        det = DetUji([kotak(w=W_TENGAH)])
        r, hw, jam = robot_uji(det)
        hw.jarak = None
        hw.tekan("teh")
        jalankan(r, jam, 1 + C.FRAME_STABIL + 2)
        self.assertEqual(r.state, "DEKATI")

        det.daftar = []
        r.step(None)
        self.assertEqual(r.state, "DEKATI")
        self.assertEqual(hw.drive_terakhir, (0.0, 0.0),
                         "tanpa deteksi dan tanpa pantulan, robot harus tahan")

    def test_setelah_grace_baru_cari_ulang(self):
        det = DetUji([kotak(w=W_TENGAH)])
        r, hw, jam = robot_uji(det)
        hw.tekan("teh")
        jalankan(r, jam, 1 + C.FRAME_STABIL + 2)
        det.daftar = []
        langkah = int(C.GRACE_HILANG_S / 0.05) + 3
        jalankan(r, jam, langkah)
        self.assertEqual(r.state, "CARI")


class TesPusatkanDekat(unittest.TestCase):
    """Saat dekat, robot memusatkan botol dulu (putar di tempat) sebelum maju."""

    def _masuk(self, cx, jarak, w=None):
        det = DetUji([kotak(cx=cx, w=W_TENGAH if w is None else w)])
        r, hw, jam = robot_uji(det)
        hw.jarak = jarak
        hw.tekan("teh")
        jalankan(r, jam, 1 + C.FRAME_STABIL + 1)
        return r, hw, jam, det

    def test_dekat_miring_berputar_di_tempat(self):
        r, hw, jam, det = self._masuk(cx=0.75, jarak=30.0)
        self.assertEqual(r.state, "DEKATI")
        kiri, kanan = hw.drive_terakhir
        self.assertGreater(kiri, 0)
        self.assertLess(kanan, 0, "target di kanan: poros kanan mundur")

    def test_pulsa_habis_tapi_masih_miring_diam(self):
        r, hw, jam, det = self._masuk(cx=0.75, jarak=30.0)
        det.naik_generasi = False          # tidak ada deteksi baru lagi
        jalankan(r, jam, int(C.BELOK_MAKS_S / 0.05) + 2)
        self.assertEqual(r.state, "DEKATI")
        self.assertEqual(hw.drive_terakhir, (0.0, 0.0),
                         "pulsa habis, botol belum tengah -> tunggu deteksi")

    def test_jarak_jauh_tetap_maju_sambil_membelok(self):
        r, hw, jam, det = self._masuk(cx=0.75, jarak=150.0, w=W_JAUH)
        kiri, kanan = hw.drive_terakhir
        self.assertGreater(kiri, 0)
        self.assertGreater(kanan, 0, "masih jauh: maju sambil membelok")


class DetUjiBasi(DetUji):
    """Meniru detektor async: hasil sama terus, generasi tidak naik."""

    def __init__(self, daftar=()):
        super().__init__(daftar)
        self.generasi = 7
        self.naik_generasi = False   # basi sampai tes menaikkannya sendiri

    def detect(self, _frame):
        if self.naik_generasi:
            self.generasi += 1      # tiap panggilan = deteksi baru
        return list(self.daftar)


class TesGenerasiStabil(unittest.TestCase):
    def test_hasil_basi_tidak_dihitung_sebagai_frame_baru(self):
        det = DetUjiBasi([kotak()])
        r, hw, jam = robot_uji(det)
        hw.tekan("teh")
        jalankan(r, jam, 20)
        self.assertEqual(r.state, "CARI",
                         "satu deteksi basi tidak boleh langsung mengunci target")

    def test_generasi_baru_mengunci_target(self):
        det = DetUjiBasi([kotak()])
        r, hw, jam = robot_uji(det)
        hw.tekan("teh")
        r.step(None)                       # langkah ini hanya membaca tombol
        for i in range(C.FRAME_STABIL):
            det.generasi = 10 + i
            r.step(None)
            jam.maju(0.05)
        self.assertEqual(r.state, "DEKATI")


class TesJarakDariKotak(unittest.TestCase):
    """Jarak ditebak dari lebar kotak; dua penjaga harus bekerja."""

    def test_satu_frame_besar_tidak_membuat_berhenti(self):
        det = DetUji([kotak(w=W_TENGAH)])
        r, hw, jam = robot_uji(det)
        hw.tekan("teh")
        jalankan(r, jam, 1 + C.FRAME_STABIL + 2)
        self.assertEqual(r.state, "DEKATI")

        det.daftar = [kotak(w=W_LEWAT)]        # satu deteksi kebetulan besar
        r.step(None)
        self.assertEqual(r.state, "DEKATI", "median menahan lonjakan satu frame")

        jalankan(r, jam, 2)                 # W_LEWAT berulang -> memang sudah dekat
        self.assertEqual(r.state, "IDLE")

    def test_kotak_terpotong_tepi_dianggap_sudah_dekat(self):
        # kanan kotak melewati tepi -> lebar terukur lebih kecil dari aslinya,
        # jadi tanpa penjaga robot akan terus maju menabrak botol
        det = DetUji([kotak(cx=1.0 - C.W_BERHENTI * 0.45, w=C.W_BERHENTI * 0.9)])
        r, hw, jam = robot_uji(det)
        hw.tekan("teh")
        jalankan(r, jam, 1 + C.FRAME_STABIL + 2)
        self.assertEqual(r.state, "IDLE")

    def test_kotak_terpotong_tapi_kecil_tidak_menghentikan(self):
        det = DetUji([kotak(cx=C.W_BERHENTI * 0.25, w=C.W_BERHENTI * 0.5)])
        r, hw, jam = robot_uji(det)
        hw.tekan("teh")
        jalankan(r, jam, 1 + C.FRAME_STABIL + 2)
        self.assertEqual(r.state, "DEKATI")
        self.assertEqual(len(r.lebar_riwayat), 0,
                         "lebar terpotong tidak boleh masuk riwayat jarak")


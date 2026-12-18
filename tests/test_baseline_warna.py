"""Tes kalibrasi HSV baseline: rentang hue melingkar, bukan 0..176."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

AKAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AKAR))
sys.path.insert(0, str(AKAR / "scripts"))

import cv2  # noqa: E402
import baseline_warna as B  # noqa: E402


class TesRentangHue(unittest.TestCase):
    def test_teh_seragam_satu_rentang_sempit(self):
        h = np.full(5000, 18, np.uint8)
        r = B.rentang_hue(h)
        self.assertEqual(len(r), 1)
        lo, hi = r[0]
        self.assertLessEqual(lo, 18)
        self.assertGreaterEqual(hi, 18)
        self.assertLessEqual(hi - lo, 40)

    def test_merah_dekat_nol_jadi_dua_rentang(self):
        # fanta: hue di ujung (0 dan 179) -> harus melingkar, BUKAN 0..176
        h = np.concatenate([np.zeros(3000, np.uint8),
                            np.full(3000, 179, np.uint8)])
        r = B.rentang_hue(h)
        self.assertEqual(len(r), 2, r)
        total = sum(hi - lo for lo, hi in r)
        self.assertLessEqual(total, 40)
        lo, hi = r[0]
        self.assertEqual(lo, 0)
        lo2, hi2 = r[1]
        self.assertEqual(hi2, 179)

    def test_label_putih_tidak_melebarkan_hue(self):
        h = np.concatenate([np.full(2000, 15, np.uint8),
                            np.full(2000, 100, np.uint8)])
        s = np.concatenate([np.full(2000, 200, np.uint8),
                            np.full(2000, 5, np.uint8)])      # hue 100 = putih
        v = np.full(4000, 200, np.uint8)
        bulat = (s >= 60) & (v >= 50)
        r = B.rentang_hue(h[bulat])
        self.assertEqual(len(r), 1)
        lo, hi = r[0]
        self.assertGreaterEqual(lo, 5)
        self.assertLessEqual(hi, 30)

    def test_kalibrasi_menulis_json_wajar(self):
        # gambar oranye (BGR 0,128,255) hue ~15, kotak label di sekelilingnya
        img = np.zeros((100, 100, 3), np.uint8)
        img[20:80, 40:60] = (0, 128, 255)
        tmp = Path(tempfile.mkdtemp())
        frames, label = tmp / "frame", tmp / "label"
        frames.mkdir()
        label.mkdir()
        cv2.imwrite(str(frames / "frame_0001.jpg"), img)
        (label / "frame_0001.txt").write_text("1 0.5 0.5 0.2 0.6\n")
        out = tmp / "warna.json"
        B.kalibrasi(frames, label, out, 60)
        data = json.loads(out.read_text())
        self.assertIn("teh", data)
        teh = data["teh"]
        self.assertTrue(teh)
        lo, hi = teh[0][0][0], teh[0][1][0]
        self.assertLessEqual(hi - lo, 40, "hue tidak boleh melebar ke semua warna")
        self.assertIn("fanta", data)          # tanpa contoh -> ambang bawaan

    def test_kalibrasi_dua_sesi(self):
        # dua folder sesi latih sekaligus: hitungan frame dijumlah
        img = np.zeros((100, 100, 3), np.uint8)
        img[20:80, 40:60] = (0, 128, 255)
        tmp = Path(tempfile.mkdtemp())
        for sesi in ("S1", "S2"):
            (tmp / "frame" / sesi).mkdir(parents=True)
            (tmp / "label" / sesi).mkdir(parents=True)
            cv2.imwrite(str(tmp / "frame" / sesi / "frame_0001.jpg"), img)
            (tmp / "label" / sesi / "frame_0001.txt").write_text(
                "1 0.5 0.5 0.2 0.6\n")
        out = tmp / "warna.json"
        B.kalibrasi([tmp / "frame" / "S1", tmp / "frame" / "S2"],
                    [tmp / "label" / "S1", tmp / "label" / "S2"], out, 60)
        data = json.loads(out.read_text())
        self.assertTrue(data["teh"])
        self.assertEqual(len(data["teh"]), 1)     # kedua sesi tergabung


if __name__ == "__main__":
    unittest.main()

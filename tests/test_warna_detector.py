"""Tes backend baseline HSV di vision.WarnaDetector (untuk uji robot-level)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

AKAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AKAR))

import numpy as np  # noqa: E402

import vision  # noqa: E402


class TesWarnaDetector(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.warna = self.tmp / "warna.json"
        self.warna.write_text(json.dumps(
            {"fanta": [[[0, 150, 100], [10, 255, 255]]],
             "teh": [[[0, 150, 100], [10, 255, 255]]]}))
        # bingkai hitam 480x640 + persegi merah 60x160 (h/w 2,7 -> bentuk botol)
        self.frame = np.zeros((480, 640, 3), dtype="uint8")
        self.frame[100:260, 200:260] = (0, 0, 255)

    def test_deteksi_merah_setegah_botol(self):
        det = vision.WarnaDetector(warna_path=str(self.warna))
        hasil = det.detect(self.frame)
        self.assertTrue(hasil)
        d = max(hasil, key=lambda x: x.w)
        self.assertEqual(d.label, "fanta")
        self.assertAlmostEqual(d.cx, 230 / 640, places=2)
        self.assertAlmostEqual(d.w, 60 / 640, places=2)
        self.assertAlmostEqual(d.h, 160 / 480, places=2)
        self.assertGreater(d.conf, 0.0)

    def test_tanpa_frame_kosong(self):
        det = vision.WarnaDetector(warna_path=str(self.warna))
        self.assertEqual(det.detect(None), [])

    def test_warna_belum_ada(self):
        with self.assertRaises(RuntimeError) as ctx:
            vision.WarnaDetector(warna_path=str(self.tmp / "tidak_ada.json"))
        self.assertIn("belum ada", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

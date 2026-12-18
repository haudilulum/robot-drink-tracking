"""Tes scripts/diagnosa_baseline.py pada gambar sintetis."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

AKAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AKAR))
sys.path.insert(0, str(AKAR / "scripts"))

import cv2  # noqa: E402
import diagnosa_baseline as D  # noqa: E402


class TesDiagnosa(unittest.TestCase):
    def test_kotak_kena_ambang(self):
        img = np.full((240, 320, 3), 255, np.uint8)
        img[40:200, 140:170] = (0, 128, 255)        # oranye, 30x160
        tmp = Path(tempfile.mkdtemp())
        cv2.imwrite(str(tmp / "f.jpg"), img)
        (tmp / "f.txt").write_text("1 0.484 0.5 0.094 0.667\n")
        warna = {"teh": [[[5, 80, 80], [25, 255, 255]]]}
        hasil = D.periksa(tmp / "f.jpg", tmp / "f.txt", warna)
        self.assertEqual(len(hasil), 1)
        r = hasil[0]
        self.assertGreater(r["cov"], 0.3)
        self.assertGreater(r["luas"], 0.004)
        self.assertGreater(r["aspek"], 1.15)

    def test_tidak_kena_ambang(self):
        img = np.full((240, 320, 3), 255, np.uint8)
        img[40:200, 140:170] = (0, 128, 255)
        tmp = Path(tempfile.mkdtemp())
        cv2.imwrite(str(tmp / "f.jpg"), img)
        (tmp / "f.txt").write_text("1 0.484 0.5 0.094 0.667\n")
        warna = {"teh": [[[90, 80, 80], [120, 255, 255]]]}     # hijau
        r = D.periksa(tmp / "f.jpg", tmp / "f.txt", warna)[0]
        self.assertLess(r["cov"], 0.05)
        self.assertEqual(r["luas"], 0.0)


if __name__ == "__main__":
    unittest.main()

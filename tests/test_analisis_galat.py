"""Tes scripts/analisis_galat.py: rincian FP/FN dan matriks konfusi."""
import csv
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

AKAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AKAR))
sys.path.insert(0, str(AKAR / "scripts"))

import cv2  # noqa: E402
import analisis_galat as A  # noqa: E402


class TesAnalisisGalat(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.frame = self.tmp / "frame"
        self.label = self.tmp / "label"
        self.frame.mkdir()
        self.label.mkdir()
        for i in range(3):
            cv2.imwrite(str(self.frame / f"f{i}.jpg"), np.zeros((100, 100, 3), np.uint8))
        # GT: f0 teh di (0.5,0.5) 0.2x0.2 ; f1 teh ; f2 tidak ada
        for nama, isi in (("f0.txt", "1 0.5 0.5 0.2 0.2\n"),
                          ("f1.txt", "1 0.5 0.5 0.2 0.2\n"),
                          ("f2.txt", "")):
            (self.label / nama).write_text(isi)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def tulis_pred(self, nama, baris):
        p = self.tmp / nama
        with open(p, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["frame", "label", "x1", "y1", "x2", "y2", "skor"])
            w.writerows(baris)
        return p

    def jalankan(self, baris):
        p = self.tulis_pred("pred.csv", baris)
        return A.analisis(self.frame, self.label, {"ai": p})

    def test_tp_kelas_beda_latar(self):
        # f0: tepat (TP) + fanta di kotak sama (kelas_beda)
        # f1: kotak di tempat lain (latar), GT terlewat
        h = self.jalankan([
            ["f0", "teh", 40, 40, 60, 60, 0.9],
            ["f0", "fanta", 40, 40, 60, 60, 0.8],
            ["f1", "teh", 2, 2, 12, 12, 0.7],
        ])["ai"]
        self.assertEqual(h["tp"], 1)
        self.assertEqual(len(h["fp"]["kelas_beda"]), 1)
        self.assertEqual(len(h["fp"]["latar"]), 1)
        self.assertEqual(len(h["fn"]["terlewat"]), 1)

    def test_dobel(self):
        h = self.jalankan([
            ["f0", "teh", 40, 40, 60, 60, 0.9],
            ["f0", "teh", 40, 40, 60, 60, 0.8],
        ])["ai"]
        self.assertEqual(h["tp"], 1)
        self.assertEqual(len(h["fp"]["dobel"]), 1)
        self.assertEqual(len(h["fn"]["terlewat"]), 1)     # f1 tak terdeteksi

    def test_konfusi(self):
        h = self.jalankan([["f0", "fanta", 40, 40, 60, 60, 0.9]])["ai"]
        self.assertEqual(h["konfusi"]["teh"]["fanta"], 1)

    def test_gt_kosong_semua_fp(self):
        h = self.jalankan([["f2", "teh", 40, 40, 60, 60, 0.9]])["ai"]
        self.assertEqual(h["tp"], 0)
        self.assertEqual(len(h["fp"]["latar"]), 1)


if __name__ == "__main__":
    unittest.main()

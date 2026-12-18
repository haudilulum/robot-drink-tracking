"""Saringan bentuk: kotak melebar-pendek (bayangan) ditolak."""
import sys
import unittest
from pathlib import Path

import numpy as np

AKAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AKAR))
import config as C  # noqa: E402
import vision  # noqa: E402


class NetPalsu:
    def __init__(self, keluar):
        self.keluar = keluar

    def setInput(self, b):        # noqa: N802
        pass

    def forward(self):
        return self.keluar


def _detektor(aspek_min):
    # dua kotak: botol tinggi (40x120) dan bayangan melebar (100x30)
    keluar = np.zeros((1, 6, 2), np.float32)
    keluar[0, :, 0] = [160, 160, 40, 120, 0.1, 0.9]     # teh, tinggi
    keluar[0, :, 1] = [100, 400, 100, 30, 0.2, 0.8]     # teh, melebar
    det = object.__new__(vision.YoloDetector)
    det.aspek_min = aspek_min
    det.net = NetPalsu(keluar)
    return det


class TesSaringanAspek(unittest.TestCase):
    def setUp(self):
        self.frame = np.zeros((480, 640, 3), np.uint8)

    def test_bayangan_ditolak(self):
        hasil = _detektor(C.YOLO_ASPEK_MIN).detect(self.frame)
        self.assertEqual(len(hasil), 1)
        self.assertGreater(hasil[0].h / hasil[0].w, 1.15)

    def test_tanpa_saringan_dua_kotak(self):
        hasil = _detektor(0).detect(self.frame)
        self.assertEqual(len(hasil), 2)

    def test_nilai_config_berarti(self):
        self.assertGreater(C.YOLO_ASPEK_MIN, 1.0)


if __name__ == "__main__":
    unittest.main()

"""Tes scripts/cek_label.py: validasi label YOLO hasil koreksi manual."""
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
import cek_label as K  # noqa: E402


class TesCekLabel(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.frame = self.tmp / "frame"
        self.label = self.tmp / "label"
        self.frame.mkdir()
        self.label.mkdir()
        for i in range(4):
            cv2.imwrite(str(self.frame / f"frame_000{i}.png"),
                        np.zeros((16, 16, 3), np.uint8))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def tulis(self, nama, isi):
        (self.label / nama).write_text(isi, encoding="utf-8")

    def semua(self, nama, *baris):
        self.tulis(nama, "\n".join(baris) + "\n")

    def bersihkan(self):
        for p in self.label.glob("*.txt"):
            p.unlink()

    def test_label_benar_tanpa_galat(self):
        self.semua("frame_0000.txt", "0 0.5 0.5 0.2 0.4", "1 0.8 0.5 0.1 0.3")
        self.tulis("frame_0001.txt", "")                 # kosong = tanpa botol
        self.tulis("frame_0002.txt", "0 0.3 0.4 0.2 0.2")
        self.tulis("frame_0003.txt", "1 0.6 0.6 0.2 0.2")
        galat, peringatan, stat = K.periksa(self.frame, self.label)
        self.assertEqual(galat, [])
        self.assertEqual(stat["kotak"], 4)
        self.assertEqual(stat["kosong"], 1)
        self.assertEqual(stat["per_kelas"], {"fanta": 2, "teh": 2})

    def test_jumlah_angka_salah(self):
        self.tulis("frame_0000.txt", "0 0.5 0.5 0.2\n")
        galat, *_ = K.periksa(self.frame, self.label)
        self.assertTrue(any("harus 5 angka" in g for g in galat))

    def test_kelas_di_luar_rentang(self):
        self.tulis("frame_0000.txt", "5 0.5 0.5 0.2 0.2\n")
        galat, *_ = K.periksa(self.frame, self.label)
        self.assertTrue(any("kelas 5" in g for g in galat))

    def test_koordinat_di_luar_0_1(self):
        self.tulis("frame_0000.txt", "0 1.2 0.5 0.2 0.2\n")
        galat, *_ = K.periksa(self.frame, self.label)
        self.assertTrue(any("di luar 0..1" in g for g in galat))

    def test_bukan_angka(self):
        self.tulis("frame_0000.txt", "0 a b c d\n")
        galat, *_ = K.periksa(self.frame, self.label)
        self.assertTrue(any("bukan angka" in g for g in galat))

    def test_kotak_dobel_peringatan(self):
        self.semua("frame_0000.txt", "0 0.5 0.5 0.2 0.2", "0 0.5 0.5 0.2 0.2")
        galat, peringatan, _ = K.periksa(self.frame, self.label)
        self.assertEqual(galat, [])
        self.assertTrue(any("dobel" in p for p in peringatan))

    def test_kotak_keluar_frame_peringatan(self):
        self.tulis("frame_0000.txt", "0 0.02 0.5 0.2 0.2\n")
        galat, peringatan, _ = K.periksa(self.frame, self.label)
        self.assertEqual(galat, [])
        self.assertTrue(any("keluar frame" in p for p in peringatan))

    def test_frame_tanpa_txt_dan_txt_nyasar(self):
        self.tulis("hantu.txt", "0 0.5 0.5 0.2 0.2\n")
        galat, peringatan, stat = K.periksa(self.frame, self.label)
        self.assertEqual(galat, [])
        self.assertTrue(any("tanpa .txt" in p for p in peringatan))
        self.assertTrue(any("tanpa frame" in p for p in peringatan))
        self.assertEqual(stat["tanpa_txt"], 4)

    def test_classes_txt_bukan_label_nyasar(self):
        self.tulis("classes.txt", "fanta\nteh\n")
        galat, peringatan, _ = K.periksa(self.frame, self.label)
        self.assertEqual(galat, [])
        self.assertFalse(any("classes.txt" in p for p in peringatan))

    def test_folder_label_tidak_ada(self):
        galat, _, _ = K.periksa(self.frame, self.tmp / "tidak")
        self.assertTrue(galat)
        self.assertIn("tidak ada", galat[0])

    def test_cli_kode_keluar(self):
        self.tulis("frame_0000.txt", "9 0.5 0.5 0.2 0.2\n")
        kode = K.main(["--frames", str(self.frame), "--label", str(self.label)])
        self.assertEqual(kode, 1)


if __name__ == "__main__":
    unittest.main()

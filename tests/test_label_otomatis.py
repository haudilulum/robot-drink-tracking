"""Tes scripts/label_otomatis.py tanpa model: detektor palsu."""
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
import config as C  # noqa: E402
import vision  # noqa: E402
import label_otomatis as L  # noqa: E402


class DetPalsu:
    """Kembalikan deteksi sesuai nama frame (dibaca dari ukuran/isi gambar)."""

    def __init__(self, peta):
        self.peta = peta          # nilai piksel [0,0,0] -> daftar Deteksi
        self.dipanggil = 0

    def detect(self, img):
        self.dipanggil += 1
        return list(self.peta.get(int(img[0, 0, 0]), []))


class TesLabelOtomatis(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.frames = self.tmp / "frame"
        self.frames.mkdir()
        for i, nilai in enumerate((10, 20, 30, 40)):
            img = np.full((48, 64, 3), nilai, np.uint8)
            cv2.imwrite(str(self.frames / f"frame_{i:04d}.png"), img)
        D = vision.Deteksi
        self.det = DetPalsu({
            10: [D("fanta", 0.40, 0.50, 0.20, 0.60, 0.90),
                 D("teh", 0.75, 0.50, 0.15, 0.50, 0.80)],
            20: [D("teh", 0.50, 0.50, 0.20, 0.40, 0.30)],       # skor rendah
            30: [],                                               # kosong
            40: [D("fanta", 0.05, 0.50, 0.08, 0.40, 0.95),       # terpotong kiri
                 D("teh", 0.50, 0.50, 0.20, 0.40, 0.10)],         # < conf: dibuang
        })
        self.out = self.tmp / "label"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def baca(self, nama):
        return (self.out / nama).read_text(encoding="utf-8").splitlines()

    def periksa(self):
        with open(self.out / "_periksa.csv", newline="", encoding="utf-8") as f:
            return {r["frame"]: r for r in csv.DictReader(f)}

    def test_format_yolo_dan_kelas(self):
        L.label_folder(self.frames, self.out, self.det, conf=0.25)
        baris = self.baca("frame_0000.txt")
        self.assertEqual(len(baris), 2)
        kls, cx, cy, w, h = baris[0].split()
        self.assertEqual(C.YOLO_KELAS[int(kls)], "fanta")
        self.assertAlmostEqual(float(cx), 0.40)
        self.assertAlmostEqual(float(h), 0.60)
        self.assertEqual(C.YOLO_KELAS[int(baris[1].split()[0])], "teh")
        self.assertEqual(self.baca("classes.txt"), C.YOLO_KELAS)

    def test_frame_kosong_tetap_punya_berkas_kosong(self):
        L.label_folder(self.frames, self.out, self.det)
        self.assertEqual(self.baca("frame_0002.txt"), [])

    def test_skor_di_bawah_conf_dibuang(self):
        L.label_folder(self.frames, self.out, self.det, conf=0.25)
        self.assertEqual(len(self.baca("frame_0003.txt")), 1)

    def test_status_periksa(self):
        h = L.label_folder(self.frames, self.out, self.det, periksa=0.5)
        p = self.periksa()
        self.assertEqual(p["frame_0000.png"]["status"], "OK")
        self.assertIn("skor_rendah", p["frame_0001.png"]["status"])
        self.assertIn("kosong", p["frame_0002.png"]["status"])
        self.assertIn("terpotong", p["frame_0003.png"]["status"])
        self.assertEqual(h["periksa"], 3)
        self.assertEqual(h["kotak"], 4)

    def test_label_lama_tidak_ditimpa(self):
        self.out.mkdir()
        (self.out / "frame_0000.txt").write_text("1 0.5 0.5 0.1 0.1\n")
        h = L.label_folder(self.frames, self.out, self.det)
        self.assertEqual(self.baca("frame_0000.txt"), ["1 0.5 0.5 0.1 0.1"])
        self.assertEqual(h["dilewati"], 1)
        self.assertEqual(self.periksa()["frame_0000.png"]["status"], "SUDAH_ADA")

    def test_timpa(self):
        self.out.mkdir()
        (self.out / "frame_0000.txt").write_text("1 0.5 0.5 0.1 0.1\n")
        L.label_folder(self.frames, self.out, self.det, timpa=True)
        self.assertEqual(len(self.baca("frame_0000.txt")), 2)

    def test_pratinjau(self):
        L.label_folder(self.frames, self.out, self.det, pratinjau=True)
        self.assertEqual(len(list((self.out / "_pratinjau").glob("*.jpg"))), 4)

    def test_bisa_dibaca_hitung_deteksi(self):
        """Label hasil skrip harus terbaca oleh evaluator yang sama."""
        import hitung_deteksi as H
        L.label_folder(self.frames, self.out, self.det)
        nama = [p.stem for p in sorted(self.frames.iterdir())]
        gt = H.baca_gt(self.out, nama, {n: (64, 48) for n in nama})
        self.assertEqual([k[0] for k in gt["frame_0000"]], ["fanta", "teh"])
        self.assertEqual(gt["frame_0002"], [])

    # ---- folder & multi-sesi -------------------------------------------
    def test_folder_label_mengganti_frame(self):
        self.assertEqual(L.folder_label(Path("/x/data/uji/frame/S1")),
                         Path("/x/data/uji/label/S1"))
        self.assertEqual(L.folder_label(Path("/x/data/uji/frame")),
                         Path("/x/data/uji/label"))

    def test_cari_sesi_dua_subfolder_dan_output(self):
        induk = self.tmp / "data" / "uji" / "frame"
        for sesi in ("S1", "S2"):
            (induk / sesi).mkdir(parents=True)
            cv2.imwrite(str(induk / sesi / "frame_0001.png"),
                        np.full((32, 32, 3), 50, np.uint8))
        sesi = L.cari_sesi(induk)
        self.assertEqual([p.name for p, _ in sesi], ["S1", "S2"])
        self.assertEqual([o for _, o in sesi],
                         [self.tmp / "data/uji/label/S1",
                          self.tmp / "data/uji/label/S2"])

    def test_cari_sesi_tunggal(self):
        self.assertEqual(L.cari_sesi(self.frames)[0][0], self.frames)

    def test_folder_tanpa_gambar_kosong(self):
        kosong = self.tmp / "kosong"
        (kosong / "S1").mkdir(parents=True)
        self.assertEqual(L.cari_sesi(kosong), [])


if __name__ == "__main__":
    unittest.main()

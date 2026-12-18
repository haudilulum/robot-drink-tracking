"""Tes scripts/isi_hasil_trial.py: menyimpulkan sukses dari CSV log."""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

AKAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AKAR))
sys.path.insert(0, str(AKAR / "scripts"))

import isi_hasil_trial as I  # noqa: E402

KOLOM = ["t_s", "state", "target", "label", "cx", "cy", "w", "conf",
         "jarak_cm", "pwm_kiri", "pwm_kanan"]


def baris(t, state, cx="", w="", jarak="", pwm="0.0"):
    return {"t_s": t, "state": state, "target": "teh", "label": "teh",
            "cx": cx, "cy": "0.5", "w": w, "conf": "0.9",
            "jarak_cm": jarak, "pwm_kiri": pwm, "pwm_kanan": pwm}


class TesSimpulkan(unittest.TestCase):
    def test_sukses_ultrasonik(self):
        hasil = I.simpulkan([baris(1.0, "CARI"),
                             baris(5.0, "DEKATI", "0.50", "0.16", "19.0"),
                             baris(5.3, "IDLE")])
        self.assertEqual(hasil[0], 1)
        self.assertAlmostEqual(hasil[1], 5.0)
        self.assertIn("ultrasonik", hasil[2])

    def test_sukses_lebar_kotak(self):
        hasil = I.simpulkan([baris(2.0, "DEKATI", "0.53", "0.20", "60.0"),
                             baris(2.3, "IDLE")])
        self.assertEqual(hasil[0], 1)
        self.assertIn("lebar", hasil[2])

    def test_rintangan_botol_menyamping(self):
        hasil = I.simpulkan([baris(3.0, "DEKATI", "0.90", "0.05", "15.0"),
                             baris(3.1, "IDLE")])
        self.assertEqual(hasil[0], 0)
        self.assertIn("rintangan", hasil[2])

    def test_idle_setelah_dekati_jarak_22_sukses(self):
        hasil = I.simpulkan([baris(5.0, "DEKATI", "0.52", "0.14", "22.0"),
                             baris(5.3, "IDLE")])
        self.assertEqual(hasil[0], 1)
        self.assertIn("verifikasi", hasil[2])

    def test_idle_setelah_dekati_jauh_gagal(self):
        hasil = I.simpulkan([baris(5.0, "DEKATI", "0.50", "0.05", "80.0"),
                             baris(5.3, "IDLE")])
        self.assertEqual(hasil[0], 0)

    def test_dihentikan_tombol_bukan_sampai(self):
        # S4-05: DEKATI berakhir di pwm 0.55/0.55, jarak 85 cm -> tombol
        hasil = I.simpulkan([baris(13.6, "DEKATI", "0.40", "0.09", "85.6",
                                  pwm="0.55"),
                             baris(13.7, "IDLE")])
        self.assertEqual(hasil[0], 0)
        self.assertIn("dihentikan tombol", hasil[2])

    def test_tidak_pernah_dekati(self):
        hasil = I.simpulkan([baris(1.0, "CARI"), baris(60.0, "CARI")])
        self.assertEqual(hasil[0], 0)
        self.assertAlmostEqual(hasil[1], 60.0)

    def test_log_kosong(self):
        self.assertEqual(I.simpulkan([])[0], 0)

    def test_menu_tulis_ke_csv(self):
        tmp = Path(tempfile.mkdtemp())
        with open(tmp / "hasil_trial.csv", "w", newline="",
                  encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["trial", "skenario", "metode", "sukses", "waktu_s",
                        "jarak_m", "catatan"])
            w.writerow(["S1-01", "S1", "ai", "", "", "", ""])
        with open(tmp / "S1-01.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=KOLOM)
            w.writeheader()
            w.writerows([baris(4.0, "DEKATI", "0.50", "0.16", "18.0"),
                         baris(4.3, "IDLE")])
        self.assertEqual(I.main(["--dir", str(tmp), "--tulis"]), 0)
        with open(tmp / "hasil_trial.csv", newline="", encoding="utf-8") as f:
            b = list(csv.DictReader(f))[0]
        self.assertEqual(b["sukses"], "1")
        self.assertEqual(b["waktu_s"], "4.0")
        self.assertIn("ultrasonik", b["catatan"])


if __name__ == "__main__":
    unittest.main()

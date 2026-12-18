"""Tes scripts/siapkan_trial.py: 50 baris, blok acak, S3 berimbang, tak menimpa."""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

AKAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AKAR))
sys.path.insert(0, str(AKAR / "scripts"))

import siapkan_trial as S  # noqa: E402


class TesSiapkanTrial(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def baca(self):
        with open(self.dir / "hasil_trial.csv", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_lima_puluh_baris_seimbang(self):
        self.assertEqual(S.main(["--dir", str(self.dir), "--seed", "7"]), 0)
        baris = self.baca()
        self.assertEqual(len(baris), 50)
        for s in S.SESI:
            self.assertEqual(sum(b["skenario"] == s for b in baris), 10)
        self.assertTrue(all(b["metode"] == "ai" for b in baris))
        self.assertEqual(len({b["trial"] for b in baris}), 50)
        self.assertTrue((self.dir / "urutan_trial.txt").exists())

    def test_s3_jarak_seimbang(self):
        S.main(["--dir", str(self.dir), "--seed", "1"])
        jarak = [b["jarak_m"] for b in self.baca() if b["skenario"] == "S3"]
        self.assertEqual(sorted(jarak), ["1"] * 4 + ["2"] * 3 + ["3"] * 3)
        lain = [b["jarak_m"] for b in self.baca() if b["skenario"] != "S3"]
        self.assertTrue(all(x == "" for x in lain))

    def test_urutan_blok_berbeda_antar_seed(self):
        S.main(["--dir", str(self.dir), "--seed", "1"])
        a = [b["skenario"] for b in self.baca()]
        S.main(["--dir", str(self.dir), "--seed", "2", "--timpa"])
        b = [b["skenario"] for b in self.baca()]
        self.assertNotEqual(a, b)

    def test_tidak_menimpa_yang_sudah_terisi(self):
        S.main(["--dir", str(self.dir)])
        baris = self.baca()
        baris[0]["sukses"] = "1"
        with open(self.dir / "hasil_trial.csv", "w", newline="",
                  encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=S.KOLOM)
            w.writeheader()
            w.writerows(baris)
        self.assertEqual(S.main(["--dir", str(self.dir)]), 1)
        self.assertEqual(self.baca()[0]["sukses"], "1")


if __name__ == "__main__":
    unittest.main()

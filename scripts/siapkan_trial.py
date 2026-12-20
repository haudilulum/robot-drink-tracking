#!/usr/bin/env python3
"""Siapkan Fase B: 50 trial kendali (5 skenario x 10 ulangan, AI saja).

Membuat:
- `<dir>/urutan_trial.txt` — urutan blok sesi yang sudah diacak (seed tetap
  supaya bisa diulang), beserta perintah `main.py --log` per kode trial;
- `<dir>/hasil_trial.csv` — kerangka 50 baris (trial, skenario, metode, sukses,
  waktu_s, jarak_m, catatan). S3 mendapat jarak awal 1/2/3 m secara acak dan
  berimbang; kolom `sukses`/`waktu_s`/`catatan` diisi manual setelah trial.

Berkas yang sudah berisi data tidak ditimpa kecuali memakai `--timpa`.
"""
import argparse
import csv
import random
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
SESI = ["S1", "S2", "S3", "S4", "S5"]
KOLOM = ["trial", "skenario", "metode", "sukses", "waktu_s", "jarak_m",
         "catatan"]


def cari_dir(eksplisit=None):
    if eksplisit:
        return Path(eksplisit)
    for calon in ("data/uji", "hasil_pi/data/uji"):
        p = AKAR / calon
        if p.is_dir():
            return p
    return AKAR / "data/uji"


def buat_baris(rng):
    urutan_sesi = SESI[:]
    rng.shuffle(urutan_sesi)
    baris, jarak_s3 = [], None
    for s in urutan_sesi:
        if s == "S3":
            # 10 ulangan: 1/2/3 m berimbang (4-3-3) lalu diacak
            jarak_s3 = [1, 1, 1, 1, 2, 2, 2, 3, 3, 3]
            rng.shuffle(jarak_s3)
        for i in range(1, 11):
            baris.append({
                "trial": f"{s}-{i:02d}", "skenario": s, "metode": "ai",
                "sukses": "", "waktu_s": "",
                "jarak_m": (jarak_s3[i - 1] if s == "S3" else ""),
                "catatan": "",
            })
    return urutan_sesi, baris


def main(argv=None):
    ap = argparse.ArgumentParser(description="Siapkan 50 trial Fase B")
    ap.add_argument("--dir", default=None,
                    help="folder data (default: data/uji atau hasil_pi/data/uji)")
    ap.add_argument("--seed", type=int, default=42,
                    help="seed urutan acak (default 42)")
    ap.add_argument("--timpa", action="store_true",
                    help="timpa hasil_trial.csv yang sudah berisi data")
    ap.add_argument("--vision", default=None,
                    help="backend visi dimasukkan ke perintah (mis. warna "
                         "untuk uji baseline)")
    args = ap.parse_args(argv)

    folder = cari_dir(args.dir)
    folder.mkdir(parents=True, exist_ok=True)
    hasil = folder / "hasil_trial.csv"

    if hasil.exists() and not args.timpa:
        with open(hasil, newline="", encoding="utf-8") as f:
            ada = any((b.get("sukses") or "").strip() or
                      (b.get("waktu_s") or "").strip()
                      for b in csv.DictReader(f))
        if ada:
            print(f"!! {hasil} sudah berisi data — tidak ditimpa "
                  "(pakai --timpa kalau memang mau mengulang dari nol)")
            return 1

    urutan, baris = buat_baris(random.Random(args.seed))
    with open(hasil, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=KOLOM)
        w.writeheader()
        w.writerows(baris)

    baris_urutan = [f"Urutan blok sesi (diacak, seed {args.seed}):",
                    "  " + " -> ".join(urutan), ""]
    for s in urutan:
        kode = [b for b in baris if b["skenario"] == s]
        baris_urutan.append(f"[{s}] {len(kode)} trial"
                            + (" — jarak awal: "
                               + ", ".join(str(b["jarak_m"]) + " m"
                                           for b in kode)
                               if s == "S3" else ""))
        for b in kode:
            baris_urutan.append(
                f"  {b['trial']}  ->  .venv/bin/python main.py "
                f"--log {folder}/{b['trial']}.csv --seconds 60"
                + (f" --vision {args.vision}" if args.vision else "")
                + (f"   (jarak awal {b['jarak_m']} m)" if s == "S3" else ""))
        baris_urutan.append("")
    (folder / "urutan_trial.txt").write_text("\n".join(baris_urutan) + "\n",
                                              encoding="utf-8")
    print(f"{len(baris)} trial -> {hasil}")
    print(f"urutan + perintah -> {folder / 'urutan_trial.txt'}")
    print("urutan blok: " + " -> ".join(urutan))
    return 0


if __name__ == "__main__":
    sys.exit(main())

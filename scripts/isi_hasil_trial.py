#!/usr/bin/env python3
"""Isi kolom `sukses`/`waktu_s` di hasil_trial.csv dari CSV log tiap trial.

Dipakai untuk 50 trial Fase B yang lognya belum dicatat manual. Aturannya
mengikuti jalur berhenti di main.py, dibaca dari baris state `DEKATI`
terakhir sebelum robot kembali `IDLE`:

- sukses 1 bila berhenti dari DEKATI karena botol dekat di depan
  (`jarak_cm <= JARAK_BERHENTI_CM` dan `|cx-0.5| <= US_TENGAH`) atau kotak
  membesar (`w >= W_BERHENTI`);
- sukses 0 bila log berakhir tanpa pernah DEKATI atau berhenti karena
  rintangan (`jarak <= JARAK_BERHENTI_CM` tetapi botol menyamping) /
  waktu habis di state CARI.
- `waktu_s` = t_s baris DEKATI terakhir (ketika robot memutuskan berhenti);
  kalau tidak sampai, t_s baris terakhir.

Nilai yang sudah diisi manual tidak ditimpa kecuali `--timpa`.
Nabrak/tidak nabrak tidak bisa diketahui dari log — verifikasi `catatan`
"auto" dengan rekaman sebelum dipakai di laporan.
"""
import argparse
import csv
import statistics
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR))
import config as C  # noqa: E402


def baca_log(path):
    baris = []
    with open(path, newline="", encoding="utf-8") as f:
        for b in csv.DictReader(f):
            try:
                b["t_s"] = float(b["t_s"])
            except (KeyError, TypeError, ValueError):
                continue
            baris.append(b)
    return baris


def simpulkan(baris):
    """-> (sukses 0/1/None, waktu_s, catatan)."""
    if not baris:
        return 0, "", "auto: log kosong"
    idx_dekati = [i for i, b in enumerate(baris) if b["state"] == "DEKATI"]
    if not idx_dekati:
        akhir = baris[-1]["state"]
        return 0, baris[-1]["t_s"], f"auto: tidak pernah DEKATI (akhir {akhir})"
    i = idx_dekati[-1]
    ekor = baris[i:]
    if baris[-1]["state"] != "IDLE":
        return 0, baris[-1]["t_s"], f"auto: belum berhenti (akhir {baris[-1]['state']})"

    dekat = [b for b in baris[i:i + 6] if b.get("cx")]
    lebar = [float(b["w"]) for b in dekat if b.get("w")]
    cx_akhir = float(dekat[-1]["cx"]) if dekat else None
    tengah = cx_akhir is not None and abs(cx_akhir - 0.5) <= C.US_TENGAH
    terakhir = [b for b in dekat if b.get("jarak_cm")]
    jarak = (float(terakhir[-1]["jarak_cm"]) if terakhir else None)
    w = statistics.median(lebar[-3:]) if lebar else None

    if w is not None and w >= C.W_BERHENTI and (tengah or cx_akhir is None):
        return 1, baris[i]["t_s"], f"auto: kotak w={w:.2f} (lebar berhenti)"
    if jarak is not None and jarak <= C.JARAK_BERHENTI_CM:
        if tengah:
            return 1, baris[i]["t_s"], f"auto: ultrasonik {jarak:.0f} cm"
        return 0, baris[i]["t_s"], f"auto: rintangan {jarak:.0f} cm, botol menyamping"
    if ekor and baris[-1]["state"] == "IDLE":
        return 0, baris[i]["t_s"], "auto: IDLE setelah DEKATI tanpa syarat berhenti"
    return 0, baris[-1]["t_s"], "auto: tidak sampai"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Isi sukses/waktu dari log trial")
    ap.add_argument("--dir", default=None,
                    help="folder data (default: data/uji atau hasil_pi/data/uji)")
    ap.add_argument("--tulis", action="store_true",
                    help="tulis ke hasil_trial.csv (tanpa ini hanya pratinjau)")
    ap.add_argument("--timpa", action="store_true",
                    help="timpa nilai yang sudah diisi manual")
    args = ap.parse_args(argv)

    if args.dir:
        folder = Path(args.dir)
    else:
        folder = next((AKAR / d for d in ("data/uji", "hasil_pi/data/uji")
                       if (AKAR / d).is_dir()), AKAR / "data/uji")
    hasil_path = folder / "hasil_trial.csv"
    if not hasil_path.exists():
        sys.exit(f"{hasil_path} belum ada — jalankan siapkan_trial.py dulu")

    with open(hasil_path, newline="", encoding="utf-8") as f:
        kumpulan = list(csv.DictReader(f))
        kolom = list(kumpulan[0].keys()) if kumpulan else []
    log = {p.stem: p for p in folder.glob("S*-*.csv")}
    jumlah_sukses = 0
    for baris in kumpulan:
        sukses, waktu, catatan = simpulkan(baca_log(log[baris["trial"]])) \
            if baris["trial"] in log else (0, "", "auto: log tidak ada")
        jumlah_sukses += sukses
        if args.tulis:
            if args.timpa or not baris.get("sukses", "").strip():
                baris["sukses"] = str(sukses)
            if args.timpa or not baris.get("waktu_s", "").strip():
                baris["waktu_s"] = f"{waktu:.1f}" if isinstance(waktu, float) else ""
            if args.timpa or not baris.get("catatan", "").strip():
                baris["catatan"] = catatan
        else:
            print(f"{baris['trial']}  sukses={sukses}  waktu={waktu:.1f}"
                  f"  {catatan}")

    if args.tulis:
        with open(hasil_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=kolom)
            w.writeheader()
            w.writerows(baris for baris in kumpulan if baris)
        print(f"ditulis ke {hasil_path}: {jumlah_sukses} sukses dari "
              f"{len(kumpulan)} trial")
    else:
        print(f"pratinjau: {jumlah_sukses} sukses dari {len(kumpulan)}; "
              "tambahkan --tulis untuk menyimpan")
    return 0


if __name__ == "__main__":
    sys.exit(main())

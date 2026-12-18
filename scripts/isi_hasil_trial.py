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
    """-> (sukses 0/1, waktu_s, catatan).

    Log hanya merekam state, bukan alasan berhenti. Dari DEKATI hanya ada dua
    jalan ke IDLE: `sampai()` (sukses) atau `gagal()` karena rintangan. Karena
    itu IDLE setelah DEKATI tanpa gejala rintangan dianggap sampai, dan jarak
    terakhir yang tercatat dipakai untuk memeriksa kriteria <= 25 cm.
    """
    if not baris:
        return 0, "", "auto: log kosong"
    dekati = [i for i, b in enumerate(baris) if b["state"] == "DEKATI"]
    if not dekati:
        return 0, baris[-1]["t_s"], f"auto: tidak pernah DEKATI (akhir {baris[-1]['state']})"
    i = dekati[-1]
    ekor = [baris[j] for j in dekati if j >= max(0, i - 9)]
    if baris[-1]["state"] != "IDLE":
        return 0, baris[-1]["t_s"], f"auto: belum berhenti (akhir {baris[-1]['state']})"

    cx = next((float(b["cx"]) for b in reversed(ekor) if b.get("cx")), None)
    w_list = [float(b["w"]) for b in ekor if b.get("w")]
    w = statistics.median(w_list[-3:]) if w_list else None
    jarak = next((float(b["jarak_cm"]) for b in reversed(ekor)
                  if b.get("jarak_cm")), None)
    tengah = cx is not None and abs(cx - 0.5) <= C.US_TENGAH
    t_dec = baris[i]["t_s"]

    if jarak is not None and jarak <= C.JARAK_BERHENTI_CM and not tengah:
        return 0, t_dec, f"auto: rintangan {jarak:.0f} cm, botol menyamping"
    if jarak is not None and jarak <= C.JARAK_BERHENTI_CM:
        return 1, t_dec, f"auto: ultrasonik {jarak:.0f} cm"
    if w is not None and w >= C.W_BERHENTI and tengah:
        return 1, t_dec, f"auto: kotak w={w:.2f} (lebar berhenti)"
    if jarak is not None and jarak <= 25.0:
        return 1, t_dec, (f"auto: berhenti setelah DEKATI, jarak {jarak:.0f} cm "
                          "(verifikasi)")
    if w is not None and w >= 0.16 and tengah:
        return 1, t_dec, (f"auto: berhenti setelah DEKATI, w={w:.2f} "
                          "(verifikasi)")
    return 0, t_dec, (f"auto: berhenti setelah DEKATI tanpa syarat dekat "
                      f"(jarak {jarak}, cx {cx}, w {w}) — cek")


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

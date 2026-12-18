#!/usr/bin/env python3
"""Ambil hasil pengujian dari Raspberry Pi ke laptop lewat SSH.

Dijalankan DI LAPTOP (Windows / macOS / Linux). Hanya butuh Python 3 dan
perintah `ssh` (Windows 10/11 sudah punya OpenSSH bawaan). Tidak butuh rsync,
scp, maupun pustaka tambahan.

Cara kerja: Pi membungkus folder data jadi tar.gz lalu dialirkan lewat SSH,
laptop membukanya ke folder bertanggal. Data lama di laptop tidak pernah
ditimpa, dan data di Pi tidak pernah dihapus.

Contoh:
    python scripts/ambil_data.py --host raspberrypi.local --user pi
    python scripts/ambil_data.py --host 192.168.1.20 --user haudil --log
    python scripts/ambil_data.py --host raspberrypi.local --user pi --juga foto/debug

Hasil (selalu folder yang sama, berkas lama ditimpa):
    hasil_pi/data/uji/...           (data/uji dari Pi, awalan 'data/' dibuang)
    hasil_pi/data/ringkasan.txt     (jumlah berkas + sha256)
    hasil_pi/data/journal.txt       (kalau --log)
"""

import argparse
import datetime as dt
import hashlib
import os
import shlex
import subprocess
import sys
import tarfile
from pathlib import Path

DEFAULT_DIR = "~/robot-drink-tracking"
DEFAULT_PATHS = ["data/uji"]
SERVICE = "robot-drink-tracking"


def folder_remote(path):
    """'~/x' -> "$HOME"/'x' supaya ~ tetap diperluas oleh shell di Pi."""
    if path == "~":
        return '"$HOME"'
    if path.startswith("~/"):
        return '"$HOME"/' + shlex.quote(path[2:])
    return shlex.quote(path)


def perintah_tar(folder, paths):
    """Shell di Pi: masuk folder, kumpulkan path yang ada, kirim tar.gz ke stdout."""
    daftar = " ".join(shlex.quote(p) for p in paths)
    return (
        f"cd {folder_remote(folder)} || exit 3; "
        "set --; "
        f"for p in {daftar}; do [ -e \"$p\" ] && set -- \"$@\" \"$p\"; done; "
        "[ $# -gt 0 ] || exit 4; "
        "tar czf - \"$@\""
    )


def ssh_dasar(args):
    cmd = [args.ssh]
    if args.port:
        cmd += ["-p", str(args.port)]
    if args.identitas:
        cmd += ["-i", args.identitas]
    tujuan = f"{args.user}@{args.host}" if args.user else args.host
    return cmd + [tujuan]


def anggota_aman(tar, tujuan):
    """Tolak path absolut / '..' / link keluar folder (tar dari jaringan)."""
    dasar = tujuan.resolve()
    aman = []
    for m in tar:
        target = (tujuan / m.name).resolve()
        if dasar != target and dasar not in target.parents:
            print(f"!! dilewati (keluar folder): {m.name}")
            continue
        if m.issym() or m.islnk() or m.isdev():
            print(f"!! dilewati (link/perangkat): {m.name}")
            continue
        aman.append(m)
    return aman


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blok in iter(lambda: f.read(1 << 20), b""):
            h.update(blok)
    return h.hexdigest()


def tulis_ringkasan(tujuan, args):
    berkas = sorted(p for p in tujuan.rglob("*")
                    if p.is_file() and p.name not in ("ringkasan.txt",))
    total = sum(p.stat().st_size for p in berkas)
    per_jenis = {}
    for p in berkas:
        per_jenis[p.suffix.lower() or "(tanpa)"] = per_jenis.get(
            p.suffix.lower() or "(tanpa)", 0) + 1

    baris = [
        f"diambil   : {dt.datetime.now():%Y-%m-%d %H:%M:%S}",
        f"dari      : {args.user + '@' if args.user else ''}{args.host}:{args.dir}",
        f"path      : {' '.join(args.paths)}",
        f"berkas    : {len(berkas)} ({total / 1e6:.2f} MB)",
        "per jenis : " + ", ".join(f"{k} {v}" for k, v in sorted(per_jenis.items())),
        "",
        "sha256  ukuran  berkas",
    ]
    for p in berkas:
        baris.append(f"{sha256(p)}  {p.stat().st_size}  {p.relative_to(tujuan).as_posix()}")
    (tujuan / "ringkasan.txt").write_text("\n".join(baris) + "\n", encoding="utf-8")
    return len(berkas), total, per_jenis


def ambil_journal(args, tujuan):
    cmd = ssh_dasar(args) + [
        f"journalctl -u {SERVICE} --no-pager -n {args.log_baris} 2>&1 || true"]
    hasil = subprocess.run(cmd, stdout=subprocess.PIPE)
    (tujuan / "journal.txt").write_bytes(hasil.stdout)
    print(f"   journal.txt  ({len(hasil.stdout.splitlines())} baris)")


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Salin data pengujian dari Raspberry Pi ke laptop (lewat SSH).")
    ap.add_argument("--host", default="raspberrypi.local",
                    help="alamat Pi: raspberrypi.local atau IP (default %(default)s)")
    ap.add_argument("--user", default=os.environ.get("PI_USER", "pi"),
                    help="user SSH di Pi (default %(default)s, atau env PI_USER)")
    ap.add_argument("--port", type=int, default=None, help="port SSH (default 22)")
    ap.add_argument("-i", "--identitas", default=None, help="kunci SSH (opsional)")
    ap.add_argument("--dir", default=DEFAULT_DIR,
                    help="folder repo di Pi (default %(default)s)")
    ap.add_argument("--juga", nargs="*", default=[], metavar="PATH",
                    help="path tambahan relatif ke repo, mis. foto/debug")
    ap.add_argument("--keluar", default="hasil_pi/data",
                    help="folder tujuan di laptop (default %(default)s)")
    ap.add_argument("--log", action="store_true",
                    help="ikut ambil journalctl service robot")
    ap.add_argument("--log-baris", type=int, default=2000)
    ap.add_argument("--ssh", default="ssh", help=argparse.SUPPRESS)  # untuk tes
    args = ap.parse_args(argv)
    args.paths = DEFAULT_PATHS + list(args.juga)

    tujuan = Path(args.keluar)
    tujuan.mkdir(parents=True, exist_ok=True)
    for lama in ("ringkasan.txt", "journal.txt"):
        (tujuan / lama).unlink(missing_ok=True)   # dibuat ulang di bawah
    print(f"== dari  : {args.user}@{args.host}:{args.dir}  ({' '.join(args.paths)})")
    print(f"== ke    : {tujuan}")

    cmd = ssh_dasar(args) + [perintah_tar(args.dir, args.paths)]
    try:
        proses = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    except FileNotFoundError:
        print("!! perintah 'ssh' tidak ditemukan. Windows: Settings > Apps > "
              "Optional features > OpenSSH Client.")
        return 2

    try:
        with tarfile.open(fileobj=proses.stdout, mode="r|gz") as tar:
            for m in tar:
                if m.name.startswith("data/"):
                    m.name = m.name[len("data/"):]   # data/uji -> uji
                if not m.name:
                    continue
                if m not in anggota_aman([m], tujuan):
                    continue
                tar.extract(m, tujuan, set_attrs=False)
    except tarfile.ReadError:
        pass   # stream kosong: penyebabnya dari kode keluar ssh di bawah
    kode = proses.wait()

    if kode != 0:
        pesan = {
            3: f"folder {args.dir} tidak ada di Pi (pakai --dir).",
            4: f"tidak ada data di Pi: {' '.join(args.paths)} belum dibuat.",
            255: "SSH gagal: cek --host/--user, Pi menyala, dan satu jaringan.",
        }.get(kode, f"ssh keluar dengan kode {kode}.")
        print(f"!! {pesan}")
        return 1

    if args.log:
        ambil_journal(args, tujuan)

    n, total, per_jenis = tulis_ringkasan(tujuan, args)
    print(f"== selesai: {n} berkas, {total / 1e6:.2f} MB")
    for k, v in sorted(per_jenis.items()):
        print(f"   {k:8s} {v}")
    print(f"   daftar + sha256: {tujuan / 'ringkasan.txt'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

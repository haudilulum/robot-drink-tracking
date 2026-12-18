#!/usr/bin/env python3
"""Pastikan skrip scripts/ memakai interpreter yang punya OpenCV.

Skrip di `scripts/` boleh dijalankan dari laptop (Windows/macOS/Linux) maupun
Pi. Kalau interpreter yang dipakai tidak punya cv2, modul ini:

1. menjalankan ulang dengan `.venv` repo kalau sudah ada
   (`.venv/bin/python` di Linux/macOS, `.venv/Scripts/python.exe` di Windows);
2. kalau `.venv` belum ada DAN ini bukan Pi (mesin x86/arm64 laptop), membuat
   `.venv` lalu memasang `requirements.txt` (butuh internet) — supaya di laptop
   cukup satu perintah `python3 scripts/...`;
3. kalau masih gagal, keluar dengan pesan cara memasang.

Di Pi (armv7l) langkah 2 sengaja dilewati: OpenCV di sana harus dari piwheels
lewat `bash scripts/install_pi.sh`, bukan pip biasa.

Pakai di baris paling atas skrip, sebelum `import cv2`:

    import _interp; _interp.siapkan()
"""
import importlib.util
import os
import platform
import subprocess
import sys
from pathlib import Path

_DITANDAI = "ROBOT_PAKAI_VENV"
_TANDA_PASANG = ".venv_dipasang"      # penanda: jangan coba pasang dua kali
PINDAI = ("armv7l", "armv6l")         # Raspberry Pi 32-bit


def calon_venv(akar):
    """Interpreter .venv yang mungkin ada, urut: Linux/macOS lalu Windows."""
    return [akar / ".venv" / "bin" / "python",
            akar / ".venv" / "Scripts" / "python.exe",
            akar / "venv" / "bin" / "python",
            akar / "venv" / "Scripts" / "python.exe"]


def _venv_baru(akar):
    """Buat .venv lalu pasang requirements.txt (laptop saja)."""
    if os.environ.get("ROBOT_JANGAN_PASANG") == "1":
        return None
    if (akar / _TANDA_PASANG).exists():
        return None                    # sudah pernah dicoba dan gagal
    print("== .venv belum ada: membuat dan memasang requirements.txt "
          "(sekali saja, butuh internet)...", flush=True)
    try:
        subprocess.check_call([sys.executable, "-m", "venv", str(akar / ".venv")])
        venv = next(p for p in calon_venv(akar) if p.exists())
        subprocess.check_call([str(venv), "-m", "pip", "install", "-q",
                               "-r", str(akar / "requirements.txt")])
    except (subprocess.CalledProcessError, StopIteration) as e:
        print(f"!! gagal memasang otomatis: {e}", file=sys.stderr)
        try:
            (akar / _TANDA_PASANG).write_text("gagal\n", encoding="utf-8")
        except OSError:
            pass
        return None
    return venv


def siapkan():
    """Loncat ke interpreter .venv kalau cv2 tidak ada di interpreter ini."""
    if importlib.util.find_spec("cv2") is not None:
        return

    akar = Path(__file__).resolve().parent.parent
    venv = next((p for p in calon_venv(akar) if p.exists()), None)
    if venv is None and platform.machine() not in PINDAI:
        venv = _venv_baru(akar)
    if venv is not None and os.environ.get(_DITANDAI) != "1":
        os.environ[_DITANDAI] = "1"
        argv = [str(venv), str(Path(sys.argv[0]).resolve()), *sys.argv[1:]]
        if os.name == "nt":
            # os.execv di Windows tidak mengganti proses dengan bersih.
            sys.exit(subprocess.call(argv))
        os.execv(str(venv), argv)

    sys.exit(
        "!! OpenCV (cv2) tidak ditemukan di interpreter ini.\n"
        f"   Jalankan dengan: {akar}/.venv/bin/python {sys.argv[0]}\n"
        "   (Windows: .venv\\Scripts\\python.exe)\n"
        "   atau pasang:     bash scripts/install_pi.sh   (di Pi)\n"
        "                    python3 -m venv .venv && .venv/bin/pip install "
        "-r requirements.txt   (di laptop)")

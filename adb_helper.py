#!/usr/bin/env python3
"""Modul Komunikasi ADB, Binary Capture, Streaming Real-Time, dan Deteksi Perangkat."""

import shutil
import subprocess


def run_adb_cmd(device_id, *, args, timeout=15):
    """Menjalankan perintah ADB berbasis teks ke perangkat target."""
    if not device_id:
        raise RuntimeError("Pilih perangkat HP terlebih dahulu.")
    command = ["adb", "-s", device_id, *args]

    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(detail or "Perintah ADB gagal dieksekusi.")
    return result.stdout.strip()


def run_adb_binary(device_id, *, args, timeout=20):
    """Menjalankan perintah ADB berbasis binary (seperti screencap -p)."""
    if not device_id:
        raise RuntimeError("Pilih perangkat HP terlebih dahulu.")
    command = ["adb", "-s", device_id, *args]

    result = subprocess.run(command, capture_output=True, timeout=timeout)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="ignore").strip()
        raise RuntimeError(detail or "Perintah binary ADB gagal.")
    return result.stdout


def start_adb_stream(device_id, *, args):
    """Membuka proses streaming berkelanjutan (logcat, getevent, atau screenrecord)."""
    if not device_id:
        raise RuntimeError("Pilih perangkat HP terlebih dahulu.")
    command = ["adb", "-s", device_id, *args]
    return subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        universal_newlines=True,
    )


def get_adb_devices():
    """Mengambil daftar perangkat ADB yang terhubung serta yang belum diotorisasi."""
    result = subprocess.run(["adb", "devices"], capture_output=True, text=True, timeout=10)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ADB gagal mendeteksi perangkat.")

    devices = []
    unauthorized = []
    for line in result.stdout.splitlines()[1:]:
        parts = line.strip().split()
        if len(parts) >= 2:
            if parts[1] == "device":
                devices.append(parts[0])
            elif parts[1] == "unauthorized":
                unauthorized.append(parts[0])
    return devices, unauthorized
    
def _ensure_adb():
    if shutil.which("adb") is None:
        raise RuntimeError("Perintah 'adb' tidak ditemukan di PATH sistem.")


def run_adb_cmd(device_id, args=None, timeout=15, **kwargs):
    """Menjalankan perintah ADB berbasis teks ke perangkat target."""
    if args is None:
        args = kwargs.get("args", [])
    if not device_id:
        raise RuntimeError("Pilih perangkat HP terlebih dahulu.")
    _ensure_adb()
    command = ["adb", "-s", device_id, *args]

    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Perintah ADB melewati batas waktu ({timeout}s).") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(detail or "Perintah ADB gagal dieksekusi.")
    return result.stdout.strip()


def detect_ios_devices():
    """Mendeteksi perangkat iOS/iPadOS via idevice_id jika tersedia."""
    if shutil.which("idevice_id") is None:
        return []
    try:
        res = subprocess.run(["idevice_id", "-l"], capture_output=True, text=True, timeout=5)
        if res.returncode != 0:
            return []
        return [{"udid": line.strip(), "source": "idevice_id"} for line in res.stdout.splitlines() if line.strip()]
    except Exception:
        return []


def get_ios_basic_info(udid):
    """Mengambil informasi dasar perangkat iOS via ideviceinfo jika tersedia."""
    if not udid or shutil.which("ideviceinfo") is None:
        return {}
    info = {}
    try:
        res = subprocess.run(["ideviceinfo", "-u", udid], capture_output=True, text=True, timeout=6)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    info[k.strip()] = v.strip()
    except Exception:
        pass
    return info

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


def detect_ios_devices():
    """Mendeteksi iPhone/iOS jika idevice_id atau pymobiledevice3 tersedia di sistem."""
    found = []
    idevice_bin = shutil.which("idevice_id")
    if idevice_bin:
        try:
            res = subprocess.run([idevice_bin, "-l"], capture_output=True, text=True, timeout=5)
            for line in res.stdout.splitlines():
                udid = line.strip()
                if udid:
                    found.append({"udid": udid, "source": "idevice_id"})
        except Exception:
            pass

    if not found and shutil.which("pymobiledevice3"):
        try:
            res = subprocess.run(["pymobiledevice3", "usbmux", "list"], capture_output=True, text=True, timeout=6)
            for line in res.stdout.splitlines():
                if "UniqueDeviceID" in line or "udid" in line.lower():
                    found.append({"udid": line.strip(), "source": "pymobiledevice3"})
        except Exception:
            pass

    return found


def get_ios_basic_info(udid):
    """Mengambil informasi dasar iPhone jika ideviceinfo tersedia."""
    info = {}
    ideviceinfo_bin = shutil.which("ideviceinfo")
    if ideviceinfo_bin:
        try:
            res = subprocess.run([ideviceinfo_bin, "-u", udid], capture_output=True, text=True, timeout=6)
            for line in res.stdout.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    info[k.strip()] = v.strip()
        except Exception:
            pass
    return info

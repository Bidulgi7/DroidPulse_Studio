#!/usr/bin/env python3
"""Modul Ekstraksi Raw Data Hardware, OS, Jaringan Seluler/Wi-Fi, Memori, Baterai, & Kontrol Android."""

import re


class OSFeaturesHandler:
    def __init__(self, run_adb_func):
        self.run_adb_func = run_adb_func

    def get_static_hardware_specs(self, device_id):
        """Diambil 1 KALI saja saat perangkat terhubung (Model, Chipset, Resolusi, Refresh Rate, Storage FS, OS, Kernel)."""
        specs = {
            "brand_model": "-", "chipset": "-", "abi": "-", "cpu_cores": "-",
            "android_ver": "-", "security_patch": "-", "kernel": "-",
            "renderer": "Android GPU / OpenGL ES", "resolution": "-", "density": "-",
            "refresh_rate": "60 Hz", "fs_type": "Internal Flash (UFS / eMMC)"
        }
        try:
            cmd = (
                "getprop; echo '===UNAME==='; uname -r; "
                "echo '===NPROC==='; nproc; "
                "echo '===WMSIZE==='; wm size; "
                "echo '===WMDENS==='; wm density; "
                "echo '===GLES==='; dumpsys SurfaceFlinger | grep -m 1 'GLES:'; "
                "echo '===DISP==='; dumpsys display | grep -E 'fps=|mDefaultMode' | head -n 3; "
                "echo '===FSTYPE==='; df -T /data 2>/dev/null | tail -n 1"
            )
            raw = self.run_adb_func(device_id, args=["shell", cmd], timeout=5)
            sections = raw.split("===")

            prop_map = {}
            for line in sections[0].splitlines():
                m = re.match(r"\[([^\]]+)\]:\s*\[([^\]]*)\]", line.strip())
                if m:
                    prop_map[m.group(1)] = m.group(2)

            brand = prop_map.get("ro.product.brand", "").capitalize()
            model = prop_map.get("ro.product.model", "")
            code = prop_map.get("ro.product.device", "")
            specs["brand_model"] = f"{brand} {model} ({code})".strip()
            specs["chipset"] = (prop_map.get("ro.soc.model") or prop_map.get("ro.board.platform") or "-").upper()
            specs["abi"] = prop_map.get("ro.product.cpu.abi", "-")
            specs["android_ver"] = f"Android {prop_map.get('ro.build.version.release', '-')} (API {prop_map.get('ro.build.version.sdk', '-')})"
            specs["security_patch"] = prop_map.get("ro.build.version.security_patch", "-")

            for i in range(1, len(sections) - 1, 2):
                tag = sections[i].strip()
                val = sections[i + 1].strip()
                if tag == "UNAME" and val:
                    specs["kernel"] = val
                elif tag == "NPROC" and val.isdigit():
                    specs["cpu_cores"] = f"{val} Core Aktif"
                elif tag == "WMSIZE":
                    m = re.search(r"(\d+x\d+)", val)
                    if m:
                        specs["resolution"] = f"{m.group(1)} piksel"
                elif tag == "WMDENS":
                    m = re.search(r"(\d+)", val)
                    if m:
                        specs["density"] = f"{m.group(1)} DPI"
                elif tag == "GLES" and "GLES:" in val:
                    specs["renderer"] = val.split("GLES:", 1)[1].strip()[:75]
                elif tag == "DISP":
                    m_fps = re.search(r"fps=([\d.]+)", val)
                    if m_fps:
                        specs["refresh_rate"] = f"{float(m_fps.group(1)):.0f} Hz"
                elif tag == "FSTYPE" and val:
                    cols = val.split()
                    if len(cols) >= 2:
                        fs_name = cols[1].upper()
                        specs["fs_type"] = f"Internal Flash ({fs_name})"
        except Exception:
            pass
        return specs
        
    def get_realtime_fast_snapshot(self, device_id, include_processes=False, include_network=False):
        """Mengambil semua data dinamis dalam SATU KALI koneksi ADB (< 150ms)."""
        script = (
            "echo '===STAT==='; head -n 1 /proc/stat; "
            "echo '===MEM==='; head -n 25 /proc/meminfo; "
            "echo '===NET==='; cat /proc/net/dev; "
            "echo '===CPUFREQ==='; cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq 2>/dev/null; "
            "echo '===GPUFREQ==='; "
            "cat /sys/module/ged/parameters/gpu_loading /sys/class/kgsl/kgsl-3d0/gpu_busy_percentage /sys/class/misc/mali0/device/utilization /sys/class/devfreq/*mali*/load /sys/class/devfreq/*gpu*/load /sys/class/kgsl/kgsl-3d0/gpuclk 2>/dev/null | head -n 1; "
            "echo '===GPUACT==='; "
            "grep -iE 'mali|gpu|kgsl|pvrsrv|g3d' /proc/interrupts 2>/dev/null; "
            "dumpsys SurfaceFlinger 2>/dev/null | grep -E 'Total FPS|flips=|totalFrames=|numFrames=|GLES|HWC' | head -n 12; "
            "echo '===TEMP==='; "
            "for z in /sys/class/thermal/thermal_zone*; do "
            "t=$(cat \"$z/type\" 2>/dev/null); v=$(cat \"$z/temp\" 2>/dev/null); "
            "[ -n \"$v\" ] && echo \"$t:$v\"; done | head -n 12; "
            "dumpsys thermalservice 2>/dev/null | grep -E 'mValue=|Temperature\\{' | head -n 4; "
            "echo '===UPTIME==='; cat /proc/uptime; "
            "echo '===BAT==='; dumpsys battery; "
            "echo '===CURR==='; "
            "cat /sys/class/power_supply/battery/current_now /sys/class/power_supply/battery/current_avg /sys/devices/platform/battery/FG_Battery_CurrentConsumption 2>/dev/null | head -n 1 | sed 's/^/SYS_UA=/'; "
            "dumpsys batteryproperties 2>/dev/null | grep -iE 'current|charge' | head -n 4; "
            "echo '===DF==='; df -h /sdcard | tail -n 1; "
            "echo '===PWR==='; dumpsys power | grep -E 'mWakefulness=|Display Power:' | head -n 2; "
            "echo \"LOWPWR=$(settings get global low_power 2>/dev/null)\"; "
            "echo '===ACT==='; dumpsys window displays | grep -E 'mRotation=|userRotation=' | head -n 1; "
            "dumpsys activity activities | grep -E 'mResumedActivity|mFocusedApp' | head -n 1; "
            "echo '===IPDNS==='; ip -4 addr show 2>/dev/null | grep 'inet ' | grep -v '127.0.0.1'; "
            "echo \"DNS1=$(getprop net.dns1)\"; echo \"DNS2=$(getprop net.dns2)\"; "
            "dumpsys connectivity 2>/dev/null | grep -oE 'DnsAddresses: \\[[^]]+\\]' | head -n 2"
        )
        if include_network:
            script += (
                "; echo '===NETINFO==='; "
                "echo \"WIFI_ON=$(settings get global wifi_on)\"; "
                "echo \"DATA_ON=$(settings get global mobile_data)\"; "
                "echo \"OP=$(getprop gsm.operator.alpha)\"; "
                "echo \"NETGEN=$(getprop gsm.network.type)\"; "
                "dumpsys wifi | grep -E 'mNetworkInfo|SSID:|RSSI:' | head -n 6; "
                "dumpsys telephony.registry | grep -iE 'rsrp=|dbm=' | head -n 2"
            )
        if include_processes:
            script += (
                "; echo '===PROCS==='; "
                "head -n 1 /proc/[0-9]*/stat 2>/dev/null; "
                "echo '===STATM==='; "
                "head -n 1 /proc/[0-9]*/statm 2>/dev/null; "
                "echo '===CMD==='; "
                "ps -A -o PID,USER,ARGS 2>/dev/null"
            )
        script += "; true"
        raw = self.run_adb_func(device_id, args=["shell", script], timeout=6)
        parts = raw.split("===")
        data_map = {}
        for i in range(1, len(parts) - 1, 2):
            data_map[parts[i].strip()] = parts[i + 1].strip()
        return data_map


    def get_process_table(self, device_id):
        """Mengambil tabel proses real-time (top) dan total beban CPU (%)."""
        processes = []
        total_cpu_usage = 0.0
        try:
            output_top = self.run_adb_func(device_id, args=["shell", "top", "-n", "1", "-b"], timeout=4)
            if not output_top:
                output_top = self.run_adb_func(device_id, args=["shell", "top", "-n", "1"], timeout=4)
            if not output_top:
                return [], 0.0

            header_found = False
            for line in output_top.splitlines():
                line_str = line.strip()
                if not line_str:
                    continue

                if "PID" in line_str and (
                    "USER" in line_str or "ARGS" in line_str or "NAME" in line_str or "CPU" in line_str
                ):
                    header_found = True
                    continue

                if not header_found:
                    continue

                tokens = line_str.split(None, 11)
                if len(tokens) >= 12:
                    pid, user, pr, ni, virt, res, shr, stat, cpu, mem, time_val, cmd = tokens
                elif len(tokens) >= 9:
                    pid, user = tokens[0], tokens[1]
                    cpu, mem = tokens[2], tokens[3]
                    cmd = tokens[-1]
                    pr, ni, virt, res, shr, stat, time_val = "-", "-", "-", "-", "-", "S", "-"
                else:
                    continue

                if not pid.isdigit():
                    continue

                try:
                    total_cpu_usage += float(cpu.replace("%", "").strip())
                except ValueError:
                    pass

                if stat.startswith("R"):
                    status_display = "Aktif Berjalan (R)"
                elif stat.startswith("S") or stat.startswith("D"):
                    status_display = "Siaga / Tidur (S)"
                elif stat.startswith("T"):
                    status_display = "Ditahan (T)"
                elif stat.startswith("Z"):
                    status_display = "Zombie (Z)"
                else:
                    status_display = f"Status ({stat})"

                cpu_pct = cpu if cpu.endswith("%") else cpu + "%"
                mem_pct = mem if mem.endswith("%") else mem + "%"

                processes.append(
                    (pid, user, status_display, pr, ni, virt, res, shr, cpu_pct, mem_pct, time_val, cmd)
                )
        except Exception:
            pass

        return processes, min(100.0, total_cpu_usage / 4.0)


    def parse_app_meminfo_friendly(self, device_id, pkg_name):
        """Mengolah raw data dumpsys meminfo menjadi tabel komponen memori ramah pemula (dalam MB)."""
        raw = self.run_adb_func(device_id, args=["shell", "dumpsys", "meminfo", pkg_name], timeout=10)
        rows = []
        desc_map = {
            "Native Heap": ("Memori C/C++ & Mesin Native", "Digunakan oleh engine grafis, audio, dan library inti aplikasi."),
            "Dalvik Heap": ("Memori Kode Java / Kotlin", "Menyimpan objek logika aplikasi & antarmuka yang sedang berjalan."),
            "Dalvik Other": ("Memori Tambahan Runtime ART", "Struktur internal Android Runtime untuk mengeksekusi aplikasi."),
            "Stack": ("Memori Antrean Thread (Stack)", "Menyimpan jejak pemanggilan fungsi di setiap proses latar belakang."),
            "Ashmem": ("Memori Berbagi (Shared Memory)", "Area pertukaran data cepat antar komponen sistem & aplikasi."),
            "Other dev": ("Memori Driver Perangkat", "Alokasi memori untuk komunikasi dengan driver hardware."),
            ".so mmap": ("Library Native (.so)", "File pustaka mesin aplikasi yang dimuat langsung ke RAM."),
            ".apk mmap": ("File Paket Aplikasi (.apk)", "Bagian aset & sumber daya APK yang sedang dipetakan di RAM."),
            ".dex mmap": ("Kode Terkompilasi (.dex)", "Instruksi program Android yang siap dijalankan prosesor."),
            ".oat mmap": ("Kode Optimasi Sistem (.oat)", "Hasil kompilasi cepat agar aplikasi terbuka lebih responsif."),
            "GL mtrack": ("Memori Grafis OpenGL", "Tekstur layar, animasi, dan elemen visual yang dirender GPU."),
            "EGL mtrack": ("Memori Tampilan Layar (EGL)", "Buffer frame gambar sebelum ditampilkan ke layar HP."),
            "TOTAL": ("TOTAL RAM TERPAKAI APLIKASI", "Jumlah keseluruhan RAM fisik yang sedang dipakai aplikasi ini."),
        }

        for line in raw.splitlines():
            s = line.strip()
            for key, (friendly_name, explanation) in desc_map.items():
                if s.startswith(key + " ") or s.startswith(key + "\t"):
                    nums = [int(x) for x in re.findall(r"\b\d+\b", s[len(key):])]
                    if nums:
                        pss_mb = nums[0] / 1024.0
                        rows.append((friendly_name, f"{pss_mb:.2f} MB", explanation))
                    break

        return rows, raw


    def ping_internet_from_phone(self, device_id):
        """Menguji latensi internet (Ping) langsung dari HP ke 8.8.8.8."""
        try:
            out = self.run_adb_func(device_id, args=["shell", "ping", "-c", "2", "-W", "2", "8.8.8.8"], timeout=6)
            m = re.search(r"time=([\d.]+)\s*ms", out)
            if m:
                ms = float(m.group(1))
                status = "Sangat Cepat (Stabil)" if ms < 50 else ("Normal" if ms < 120 else "Agak Lambat")
                return f"{ms:.1f} ms — {status}"
            return "Tidak ada balasan (Cek kuota/koneksi HP)"
        except Exception:
            return "Gagal Ping (HP sedang offline)"


    def set_power_saver_mode(self, device_id, enable=True):
        """Mengaktifkan atau menonaktifkan Mode Hemat Daya (Battery Saver) di HP."""
        val = "1" if enable else "0"
        self.run_adb_func(device_id, args=["shell", "settings", "put", "global", "low_power", val], timeout=5)
        try:
            self.run_adb_func(device_id, args=["shell", "cmd", "power", "set-mode", val], timeout=4)
        except Exception:
            pass

    def set_screen_brightness(self, device_id, level_0_to_255):
        """Mengatur tingkat kecerahan layar HP (0 - 255) untuk menghemat baterai."""
        self.run_adb_func(device_id, args=["shell", "settings", "put", "system", "screen_brightness_mode", "0"], timeout=3)
        self.run_adb_func(device_id, args=["shell", "settings", "put", "system", "screen_brightness", str(level_0_to_255)], timeout=3)

    def set_app_standby_state(self, device_id, pkg_name, hibernate=True):
        """Menidurkan atau membangunkan aplikasi latar belakang."""
        state_str = "true" if hibernate else "false"
        bg_mode = "ignore" if hibernate else "allow"
        self.run_adb_func(device_id, args=["shell", "am", "set-inactive", pkg_name, state_str], timeout=5)
        try:
            self.run_adb_func(
                device_id,
                args=["shell", "cmd", "appops", "set", pkg_name, "RUN_IN_BACKGROUND", bg_mode],
                timeout=5,
            )
        except Exception:
            pass

    def send_text_to_device(self, device_id, text):
        """Mengirim teks dari laptop untuk diketikkan ke kolom aktif di HP."""
        escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace(" ", "%s")
        self.run_adb_func(device_id, args=["shell", "input", "text", f'"{escaped}"'], timeout=6)

    def get_device_clipboard(self, device_id):
        """Mengambil teks dari clipboard HP bila diizinkan sistem."""
        try:
            out = self.run_adb_func(device_id, args=["shell", "cmd", "clipboard", "get"], timeout=4)
            if out and "error" not in out.lower() and "unknown" not in out.lower():
                return out
        except Exception:
            pass
        try:
            out = self.run_adb_func(
                device_id,
                args=["shell", "service", "call", "clipboard", "2", "s16", "com.android.shell"],
                timeout=4,
            )
            matches = re.findall(r"'([^']+)'", out)
            if matches:
                cleaned = "".join(matches).replace(".", "").strip()
                if cleaned:
                    return cleaned
        except Exception:
            pass
        return ""

    def list_android_directory(self, device_id, path="/sdcard"):
        """Menjelajahi isi direktori HP dengan format ls -la."""
        entries = []
        try:
            out = self.run_adb_func(device_id, args=["shell", "ls", "-la", path], timeout=6)
            for line in out.splitlines():
                line = line.strip()
                if not line or line.startswith("total"):
                    continue
                parts = line.split(None, 7)
                if len(parts) >= 8:
                    perms, _, _, _, size, date_str, time_str, name = parts
                    if name in (".", ".."):
                        continue
                    ftype = "Folder Direktori" if perms.startswith("d") else ("File Link" if perms.startswith("l") else "File Biasa")
                    entries.append((ftype, name, size, f"{date_str} {time_str}", perms))
        except Exception as exc:
            raise RuntimeError(f"Gagal membuka direktori {path}: {exc}")
        return entries

    def delete_android_path(self, device_id, target_path):
        """Menghapus file/folder di HP dengan proteksi direktori utama."""
        safe_blocked = ("/", "/sdcard", "/sdcard/", "/system", "/data", "/storage", "/storage/emulated/0")
        if target_path.rstrip("/") in safe_blocked:
            raise RuntimeError("Akses ditolak: Direktori utama sistem tidak boleh dihapus!")
        self.run_adb_func(device_id, args=["shell", "rm", "-rf", f'"{target_path}"'], timeout=10)

    def get_package_detail(self, device_id, pkg_name):
        """Mengambil atribut utama paket aplikasi."""
        out = self.run_adb_func(device_id, args=["shell", "dumpsys", "package", pkg_name], timeout=6)
        details = []
        for line in out.splitlines():
            s = line.strip()
            if any(k in s for k in ("versionName=", "versionCode=", "codePath=", "dataDir=", "firstInstallTime=")):
                details.append(s)
        return "\n".join(details[:10]) if details else "Detail paket tidak ditemukan."



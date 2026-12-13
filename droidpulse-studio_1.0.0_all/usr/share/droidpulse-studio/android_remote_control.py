#!/usr/bin/env python3
"""Android Remote Control Center: Clean Sidebar Navigation + Rich Telemetry + Beginner-Friendly Controls."""

import os
import re
import subprocess
import time
import threading
import tkinter as tk
from collections import deque
from datetime import datetime
from tkinter import ttk, filedialog, messagebox, simpledialog, font as tkfont

from adb_helper import (
    run_adb_cmd,
    run_adb_binary,
    get_adb_devices,
    start_adb_stream,
    detect_ios_devices,
    get_ios_basic_info,
)
from os_features import OSFeaturesHandler

APP_TITLE = "DROIDPULSE STUDIO"

THEMES = {
    "light": {
        "bg": "#F3F6FC",
        "card_bg": "#FFFFFF",
        "sidebar_bg": "#E6ECF5",
        "hover_nav": "#D5DFEC",  
        "active_nav": "#CBD5E1",
        "fg": "#1E293B",
        "muted": "#64748B",
        "accent": "#2563EB",
        "border": "#CBD5E1",
        "term_bg": "#10141D",
        "term_fg": "#A8FF60",
        "hero_border": "#059669",
        "hero_badge_fg": "#047857",
        "hero_ctx_fg": "#1D4ED8",
        "btn_sec_bg": "#E2E8F0",
        "btn_sec_hover": "#CBD5E1",
        "btn_sec_fg": "#0F172A",
        "btn_sec_border": "#94A3B8",
    },
    "dark": {
        "bg": "#1E1E1E",
        "card_bg": "#2A2A2D",
        "sidebar_bg": "#242426",
        "hover_nav": "#323236",
        "active_nav": "#3A3A3F",
        "fg": "#F1F5F9",
        "muted": "#94A3B8",
        "accent": "#60A5FA",
        "border": "#3F3F46",
        "term_bg": "#121214",
        "term_fg": "#4ADE80",
        "hero_border": "#10B981",
        "hero_badge_fg": "#34D399",
        "hero_ctx_fg": "#60A5FA",
        "btn_sec_bg": "#334155",
        "btn_sec_hover": "#475569",
        "btn_sec_fg": "#F1F5F9",
        "btn_sec_border": "#475569",
    },
}


class AreaSparkline(tk.Canvas):
    """Grafik telemetri real-time dengan skala sumbu Y, grid presisi, dan statistik Min/Max/Avg."""

    def __init__(self, parent, title="", subtitle="", line_color="#3B82F6", fill_color="#1D3557",
                 max_points=60, unit="%", height=500, **kwargs):
        super().__init__(parent, height=height, highlightthickness=1, highlightbackground="#3F3F46", **kwargs)
        self.title_text = title
        self.subtitle_text = subtitle
        self.line_color = line_color
        self.fill_color = fill_color
        self.unit = unit
        self.data = deque([0.0] * max_points, maxlen=max_points)
        self.bg_color = "#2A2A2D"
        self.grid_color = "#3F3F46"
        self.text_color = "#F1F5F9"
        self.muted_color = "#94A3B8"
        self.bind("<Configure>", lambda e: self.redraw())

    def apply_theme(self, theme_dict, custom_fill=None):
        self.bg_color = theme_dict["card_bg"]
        self.grid_color = theme_dict["border"]
        self.text_color = theme_dict["fg"]
        self.muted_color = theme_dict["muted"]
        if custom_fill:
            self.fill_color = custom_fill
        self.configure(bg=self.bg_color, highlightbackground=self.grid_color)
        self.redraw()

    def push_value(self, val):
        self.data.append(max(0.0, float(val)))
        self.redraw()

    def redraw(self):
        self.delete("all")
        w = max(self.winfo_width(), 320)
        h = max(self.winfo_height(), 500)

        pad_top, pad_bottom, pad_left, pad_right = 44, 28, 56, 18
        plot_w = max(10, w - pad_left - pad_right)
        plot_h = max(10, h - pad_top - pad_bottom)

        # Tentukan skala atas sumbu Y secara dinamis
        peak_data = max(self.data) if self.data else 0.0
        if self.unit == "%":
            max_val = 100.0
        else:
            # Pembulatan skala atas yang rapi untuk KB/s atau MB/s
            raw_top = max(peak_data * 1.15, 10.0)
            step = 10.0 if raw_top <= 100 else (50.0 if raw_top <= 500 else 250.0)
            max_val = ((int(raw_top) // int(step)) + 1) * step

        # Bingkai area plot
        self.create_rectangle(
            pad_left, pad_top, w - pad_right, h - pad_bottom,
            outline=self.grid_color, width=1
        )

        # Garis grid horizontal & label skala sumbu Y (0%, 25%, 50%, 75%, 100%)
        for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
            y = pad_top + plot_h * (1.0 - frac)
            val_tick = max_val * frac
            self.create_line(pad_left, y, w - pad_right, y, fill=self.grid_color, dash=(3, 3))
            if self.unit == "%":
                tick_lbl = f"{val_tick:.0f}%"
            elif val_tick >= 1024:
                tick_lbl = f"{val_tick / 1024.0:.1f}M"
            else:
                tick_lbl = f"{val_tick:.0f}K"
            self.create_text(
                pad_left - 8, y,
                text=tick_lbl,
                anchor="e",
                fill=self.muted_color,
                font=("DejaVu Sans", 8),
            )

        # Garis grid vertikal (interval 10 detik)
        n = len(self.data)
        step_x = plot_w / max(1, n - 1)
        for idx in range(0, n, 10):
            x = pad_left + idx * step_x
            self.create_line(x, pad_top, x, h - pad_bottom, fill=self.grid_color, dash=(2, 4))
            sec_ago = (n - 1) - idx
            time_lbl = "Sekarang" if sec_ago == 0 else f"-{sec_ago}d"
            self.create_text(
                x, h - pad_bottom + 12,
                text=time_lbl,
                anchor="center",
                fill=self.muted_color,
                font=("DejaVu Sans", 9),
            )

        # Header judul, nilai saat ini, dan statistik Min / Avg / Max
        curr_val = self.data[-1]
        min_val = min(self.data)
        avg_val = sum(self.data) / max(1, len(self.data))

        header_left = f"{self.title_text}: {curr_val:.1f} {self.unit}"
        if self.subtitle_text:
            header_left += f"  •  {self.subtitle_text}"
        self.create_text(
            pad_left, 20,
            text=header_left,
            anchor="w",
            fill=self.text_color,
            font=("DejaVu Sans", 10, "bold"),
        )

        stats_right = f"Min: {min_val:.1f}  |  Avg: {avg_val:.1f}  |  Max: {peak_data:.1f} {self.unit}"
        self.create_text(
            w - pad_right, 20,
            text=stats_right,
            anchor="e",
            fill=self.muted_color,
            font=("DejaVu Sans", 8),
        )

        # Hitung koordinat titik grafik presisi (tanpa distort spline)
        pts = []
        for idx, val in enumerate(self.data):
            x = pad_left + idx * step_x
            ratio = min(1.0, max(0.0, val / max_val))
            y = pad_top + plot_h * (1.0 - ratio)
            pts.extend([x, y])

        if len(pts) >= 4:
            poly_pts = [pad_left, h - pad_bottom] + pts + [w - pad_right, h - pad_bottom]
            self.create_polygon(*poly_pts, fill=self.fill_color, outline="")
            self.create_line(*pts, fill=self.line_color, width=2.2, smooth=False)

            # Titik indikator aktif di ujung kanan grafik
            last_x, last_y = pts[-2], pts[-1]
            self.create_oval(
                last_x - 4, last_y - 4, last_x + 4, last_y + 4,
                fill=self.line_color, outline=self.text_color, width=1.5
            )
            
class ScrollableFrame(ttk.Frame):
    def __init__(self, container, bg_color="#1E1E1E", *args, **kwargs):
        super().__init__(container, *args, **kwargs)
        self.canvas = tk.Canvas(self, borderwidth=0, highlightthickness=0, bg=bg_color)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.scrollable_inner = ttk.Frame(self.canvas, padding=10)

        self.canvas_window = self.canvas.create_window((0, 0), window=self.scrollable_inner, anchor="nw")

        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.scrollable_inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        
        self._bind_mouse()
        self.bind("<Enter>", self._bind_mouse)
        self.bind("<Leave>", self._unbind_mouse)

    def _on_canvas_configure(self, event):
        self.refresh_scroll_region(width=event.width, height=event.height)

    def _on_inner_configure(self, _event=None):
        self.refresh_scroll_region()

    def refresh_scroll_region(self, width=None, height=None):
        self.update_idletasks()
        cw = width if width is not None else max(self.canvas.winfo_width(), 300)
        ch = height if height is not None else max(self.canvas.winfo_height(), 200)
        req_h = self.scrollable_inner.winfo_reqheight()
        target_h = max(ch, req_h + 24)
        self.canvas.itemconfig(self.canvas_window, width=cw, height=target_h)
        self.canvas.configure(scrollregion=(0, 0, cw, target_h))

    def _bind_mouse(self, _event=None):
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Button-4>", self._on_mousewheel_linux)
        self.canvas.bind_all("<Button-5>", self._on_mousewheel_linux)

    def _unbind_mouse(self, event=None):
        if event is not None and event.widget is not self:
            return
        self.canvas.unbind_all("<MouseWheel>")
        self.canvas.unbind_all("<Button-4>")
        self.canvas.unbind_all("<Button-5>")

    def _is_pointer_inside(self):
        """Pastikan kursor memang berada di dalam area ScrollableFrame ini."""
        try:
            px, py = self.winfo_pointerxy()
            widget_under = self.winfo_containing(px, py)
            curr = widget_under
            while curr is not None:
                if curr is self:
                    return True
                curr = getattr(curr, "master", None)
        except Exception:
            pass
        return False

    def _is_over_scrollable_child(self, widget):
        """Abaikan scroll halaman hanya jika kursor di atas Treeview atau Text yang meluap."""
        curr = widget
        while curr is not None:
            if isinstance(curr, ttk.Treeview):
                return True
            if isinstance(curr, tk.Text):
                first, last = curr.yview()
                if first > 0.0 or last < 1.0:
                    return True
            curr = getattr(curr, "master", None)
        return False

    def _on_mousewheel(self, event):
        if not self._is_pointer_inside() or self._is_over_scrollable_child(event.widget):
            return
        try:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except Exception:
            pass

    def _on_mousewheel_linux(self, event):
        if not self._is_pointer_inside() or self._is_over_scrollable_child(event.widget):
            return
        try:
            direction = -1 if event.num == 4 else 1
            self.canvas.yview_scroll(direction, "units")
        except Exception:
            pass
            
            
class RemoteControlApp:
    def __init__(self, root):
        self.root = root
        self.current_fg_pkg = ""
        self.root.bind_class("Treeview", "<Button-4>", lambda e: e.widget.yview_scroll(-1, "units"))
        self.root.bind_class("Treeview", "<Button-5>", lambda e: e.widget.yview_scroll(1, "units"))
        self.root.title(APP_TITLE)
        self.root.minsize(920, 600)

        try:
            self.root.attributes("-zoomed", True)  # Untuk Linux (X11/Wayland)
        except Exception:
            try:
                self.root.state("zoomed")  # Cadangan untuk Windows
            except Exception:
                w = self.root.winfo_screenwidth()
                h = self.root.winfo_screenheight()
                self.root.geometry(f"{w}x{h}+0+0")
                
        self.current_theme = "dark"
        self.root.after(50, self._maximize_window)
        self.style = ttk.Style(self.root)
        try:
            self.style.theme_use("clam")
        except Exception:
            pass

        self.os_handler = OSFeaturesHandler(self.run_adb)
        self.device = tk.StringVar()
        self.status = tk.StringVar(value="Petunjuk: Sambungkan HP via USB, aktifkan USB Debugging, lalu klik 'Refresh Perangkat'.")
        self.minutes = tk.StringVar(value="30")
        self.timer_running = False
        self.timer_start = None
        self.timer_job = None
        self.is_fetching_proc = False
        # Di dalam __init__ RemoteControlApp, tambahkan:
        self.is_polling = False
        self.static_specs_loaded_for = None
        self.prev_cpu_total = 0
        self.prev_cpu_idle = 0
        self.prev_proc_ticks = {}
        self.prev_gpu_flips = None
        self.prev_gpu_time = time.monotonic()
        self.prev_charge_uah = None
        self.prev_charge_time = time.monotonic()
        self.last_est_ma = None
        
        # Network Counters
        self.prev_rx_bytes = None
        self.prev_tx_bytes = None
        self.total_session_bytes = 0
        self.prev_net_time = time.monotonic()
        
        # Tambahkan di dalam RemoteControlApp.__init__:
        self.drag_selecting = False
        self.drag_anchor_item = None
        self.include_hidden_files_var = tk.BooleanVar(value=True)

        self.qc_serial_no = tk.StringVar(value="Belum dipindai (klik 'Cek Kelayakan HP Baru')")
        self.qc_build_info = tk.StringVar(value="-")
        self.qc_bootloader_state = tk.StringVar(value="-")
        self.qc_root_status = tk.StringVar(value="-")
        self.qc_battery_full_cap = tk.StringVar(value="-")
        self.qc_cameras_info = tk.StringVar(value="-")
        self.qc_sensors_info = tk.StringVar(value="-")
        self.qc_biometric_sim_info = tk.StringVar(value="-")
        self.qc_summary_verdict = tk.StringVar(value="Belum dicek")
        
        self.latest_metrics = {
            "cpu_pct": 0.0,
            "mem_pct": 0.0,
            "swap_pct": 0.0,
            "drv_pct": 0.0,
            "bat_pct": 0.0,
            "bat_temp": 0.0,
            "soc_temp": 0.0,
            "bat_status": "-",
            "ma_val": None,
            "power_saver": False,
            "brightness": 0,
            "screen_timeout_ms": 60000,
            "uptime_sec": 0,
            "brand_model": "",
            "signal_dbm": None,
            "ios_devices": [],
        }
        
        self.latest_metrics.update({
            "brand_raw": "",
            "screen_timeout_ms": 60000,
            "uptime_sec": 0,
            "ios_devices": [],
        })

        # Filter Search Vars
        self.app_search_var = tk.StringVar()
        self.proc_search_var = tk.StringVar()
        self.all_apps_cache = []
        self.last_raw_processes = []

        # Stream & Capture States
        self.logcat_proc = None
        self.logcat_running = False
        self.touch_proc = None
        self.touch_running = False
        self.recording_proc = None
        self.is_recording = False
        self.remote_record_path = "/sdcard/remote_capture_tmp.mp4"

        # Thermal Guard
        self.overheat_alert_enabled = tk.BooleanVar(value=True)
        self.last_overheat_warn = 0.0

        # Variabel Spesifikasi & Telemetri Lengkap
        self.net_conn_type = tk.StringVar(value="Memeriksa...")
        self.net_operator_ssid = tk.StringVar(value="-")
        self.net_signal = tk.StringVar(value="-")
        self.net_gen = tk.StringVar(value="-")
        self.net_local_ip = tk.StringVar(value="-")
        self.net_dns = tk.StringVar(value="-")
        self.net_ping_result = tk.StringVar(value="Klik 'Tes Ping Internet' untuk mengecek kecepatan respon")
        self.net_speed_dl = tk.StringVar(value="0 KB/s")
        self.net_speed_ul = tk.StringVar(value="0 KB/s")
        self.net_total_quota = tk.StringVar(value="0 MB")

        self.dashboard_connection = tk.StringVar(value="Memeriksa koneksi perangkat...")
        self.dashboard_model = tk.StringVar(value="-")
        self.dashboard_chipset = tk.StringVar(value="-")
        self.dashboard_abi = tk.StringVar(value="-")
        self.dashboard_cores = tk.StringVar(value="-")
        self.dashboard_cpu_freq = tk.StringVar(value="-")
        self.dashboard_android = tk.StringVar(value="-")
        self.dashboard_sec_patch = tk.StringVar(value="-")
        self.dashboard_kernel = tk.StringVar(value="-")
        self.dashboard_uptime = tk.StringVar(value="-")

        self.dashboard_ram = tk.StringVar(value="-")
        self.dashboard_ram_free = tk.StringVar(value="-")
        self.dashboard_ram_cached = tk.StringVar(value="-")
        self.dashboard_swap = tk.StringVar(value="-")

        self.dashboard_gpu = tk.StringVar(value="-")
        self.dashboard_gpu_freq = tk.StringVar(value="-")
        self.dashboard_resolution = tk.StringVar(value="-")
        self.dashboard_density = tk.StringVar(value="-")
        self.dashboard_refresh_rate = tk.StringVar(value="-")

        self.dashboard_storage = tk.StringVar(value="-")
        self.dashboard_storage_fs = tk.StringVar(value="-")

        self.dashboard_battery_level = tk.StringVar(value="-")
        self.dashboard_battery_cap = tk.StringVar(value="-")
        self.dashboard_battery_temp = tk.StringVar(value="-")
        self.dashboard_battery_health = tk.StringVar(value="-")
        self.dashboard_battery_status = tk.StringVar(value="-")
        self.dashboard_battery_volt = tk.StringVar(value="-")
        self.dashboard_battery_curr = tk.StringVar(value="-")
        self.dashboard_soc_temp = tk.StringVar(value="-")
        self.dashboard_power_saver = tk.StringVar(value="Nonaktif")

        self.live_screen_state = tk.StringVar(value="-")
        self.live_orientation = tk.StringVar(value="-")
        self.live_foreground_app = tk.StringVar(value="-")
        self.live_touch_event = tk.StringVar(value="Klik 'Mulai Tangkap' untuk melihat koordinat sentuhan jari di layar HP.")
        self.remote_text_input = tk.StringVar()
        self.clipboard_preview = tk.StringVar(value="(Belum ada teks clipboard ditarik dari HP)")
        self.current_android_path = tk.StringVar(value="/sdcard")
        
        self.diagnosis_executed = False
        self.active_prescriptions = []

        self.doc_health_score = tk.StringVar(value="Belum Didiagnosa")
        self.doc_verdict_title = tk.StringVar(value="Siap Melakukan Diagnosa Perangkat")
        self.doc_verdict_desc = tk.StringVar(
            value="Tekan tombol '🩺 Mulai Diagnosa HP Sekarang' terlebih dahulu untuk memeriksa kondisi perangkat yang terhubung, cache & file tersembunyi, serta indikator keamanan."
        )
        self.doc_primary_btn_text = tk.StringVar(value="🩺 Mulai Diagnosa HP Sekarang")
        self.doc_device_context = tk.StringVar(value="Target Perangkat: Menunggu pemilihan perangkat...")

        self.nav_buttons = {}

        self._build_ui()
        self.apply_theme("dark")
        self.refresh_devices()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.refresh_telemetry_loop()
        
    def _maximize_window(self):
        """Memaksa jendela langsung maximize di Linux maupun Windows."""
        self.root.update_idletasks()
        try:
            self.root.attributes("-zoomed", True)  # Linux (X11 / Wayland)
        except Exception:
            try:
                self.root.state("zoomed")  # Windows
            except Exception:
                w = self.root.winfo_screenwidth()
                h = self.root.winfo_screenheight()
                self.root.geometry(f"{w}x{h}+0+0")

    def run_adb(self, device_id, *, args, timeout=15):
        return run_adb_cmd(device_id, args=args, timeout=timeout)

    def run_adb_local(self, args, timeout=15):
        device_id = self.device.get().strip()
        return run_adb_cmd(device_id, args=args, timeout=timeout)

    def show_error(self, title, error):
        self.status.set(f"⚠️ Kendala: {error}")
        messagebox.showerror(
            title,
            f"Detail Kendala:\n{error}\n\nTips Pemula: Pastikan kabel USB tersambung baik dan izin 'USB Debugging' di HP sudah disetujui.",
            parent=self.root,
        )

    def toggle_theme(self):
        new_mode = "light" if self.current_theme == "dark" else "dark"
        self.apply_theme(new_mode)

    def apply_theme(self, mode):
        self.current_theme = mode
        t = THEMES[mode]
        self.root.configure(bg=t["bg"])

        # 1. Konfigurasi Dasar Frame, Label & Checkbutton
        self.style.configure("TFrame", background=t["bg"])
        self.style.configure("Sidebar.TFrame", background=t["sidebar_bg"])
        self.style.configure("TLabelframe", background=t["card_bg"], foreground=t["fg"])
        self.style.configure("TLabelframe.Label", background=t["card_bg"], foreground=t["fg"], font=("DejaVu Sans", 11, "bold"))
        self.style.configure("TLabel", background=t["bg"], foreground=t["fg"], font=("DejaVu Sans", 11))
        self.style.configure("Card.TLabel", background=t["card_bg"], foreground=t["fg"], font=("DejaVu Sans", 10))
        self.style.configure("TCheckbutton", background=t["card_bg"], foreground=t["fg"], font=("DejaVu Sans", 11))
        self.style.configure(
            "Horizontal.TProgressbar",
            troughcolor=t["sidebar_bg"],
            background=t["accent"],
            bordercolor=t["border"],
            lightcolor=t["accent"],
            darkcolor=t["accent"],
        )

        # 2. Styling Semua Button (Besar, Tegas & Modern)
        btn_bg = "#334155" if mode == "dark" else "#E2E8F0"
        btn_hover = "#475569" if mode == "dark" else "#CBD5E1"
        btn_border = "#475569" if mode == "dark" else "#94A3B8"
        accent_hover = "#3B82F6" if mode == "dark" else "#1D4ED8"

        # Default untuk seluruh ttk.Button di semua halaman
        self.style.configure(
            "TButton",
            background=btn_bg,
            foreground=t["fg"],
            bordercolor=btn_border,
            lightcolor=btn_bg,
            darkcolor=btn_bg,
            borderwidth=1,
            relief="flat",
            padding=(16, 10),
            font=("DejaVu Sans", 10, "bold"),
        )
        self.style.map(
            "TButton",
            background=[("active", btn_hover), ("pressed", t["accent"])],
            foreground=[("pressed", "#FFFFFF")],
            bordercolor=[("active", t["accent"])],
        )

        btn_styles = [
            ("Action.TButton", btn_bg, t["btn_sec_fg"], btn_hover, (10, 7), 9, btn_border),
            ("Primary.TButton", "#2563EB", "#FFFFFF", "#1D4ED8", (10, 7), 9, "#1D4ED8"),
            ("Accent.TButton", t["accent"], "#FFFFFF", "#1E40AF" if mode == "light" else "#3B82F6", (10, 7), 9, t["accent"]),
            ("Success.TButton", "#15803D" if mode == "light" else "#16A34A", "#FFFFFF", "#166534", (10, 7), 9, "#15803D"),
            ("Danger.TButton", "#B91C1C" if mode == "light" else "#DC2626", "#FFFFFF", "#991B1B", (10, 7), 9, "#B91C1C"),
            ("DoctorHero.TButton", "#047857" if mode == "light" else "#059669", "#FFFFFF", "#065F46", (16, 11), 10, "#047857"),
        ]
        for s_name, bg_c, fg_c, act_c, pad_xy, f_size, b_col in btn_styles:
            self.style.configure(
                s_name,
                background=bg_c,
                foreground=fg_c,
                bordercolor=b_col,
                lightcolor=bg_c,
                darkcolor=bg_c,
                borderwidth=1,
                padding=pad_xy,
                font=("DejaVu Sans", f_size, "bold"),
            )
            self.style.map(s_name, background=[("active", act_c)], foreground=[("active", "#FFFFFF")])
            
            

        # 3. Kotak Input (Entry) & Dropdown (Combobox)
        self.style.configure(
            "TEntry",
            fieldbackground=t["card_bg"],
            foreground=t["fg"],
            insertcolor=t["fg"],
            borderwidth=1,
            padding=6,
            font=("DejaVu Sans", 11),
        )
        self.style.configure(
            "TCombobox",
            fieldbackground=t["card_bg"],
            background=btn_bg,
            foreground=t["fg"],
            arrowcolor=t["fg"],
            borderwidth=1,
            padding=6,
            font=("DejaVu Sans", 10),
        )
        self.style.map(
            "TCombobox",
            fieldbackground=[("readonly", t["card_bg"]), ("disabled", t["sidebar_bg"])],
            foreground=[("readonly", t["fg"]), ("disabled", t["muted"])],
            selectbackground=[("readonly", t["card_bg"])],
            selectforeground=[("readonly", t["fg"])],
        )
        
        self.root.option_add("*TCombobox*Listbox.background", t["card_bg"])
        self.root.option_add("*TCombobox*Listbox.foreground", t["fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", t["accent"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")

        # 4. Tabel (Treeview)
        self.style.configure(
            "Treeview",
            background=t["card_bg"],
            foreground=t["fg"],
            fieldbackground=t["card_bg"],
            borderwidth=0,
            rowheight=34,
            font=("DejaVu Sans", 9),
        )
        self.style.map(
            "Treeview",
            background=[("selected", t["accent"])],
            foreground=[("selected", "#0F172A" if mode == "dark" else "#FFFFFF")],
        )
        self.style.configure(
            "Treeview.Heading",
            background=t["sidebar_bg"],
            foreground=t["fg"],
            borderwidth=0,
            padding=(8, 8),
            font=("DejaVu Sans", 9, "bold"),
        )

        # 5. Update Sidebar, KPI Cards, Grafik & Terminal
        if hasattr(self, "sidebar_frame"):
            self.sidebar_frame.configure(bg=t["sidebar_bg"])

        if hasattr(self, "kpi_widgets"):
            for card, title_lbl, val_lbl in self.kpi_widgets:
                card.configure(bg=t["card_bg"])
                title_lbl.configure(bg=t["card_bg"])
                val_lbl.configure(bg=t["card_bg"], fg=t["fg"])

        for sf in self.pages.values():
            if hasattr(sf, "canvas"):
                sf.canvas.configure(bg=t["bg"])

        if hasattr(self, "btn_theme"):
            self.btn_theme.configure(text="☀️ Mode Terang" if mode == "dark" else "🌙 Mode Gelap")

        fill_map = {
            "cpu": "#1D3557" if mode == "dark" else "#DBEAFE",
            "mem": "#4A1D42" if mode == "dark" else "#F3E8FF",
            "gpu": "#4A1E24" if mode == "dark" else "#FEE2E2",
            "drive": "#4A3219" if mode == "dark" else "#FFEDD5",
            "net": "#193E46" if mode == "dark" else "#CFFAFE",
            "bat": "#1B4332" if mode == "dark" else "#DCFCE7",
        }

        for key, attr_name in [
            ("cpu", "cpu_sparkline"),
            ("mem", "mem_sparkline"),
            ("gpu", "gpu_sparkline"),
            ("drive", "drive_sparkline"),
            ("net", "net_dl_sparkline"),
            ("bat", "bat_sparkline"),
        ]:
            if hasattr(self, attr_name):
                getattr(self, attr_name).apply_theme(t, custom_fill=fill_map.get(key))

        if hasattr(self, "net_ul_sparkline"):
            self.net_ul_sparkline.apply_theme(t, custom_fill=fill_map.get("net"))

        if hasattr(self, "logcat_text"):
            self.logcat_text.configure(bg=t["term_bg"], fg=t["term_fg"], insertbackground=t["term_fg"])
        for box_name in ("macro_output_box", "raw_mem_box"):
            if hasattr(self, box_name):
                getattr(self, box_name).configure(bg=t["card_bg"], fg=t["fg"], insertbackground=t["fg"])
        
        # Perbarui kartu Hero Dokter HP saat berpindah tema
        if hasattr(self, "doc_hero_card"):
            self.doc_hero_card.configure(bg=t["card_bg"], highlightbackground=t["hero_border"])
            self.doc_badge_lbl.configure(fg=t["hero_badge_fg"])
            self.doc_score_lbl.configure(fg=t["hero_badge_fg"])
            self.doc_ctx_lbl.configure(fg=t["hero_ctx_fg"])
            self.doc_title_lbl.configure(fg=t["fg"])
            self.doc_desc_lbl.configure(fg=t["muted"])
            if hasattr(self, "doc_percent_lbl"):
                self.doc_percent_lbl.configure(fg=t["accent"])
            for w in getattr(self, "doc_hero_labels", []):
                if w.winfo_exists():
                    w.configure(bg=t["card_bg"])

        # Perbarui kotak laporan teks & seluruh kartu hasil diagnosa yang sudah dirender
        if hasattr(self, "sec_report_box"):
            self.sec_report_box.configure(bg=t["card_bg"], fg=t["fg"], insertbackground=t["fg"])

        if hasattr(self, "_restyle_doctor_cards"):
            self._restyle_doctor_cards()
        
        self._highlight_active_nav()

    def _on_nav_hover(self, btn, key, entering):
        t = THEMES[self.current_theme]
        if getattr(self, "active_page", "") == key:
            btn.configure(bg=t["active_nav"], activebackground=t["active_nav"])
            return
        hover_col = t["hover_nav"] if entering else t["sidebar_bg"]
        btn.configure(bg=hover_col, activebackground=hover_col, activeforeground=t["fg"])

    def _highlight_active_nav(self):
        t = THEMES[self.current_theme]
        active = getattr(self, "active_page", "Doctor HP")
        for key, btn in self.nav_buttons.items():
            if key == active:
                btn.configure(
                    bg=t["active_nav"],
                    fg=t["accent"],
                    activebackground=t["active_nav"],
                    activeforeground=t["accent"],
                )
            else:
                btn.configure(
                    bg=t["sidebar_bg"],
                    fg=t["fg"],
                    activebackground=t["hover_nav"],
                    activeforeground=t["fg"],
                )

    def extract_app_name(self, raw_app_str):
        """Menerjemahkan nama package menjadi nama aplikasi yang mudah dikenali."""
        if not raw_app_str or raw_app_str == "Beranda / Home":
            return "🏠 Sedang di Beranda (Home)"

        pkg_only = raw_app_str.split("/")[0].lower()
        known_apps = {
            "com.whatsapp": "💬 WhatsApp",
            "whatsapp": "💬 WhatsApp",
            "com.instagram.android": "📸 Instagram",
            "instagram": "📸 Instagram",
            "com.shopee.id": "🛍️ Shopee",
            "shopee": "🛍️ Shopee",
            "com.google.android.youtube": "▶️ YouTube",
            "youtube": "▶️ YouTube",
            "com.mobile.legends": "⚔️ Mobile Legends",
            "com.spotify.music": "🎵 Spotify",
            "com.android.vending": "🛒 Play Store",
            "com.google.android.apps.maps": "🗺️ Google Maps",
            "com.android.chrome": "🌐 Chrome",
            "com.miui.home": "🏠 Beranda Xiaomi",
            "com.sec.android.app.launcher": "🏠 Beranda Samsung",
        }

        if pkg_only in known_apps:
            return known_apps[pkg_only]
        for key, label in known_apps.items():
            if key in pkg_only:
                return label

        parts = pkg_only.split(".")
        return f"📱 {parts[-1].capitalize()}" if len(parts) >= 2 else f"📱 {pkg_only.capitalize()}"

    def switch_page(self, page_name):
        self.active_page = page_name
        for name, frame in self.pages.items():
            if name == page_name:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        self._highlight_active_nav()

        if page_name == "Manajemen Memori" and not self.mem_tree.get_children():
            self.load_memory_packages_list()
        elif page_name == "Aplikasi & Paket" and not self.app_tree.get_children():
            self.load_packages()
        elif page_name == "PM RT (Proses & CPU)":
            self.load_processes()
        elif page_name == "Storage & File HP" and not self.fm_tree.get_children():
            self.load_android_files()

    def _build_ui(self):
        top_bar = ttk.Frame(self.root, padding=10)
        top_bar.pack(fill="x", side="top")

        ttk.Label(top_bar, text="DroidPulse Studio", font=("DejaVu Sans", 18, "bold")).pack(side="left")

        dev_frame = ttk.Frame(top_bar)
        dev_frame.pack(side="right")
        self.btn_theme = ttk.Button(dev_frame, text="☀️ Mode Terang", command=self.toggle_theme)
        self.btn_theme.pack(side="left", padx=(0, 10))
        ttk.Label(dev_frame, text="Perangkat HP:").pack(side="left", padx=4)
        self.device_combo = ttk.Combobox(dev_frame, textvariable=self.device, state="readonly", width=17)
        self.device_combo.pack(side="left", padx=4)
        ttk.Button(dev_frame, text="🔄 Refresh Perangkat", command=self.refresh_devices).pack(side="left", padx=4)

        status_bar = ttk.Frame(self.root, padding=6)
        status_bar.pack(fill="x", side="bottom")
        ttk.Label(status_bar, textvariable=self.status, font=("DejaVu Sans", 10, "italic")).pack(side="left")

        main_container = ttk.Frame(self.root)
        main_container.pack(fill="both", expand=True, padx=8, pady=8)

        # Sidebar Bersih Tanpa Grafik Mini (Grafik muncul saat fitur diklik)
        sidebar = tk.Frame(main_container, bg=THEMES[self.current_theme]["sidebar_bg"])
        sidebar.pack(side="left", fill="y", padx=(0, 8))
        self.sidebar_frame = sidebar

        ttk.Label(sidebar, text="MENU RESOURCE & KONTROL", font=("DejaVu Sans", 12, "bold"), style="Side.TLabel").pack(anchor="w", padx=12, pady=(10, 6))

        menu_items = [
            ("🩺 Dokter HP & Solusi 1-Klik", "Dokter HP"),
            ("🧠 Processor & Spesifikasi", "Dashboard"),
            ("📦 Apps & Kontrol", "Aplikasi & Paket"),
            ("⚡ Processes (PM RT)", "PM RT (Proses & CPU)"),
            ("💾 Memory (RAM & Swap)", "Manajemen Memori"),
            ("🎮 GPU & Layar", "GPU & Grafik"),
            ("💿 Storage & File HP", "Storage & File HP"),
            ("📶 Internet & Jaringan", "Monitor Jaringan"),
            ("🔋 Battery & Daya HP", "Battery & Daya"),
            ("🔗 Interaksi 2 Arah & Media", "Interaksi 2 Arah"),
            ("📜 Logcat & Shell Skrip", "Logcat & Shell"),
        ]

        for label, key in menu_items:
            btn = tk.Button(
                sidebar,
                text=f"  {label}",
                anchor="w",
                padx=12,
                pady=10,
                bd=0,
                relief="flat",
                highlightthickness=0,
                font=("DejaVu Sans", 11, "bold"),
                cursor="hand2",
                command=lambda k=key: self.switch_page(k),
            )
            btn.pack(fill="x", padx=8, pady=2)
            btn.bind("<Enter>", lambda e, b=btn, k=key: self._on_nav_hover(b, k, True))
            btn.bind("<Leave>", lambda e, b=btn, k=key: self._on_nav_hover(b, k, False))
            self.nav_buttons[key] = btn
            
        content_area = ttk.Frame(main_container)
        content_area.pack(side="right", fill="both", expand=True)

        self.pages = {}
        page_builders = [
            ("Dokter HP", self._build_doctor_page),
            ("Dashboard", self._build_processor_page),
            ("Manajemen Memori", self._build_memory_page),
            ("GPU & Grafik", self._build_gpu_page),
            ("Storage & File HP", self._build_storage_page),
            ("Monitor Jaringan", self._build_network_page),
            ("Battery & Daya", self._build_battery_page),
            ("Aplikasi & Paket", self._build_apps_page),
            ("PM RT (Proses & CPU)", self._build_process_page),
            ("Interaksi 2 Arah", self._build_interact_page),
            ("Logcat & Shell", self._build_logcat_shell_page),
        ]

        scrollable_pages = {
            "Dokter HP",
            "Dashboard",
            "GPU & Grafik",
            "Monitor Jaringan",
            "Battery & Daya",
            "Interaksi 2 Arah",
            "Logcat & Shell",
        }

        for name, builder in page_builders:
            if name in scrollable_pages:
                sf = ScrollableFrame(content_area, bg_color=THEMES[self.current_theme]["bg"])
                self.pages[name] = sf
                builder(sf.scrollable_inner)
            else:
                page_frame = ttk.Frame(content_area, padding=10)
                self.pages[name] = page_frame
                builder(page_frame)

        self.active_page = "Dokter HP"
        self.switch_page("Dokter HP")
        
    def _add_info_box(self, parent, title, desc):
        box = ttk.LabelFrame(parent, text=f"💡 Petunjuk: {title}", padding=10)
        box.pack(fill="x", pady=(0, 12))
        lbl = ttk.Label(box, text=desc, font=("DejaVu Sans", 10), style="Card.TLabel", justify="left")
        lbl.pack(anchor="w", fill="x")
        box.bind("<Configure>", lambda e, l=lbl: l.configure(wraplength=max(320, e.width - 28)))

    def _add_properties_card(self, parent, title, rows):
        card = ttk.LabelFrame(parent, text=title, padding=10)
        card.pack(fill="x", pady=12)
        card.columnconfigure(1, weight=1)
        for idx, (lbl, var) in enumerate(rows):
            ttk.Label(
                card, text=lbl, font=("DejaVu Sans", 10, "bold"), style="Card.TLabel"
            ).grid(row=idx, column=0, sticky="w", pady=3, padx=(0, 16))
            ttk.Label(
                card, textvariable=var, font=("DejaVu Sans", 10), style="Card.TLabel"
            ).grid(row=idx, column=1, sticky="ew", pady=3)
                
    def _add_kpi_cards(self, parent):
        self.kpi_widgets = []
        strip = ttk.Frame(parent)
        strip.pack(fill="x", pady=(0, 14))
        cards_info = [
            ("🧠 BEBAN CPU", self.dashboard_cpu_freq, "#3B82F6"),
            ("💾 MEMORI RAM", self.dashboard_ram, "#C084FC"),
            ("🔋 BATERAI", self.dashboard_battery_level, "#4ADE80"),
            ("🌡️ SUHU BATERAI", self.dashboard_battery_temp, "#FB923C"),
        ]
        for idx, (title, var, accent_col) in enumerate(cards_info):
            card = tk.Frame(
                strip,
                bg=THEMES[self.current_theme]["card_bg"],
                highlightbackground=accent_col,
                highlightthickness=1,
                padx=16,
                pady=12,
            )
            card.pack(side="left", fill="x", expand=True, padx=(0 if idx == 0 else 12, 0))
            title_lbl = tk.Label(
                card, text=title, font=("DejaVu Sans", 10, "bold"),
                bg=THEMES[self.current_theme]["card_bg"], fg=accent_col
            )
            title_lbl.pack(anchor="w")
            val_lbl = tk.Label(
                card, textvariable=var, font=("DejaVu Sans", 13, "bold"),
                bg=THEMES[self.current_theme]["card_bg"], fg=THEMES[self.current_theme]["fg"]
            )
            val_lbl.pack(anchor="w", pady=(5, 0))
            self.kpi_widgets.append((card, title_lbl, val_lbl))
            
    def _fit_tree_to_width(self, tree, weights=None, min_w=48):
        """Membagi lebar seluruh kolom agar mengisi penuh lebar tabel & tetap adjustable."""
        tree.update_idletasks()
        avail_w = tree.winfo_width()
        if avail_w <= 100:
            avail_w = max(850, self.root.winfo_width() - 260)

        cols = tree["columns"]
        if not cols:
            return

        if weights and len(weights) == len(cols):
            total_weight = sum(weights)
            for col, w_ratio in zip(cols, weights):
                col_w = max(min_w, int((w_ratio / total_weight) * (avail_w - 18)))
                tree.column(col, width=col_w, minwidth=min_w, stretch=True)
        else:
            font = tkfont.Font(family="DejaVu Sans", size=9)
            header_font = tkfont.Font(family="DejaVu Sans", size=9, weight="bold")
            items = tree.get_children()[:30]
            raw_widths = []
            for col in cols:
                best = header_font.measure(str(tree.heading(col, "text"))) + 20
                for item in items:
                    w = font.measure(str(tree.set(item, col))) + 20
                    if w > best:
                        best = w
                raw_widths.append(max(min_w, best))

            total_raw = sum(raw_widths)
            scale = (avail_w - 18) / max(1, total_raw)
            for col, rw in zip(cols, raw_widths):
                tree.column(col, width=max(min_w, int(rw * scale)), minwidth=min_w, stretch=True)
                
    # =========================================================================
    # HALAMAN 1: PROCESSOR & SPESIFIKASI LENGKAP
    # =========================================================================
    def _build_processor_page(self, parent):
        self._add_info_box(
            parent,
            "Processor & Spesifikasi Lengkap Perangkat",
            "Menampilkan grafik beban kerja prosesor (CPU) secara real-time beserta seluruh identitas hardware dan sistem operasi HP yang sudah diterjemahkan ke bahasa yang mudah dipahami."
        )
        self._add_kpi_cards(parent)
        self.cpu_sparkline = AreaSparkline(
            parent, title="Processor Usage", subtitle="",
            line_color="#3B82F6", fill_color="#1D3557", unit="%", height=700    
        )
        self.cpu_sparkline.pack(fill="x", pady=(0, 8))
        
        ttk.Button(
            parent,
            text="🔍 Cek Kelayakan HP Baru (QC)",
            style="Primary.TButton",
            command=self.scan_new_phone_qc_button,
        ).pack(fill="x", pady=(4, 0))

        self._add_properties_card(parent, "🆕 Pengecekan HP Baru (QC & Integritas)", [
            ("Ringkasan QC:", self.qc_summary_verdict),
            ("Nomor Seri (Serial):", self.qc_serial_no),
            ("Build & Tanggal:", self.qc_build_info),
            ("Bootloader / Verified Boot:", self.qc_bootloader_state),
            ("Status Root (`su`):", self.qc_root_status),
            ("Kapasitas Baterai Penuh:", self.qc_battery_full_cap),
            ("Kamera:", self.qc_cameras_info),
            ("Sensor:", self.qc_sensors_info),
            ("SIM & Biometrik:", self.qc_biometric_sim_info),
        ])

        self._add_properties_card(parent, "⚙️ Spesifikasi Lengkap Prosesor & Sistem Operasi", [
            ("Status Koneksi USB:", self.dashboard_connection),
            ("Merek & Model HP:", self.dashboard_model),
            ("Chipset / SoC:", self.dashboard_chipset),
            ("Arsitektur CPU:", self.dashboard_abi),
            ("Jumlah Core & Kecepatan:", self.dashboard_cores),
            ("Frekuensi CPU Saat Ini:", self.dashboard_cpu_freq),
            ("Suhu Prosesor (SoC):", self.dashboard_soc_temp),
            ("Versi Android & API:", self.dashboard_android),
            ("Security Patch Android:", self.dashboard_sec_patch),
            ("Versi Kernel Linux:", self.dashboard_kernel),
            ("Waktu Nyala (Uptime):", self.dashboard_uptime),
            ("Aplikasi Aktif di Layar:", self.live_foreground_app),
        ])
    
    # =========================================================================
    # HALAMAN 2: DOCTOR HP
    # =========================================================================
    
    def _build_doctor_page(self, parent):
        t = THEMES[self.current_theme]
        self._add_info_box(
            parent,
            "Dokter HP (Diagnosa Real-Time, Cache & File Tersembunyi, serta Keamanan)",
            "Tekan tombol '🩺 Mulai Diagnosa HP Sekarang' untuk membaca kondisi perangkat secara langsung. Seluruh hasil pengecekan ditampilkan apa adanya, dengan poin yang memerlukan langkah lanjutan ditempatkan di bagian paling atas."
        )

        hero = tk.Frame(
            parent,
            bg=t["card_bg"],
            highlightbackground=t["hero_border"],
            highlightthickness=2,
            padx=16,
            pady=14,
        )
        hero.pack(fill="x", pady=(0, 12))
        self.doc_hero_card = hero
        self.doc_hero_labels = []

        top_row = tk.Frame(hero, bg=t["card_bg"])
        top_row.pack(fill="x")
        self.doc_hero_labels.append(top_row)

        self.doc_badge_lbl = tk.Label(
            top_row,
            text="🩺 PUSAT DIAGNOSA & TINDAKAN DOKTER HP",
            font=("DejaVu Sans", 10, "bold"),
            fg=t["hero_badge_fg"],
            bg=t["card_bg"],
        )
        self.doc_badge_lbl.pack(side="left")
        self.doc_hero_labels.append(self.doc_badge_lbl)

        self.doc_score_lbl = tk.Label(
            top_row,
            textvariable=self.doc_health_score,
            font=("DejaVu Sans", 14, "bold"),
            fg=t["hero_badge_fg"],
            bg=t["card_bg"],
        )
        self.doc_score_lbl.pack(side="right")
        self.doc_hero_labels.append(self.doc_score_lbl)

        self.doc_ctx_lbl = tk.Label(
            hero,
            textvariable=self.doc_device_context,
            font=("DejaVu Sans", 10, "bold"),
            fg=t["hero_ctx_fg"],
            bg=t["card_bg"],
            anchor="w",
            justify="left",
        )
        self.doc_ctx_lbl.pack(fill="x", pady=(6, 4))
        self.doc_hero_labels.append(self.doc_ctx_lbl)

        self.doc_title_lbl = tk.Label(
            hero,
            textvariable=self.doc_verdict_title,
            font=("DejaVu Sans", 12, "bold"),
            fg=t["fg"],
            bg=t["card_bg"],
            anchor="w",
            justify="left",
        )
        self.doc_title_lbl.pack(fill="x", pady=(2, 4))
        self.doc_hero_labels.append(self.doc_title_lbl)

        self.doc_desc_lbl = tk.Label(
            hero,
            textvariable=self.doc_verdict_desc,
            font=("DejaVu Sans", 10),
            fg=t["muted"],
            bg=t["card_bg"],
            anchor="w",
            justify="left",
        )
        self.doc_desc_lbl.pack(fill="x", pady=(0, 12))
        self.doc_hero_labels.append(self.doc_desc_lbl)
        
        # State animasi persen diagnosa
        self.is_diagnosing = False
        self.diag_anim_job = None
        self.diag_percent = 0

        # Bar progress + angka persen saja (tanpa teks tahapan)
        self.doc_loading_frame = tk.Frame(hero, bg=t["card_bg"])
        self.doc_hero_labels.append(self.doc_loading_frame)

        self.doc_progress_bar = ttk.Progressbar(
            self.doc_loading_frame,
            mode="determinate",
            maximum=100,
            value=0,
        )
        self.doc_progress_bar.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.doc_percent_lbl = tk.Label(
            self.doc_loading_frame,
            text="0%",
            font=("DejaVu Sans", 10, "bold"),
            fg=t["accent"],
            bg=t["card_bg"],
            width=5,
            anchor="e",
        )
        self.doc_percent_lbl.pack(side="right")
        self.doc_hero_labels.append(self.doc_percent_lbl)

        hero.bind("<Configure>", lambda e: [
            self.doc_ctx_lbl.configure(wraplength=max(280, e.width - 40)),
            self.doc_title_lbl.configure(wraplength=max(280, e.width - 40)),
            self.doc_desc_lbl.configure(wraplength=max(280, e.width - 40)),
            self._refresh_active_scroll(),
        ])

        self.btn_doctor_diagnose = ttk.Button(
            hero,
            textvariable=self.doc_primary_btn_text,
            style="DoctorHero.TButton",
            command=self.start_full_diagnosis,
        )
        self.btn_doctor_diagnose.pack(fill="x", pady=(0, 8))

        self.btn_doctor_one_click = ttk.Button(
            hero,
            text="⚡ Terapkan Semua Solusi Otomatis (1-Klik Perbaikan)",
            style="Primary.TButton",
            command=self.execute_doctor_one_click_fix,
        )
        self.btn_doctor_one_click.pack(fill="x")

        self.doc_results_container = ttk.Frame(parent)

        quick_box = ttk.LabelFrame(self.doc_results_container, text="💊 Langkah Penyelesaian Cepat di Aplikasi", padding=12)
        quick_box.pack(fill="x", pady=(0, 12))
        quick_box.columnconfigure(0, weight=1, uniform="doc_q2")
        quick_box.columnconfigure(1, weight=1, uniform="doc_q2")

        quick_grid = [
            (0, 0, "❄️ Dinginkan HP & Mode Hemat Daya", "Success.TButton", self.action_cool_and_save_battery),
            (0, 1, "🚀 Legakan RAM & Tidurkan App Latar", "Primary.TButton", self.action_boost_ram_and_cache),
            (1, 0, "🧹 Bersihkan Cache & Sampah Tersembunyi", "Action.TButton", self.action_clean_hidden_and_cache),
            (1, 1, "⚡ Percepat Animasi (0.5x) & Timeout Layar", "Action.TButton", self.action_speedup_animations),
            (2, 0, "🛡️ Reset Proxy Aneh & Matikan TCP ADB", "Danger.TButton", self.action_reset_proxy_and_tcp_adb),
            (2, 1, "📶 Segarkan Jaringan & Tes Ping", "Action.TButton", self.action_refresh_network),
        ]
        for r_i, c_i, txt, st, cmd in quick_grid:
            ttk.Button(quick_box, text=txt, style=st, command=cmd).grid(
                row=r_i,
                column=c_i,
                sticky="ew",
                padx=(0 if c_i == 0 else 6, 6 if c_i == 0 else 0),
                pady=(0 if r_i == 0 else 6, 0),
            )

        self.doc_findings_frame = ttk.LabelFrame(
            self.doc_results_container,
            text="📋 Semua Hasil Pengecekan Real-Time (Perlu Tindakan di Atas, Aman/Normal di Bawah)",
            padding=12,
        )
        self.doc_findings_frame.pack(fill="x", pady=(0, 12))

        self.doc_cards_container = ttk.Frame(self.doc_findings_frame)
        self.doc_cards_container.pack(fill="x")
        self.doc_finding_cards = []

        sec_box = ttk.LabelFrame(
            self.doc_results_container,
            text="🕵️ Laporan Real-Time Cache, File Tersembunyi & Keamanan Perangkat",
            padding=12,
        )
        sec_box.pack(fill="x", pady=(0, 12))
        self.sec_report_box = tk.Text(sec_box, wrap="word", font=("DejaVu Sans Mono", 9), height=14, bd=0, highlightthickness=0)
        self.sec_report_box.pack(fill="x")

    def _get_finding_palette(self, status_lbl, needs_act, mode):
        is_crit = any(k in status_lbl for k in ("KRITIS", "PENUH", "PANAS", "RISIKO"))
        if is_crit:
            return (
                "#DC2626" if mode == "light" else "#EF4444",
                "#B91C1C" if mode == "light" else "#F87171",
                "#FEF2F2" if mode == "light" else "#2A2A2D",
            )
        if needs_act:
            return (
                "#D97706" if mode == "light" else "#F59E0B",
                "#B45309" if mode == "light" else "#FBBF24",
                "#FFFBEB" if mode == "light" else "#2A2A2D",
            )
        return (
            "#059669" if mode == "light" else "#10B981",
            "#047857" if mode == "light" else "#34D399",
            "#ECFDF5" if mode == "light" else "#2A2A2D",
        )

    def _render_finding_cards(self, findings):
        for child in self.doc_cards_container.winfo_children():
            child.destroy()
        self.doc_finding_cards.clear()

        ordered = sorted(findings, key=lambda x: (0 if x.get("needs_action") else 1))
        mode = self.current_theme
        t = THEMES[mode]
        avail_w = max(320, self.doc_findings_frame.winfo_width() - 60)

        for item in ordered:
            aspect = item["aspect"]
            cond = item["condition"]
            status_lbl = item["status"]
            guide_sol = item["guide_solution"]
            action_cb = item.get("action_cb")
            action_txt = item.get("action_txt", "Terapkan Solusi")
            needs_act = bool(item.get("needs_action"))

            border_col, badge_col, card_bg = self._get_finding_palette(status_lbl, needs_act, mode)

            card = tk.Frame(
                self.doc_cards_container,
                bg=card_bg,
                highlightbackground=border_col,
                highlightthickness=2 if needs_act else 1,
                padx=14,
                pady=10,
            )
            card.pack(fill="x", pady=(0, 8))

            head_row = tk.Frame(card, bg=card_bg)
            head_row.pack(fill="x")

            lbl_badge = tk.Label(
                head_row,
                text=status_lbl,
                font=("DejaVu Sans", 9, "bold"),
                bg=card_bg,
                fg=badge_col,
                anchor="e",
            )
            lbl_badge.pack(side="right", padx=(8, 0))

            prefix_tag = "[PERLU TINDAKAN] " if needs_act else "[TERPANTAU] "
            lbl_title = tk.Label(
                head_row,
                text=f"{prefix_tag}{aspect} | {cond}",
                font=("DejaVu Sans", 10, "bold"),
                bg=card_bg,
                fg=t["fg"],
                anchor="w",
                justify="left",
                wraplength=max(220, avail_w - 170),
            )
            lbl_title.pack(side="left", fill="x", expand=True)

            lbl_body = tk.Label(
                card,
                text=guide_sol,
                font=("DejaVu Sans", 10),
                bg=card_bg,
                fg=t["fg"],
                anchor="w",
                justify="left",
                wraplength=avail_w,
            )
            lbl_body.pack(fill="x", pady=(6, 6 if action_cb else 0))

            if action_cb:
                ttk.Button(card, text=f"🔧 {action_txt}", style="Action.TButton", command=action_cb).pack(anchor="w")

            self.doc_finding_cards.append({
                "card": card,
                "head_row": head_row,
                "title": lbl_title,
                "body": lbl_body,
                "badge": lbl_badge,
                "status_lbl": status_lbl,
                "needs_act": needs_act,
            })

        def _update_card_wraps(event):
            new_w = max(300, event.width - 60)
            for c_info in self.doc_finding_cards:
                if c_info["body"].winfo_exists():
                    c_info["body"].configure(wraplength=new_w)
                if c_info["title"].winfo_exists():
                    c_info["title"].configure(wraplength=max(200, new_w - 170))
            self._refresh_active_scroll()

        self.doc_findings_frame.bind("<Configure>", _update_card_wraps)
        self.root.after(40, self._refresh_active_scroll)

    def _restyle_doctor_cards(self):
        mode = self.current_theme
        t = THEMES[mode]
        for card_info in self.doc_finding_cards:
            border_col, badge_col, card_bg = self._get_finding_palette(
                card_info["status_lbl"], card_info["needs_act"], mode
            )
            card = card_info["card"]
            head_row = card_info["head_row"]
            lbl_title = card_info["title"]
            lbl_body = card_info["body"]
            lbl_badge = card_info["badge"]
            card.configure(bg=card_bg, highlightbackground=border_col)
            head_row.configure(bg=card_bg)
            lbl_title.configure(bg=card_bg, fg=t["fg"])
            lbl_body.configure(bg=card_bg, fg=t["fg"])
            lbl_badge.configure(bg=card_bg, fg=badge_col)

    def _refresh_active_scroll(self):
        pg = self.pages.get(getattr(self, "active_page", ""))
        if hasattr(pg, "refresh_scroll_region"):
            pg.refresh_scroll_region()

    def _start_diag_animation(self):
        self.is_diagnosing = True
        self.diag_percent = 0
        t = THEMES[self.current_theme]

        self.doc_loading_frame.configure(bg=t["card_bg"])
        self.doc_percent_lbl.configure(bg=t["card_bg"], fg=t["accent"], text="0%")
        self.doc_progress_bar.configure(value=0)

        self.doc_loading_frame.pack(fill="x", pady=(0, 10), before=self.btn_doctor_diagnose)
        self.btn_doctor_diagnose.configure(state="disabled")
        self.btn_doctor_one_click.configure(state="disabled")
        self.doc_primary_btn_text.set("⏳ 0%")
        self.doc_health_score.set("0%")

        self._tick_diag_animation()

    def _tick_diag_animation(self):
        if not self.is_diagnosing:
            return

        # Naik cepat di awal lalu melambat hingga mentok di 95% sambil menunggu ADB selesai
        if self.diag_percent < 45:
            self.diag_percent += 5
        elif self.diag_percent < 75:
            self.diag_percent += 3
        elif self.diag_percent < 95:
            self.diag_percent += 1

        pct_str = f"{self.diag_percent}%"
        self.doc_progress_bar.configure(value=self.diag_percent)
        self.doc_percent_lbl.configure(text=pct_str)
        self.doc_primary_btn_text.set(f"⏳ {pct_str}")
        self.doc_health_score.set(pct_str)

        self.diag_anim_job = self.root.after(90, self._tick_diag_animation)

    def _stop_diag_animation(self, success=True):
        self.is_diagnosing = False
        if self.diag_anim_job:
            self.root.after_cancel(self.diag_anim_job)
            self.diag_anim_job = None

        if success:
            self.doc_progress_bar.configure(value=100)
            self.doc_percent_lbl.configure(text="100%")
            self.doc_primary_btn_text.set("100%")
            self.root.update_idletasks()
            self.root.after(220, self._hide_diag_bar)
        else:
            self._hide_diag_bar()

    def _hide_diag_bar(self):
        self.doc_loading_frame.pack_forget()
        self.btn_doctor_diagnose.configure(state="normal")
        self.btn_doctor_one_click.configure(state="normal")
    
    def start_full_diagnosis(self):
        """Dijalankan saat pengguna menekan tombol Diagnosa: memeriksa kondisi nyata perangkat & memunculkan hasil."""
        if self.is_diagnosing:
            return

        dev_id = self.device.get().strip()
        ios_devs = self.latest_metrics.get("ios_devices", [])

        if not dev_id and not ios_devs:
            self.refresh_devices(silent=False)
            dev_id = self.device.get().strip()
            ios_devs = self.latest_metrics.get("ios_devices", [])
            if not dev_id and not ios_devs:
                messagebox.showinfo(
                    "Belum Ada Perangkat",
                    "Hubungkan HP Android via kabel USB (aktifkan USB Debugging) atau sambungkan iPhone/iOS, lalu klik 'Mulai Diagnosa HP Sekarang'.",
                    parent=self.root,
                )
                return

        self.status.set("🩺 Sedang melakukan diagnosa menyeluruh ke perangkat...")
        self._start_diag_animation()

        def _worker():
            try:
                if dev_id:
                    deep_raw = self.os_handler.run_deep_doctor_scan(dev_id)
                    hc_data = self.os_handler.scan_hidden_and_cache_items(dev_id)
                    self.root.after(0, lambda d_raw=deep_raw, h_data=hc_data: [
                        self._stop_diag_animation(success=True),
                        self._apply_android_diagnosis(dev_id, d_raw, h_data),
                    ])
                elif ios_devs:
                    ios_infos = []
                    for d in ios_devs:
                        b_info = get_ios_basic_info(d["udid"]) if d.get("source") == "idevice_id" else {}
                        ios_infos.append({"dev": d, "info": b_info})
                    self.root.after(0, lambda info_list=ios_infos: [
                        self._stop_diag_animation(success=True),
                        self._apply_ios_diagnosis(info_list),
                    ])
            except Exception as exc:
                self.root.after(0, lambda err=exc: [
                    self._stop_diag_animation(success=False),
                    self.doc_primary_btn_text.set("🩺 Mulai Diagnosa HP Sekarang"),
                    self.doc_health_score.set("Gagal"),
                    self.show_error("Gagal Menjalankan Diagnosa", err),
                ])

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_android_diagnosis(self, device_id, deep_raw, hc_data):
        """Membangun diagnosa & laporan nyata khusus perangkat Android yang tersambung."""
        sections = {}
        curr_tag = None
        for l in deep_raw.splitlines():
            s = l.strip()
            if s.startswith("===") and s.endswith("==="):
                curr_tag = s.strip("=")
                sections[curr_tag] = []
            elif curr_tag:
                sections[curr_tag].append(s)

        acc_raw = "\n".join(sections.get("ACCESSIBILITY", [])).strip()
        has_acc = bool(acc_raw and acc_raw.lower() not in ("null", "none"))

        adm_raw = [x for x in sections.get("DEVICE_ADMIN", []) if x]
        has_adm = len(adm_raw) > 0

        proxy_adb = sections.get("PROXY_ADB", [])
        http_proxy = ""
        adb_wifi = ""
        adb_tcp = ""
        for item in proxy_adb:
            if item.startswith("HTTP_PROXY="):
                http_proxy = item.split("=", 1)[1].strip()
            elif item.startswith("ADB_WIFI="):
                adb_wifi = item.split("=", 1)[1].strip()
            elif item.startswith("ADB_TCP="):
                adb_tcp = item.split("=", 1)[1].strip()

        has_proxy = bool(http_proxy and http_proxy.lower() not in (":0", "null", ""))
        has_tcp_or_wifi_adb = (adb_wifi == "1") or (bool(adb_tcp) and adb_tcp not in ("", "-1"))

        tether_if = [x for x in sections.get("TETHER", []) if x]
        has_vpn = any("tun" in x or "tap" in x for x in tether_if)
        has_hotspot = any(k in x for x in tether_if for k in ("ap0", "swlan", "rndis", "wlan1"))

        sideloads = [x for x in sections.get("SIDELOAD", []) if x]
        has_sideload = len(sideloads) > 0

        anim_vals = [x for x in sections.get("ANIM", []) if x]
        slow_anim = any(v in ("1", "1.0", "1.5", "2", "2.0") for v in anim_vals)

        timeout_ms = 60000
        for dt_line in sections.get("DOZE_TIMEOUT", []):
            if dt_line.startswith("TIMEOUT=") and dt_line.split("=", 1)[1].strip().isdigit():
                timeout_ms = int(dt_line.split("=", 1)[1].strip())

        wakelocks = [x for x in sections.get("WAKELOCKS", []) if x]
        run_procs = [x for x in sections.get("RUNNING_APPS", []) if x]

        hidden_items = hc_data.get("hidden_items", [])
        cache_dirs = hc_data.get("cache_dirs", [])
        cache_sizes = hc_data.get("cache_sizes", [])
        hidden_cnt = len(hidden_items)
        cache_dir_cnt = len(cache_dirs)

        m = self.latest_metrics
        score = 100
        prescriptions = []
        findings = []

        b_temp = m["bat_temp"]
        s_temp = m["soc_temp"]
        if b_temp >= 41.5 or s_temp >= 68.0:
            score -= 22
            prescriptions.append("cool_down")
            findings.append({
                "needs_action": True,
                "aspect": "🌡️ Suhu Baterai & Chipset",
                "condition": f"Baterai {b_temp:.1f}°C | SoC {s_temp:.1f}°C",
                "status": "🚨 PANAS",
                "guide_solution": "Suhu tinggi terdeteksi langsung dari sensor perangkat.\nPenyelesaian: Aktifkan Mode Hemat Daya & redupkan layar, lepaskan casing saat mengisi daya, dan hindari pemakaian berat saat suhu naik.",
                "action_cb": self.action_cool_and_save_battery,
                "action_txt": "Dinginkan HP & Hemat Daya",
            })
        elif b_temp >= 38.0 or s_temp >= 58.0:
            score -= 8
            prescriptions.append("cool_down")
            findings.append({
                "needs_action": True,
                "aspect": "🌡️ Suhu Baterai & Chipset",
                "condition": f"Baterai {b_temp:.1f}°C | SoC {s_temp:.1f}°C",
                "status": "⚠️ HANGAT",
                "guide_solution": "Suhu perangkat mulai meningkat dari suhu ideal.\nPenyelesaian: Redupkan kecerahan layar dan batasi aplikasi latar belakang bila HP terasa hangat.",
                "action_cb": self.action_cool_and_save_battery,
                "action_txt": "Redupkan & Hemat Daya",
            })
        else:
            findings.append({
                "needs_action": False,
                "aspect": "🌡️ Suhu Baterai & Chipset",
                "condition": f"Baterai {b_temp:.1f}°C | SoC {s_temp:.1f}°C",
                "status": "✅ NORMAL",
                "guide_solution": "Suhu baterai dan prosesor berada dalam rentang kerja wajar.",
            })

        bat_pct = m["bat_pct"]
        p_saver = m["power_saver"]
        if bat_pct <= 20 and not p_saver:
            score -= 14
            prescriptions.append("cool_down")
            findings.append({
                "needs_action": True,
                "aspect": "🔋 Baterai & Mode Hemat Daya",
                "condition": f"Daya {bat_pct:.0f}% | Hemat Daya: OFF",
                "status": "⚠️ PERLU HEMAT DAYA",
                "guide_solution": "Baterai di bawah 20% dan Mode Hemat Daya belum aktif.\nPenyelesaian: Aktifkan Mode Hemat Daya dan redupkan layar agar daya bertahan lebih lama.",
                "action_cb": self.action_cool_and_save_battery,
                "action_txt": "Aktifkan Mode Hemat Daya",
            })
        else:
            findings.append({
                "needs_action": False,
                "aspect": "🔋 Baterai & Mode Hemat Daya",
                "condition": f"Daya {bat_pct:.0f}% | Hemat Daya: {'ON' if p_saver else 'OFF'}",
                "status": "✅ NORMAL",
                "guide_solution": "Status daya dan pengaturan hemat daya terpantau aman.",
            })

        mem_pct = m["mem_pct"]
        if mem_pct >= 85.0:
            score -= 18
            prescriptions.append("boost_ram")
            findings.append({
                "needs_action": True,
                "aspect": "💾 Penggunaan RAM",
                "condition": f"RAM Terpakai {mem_pct:.1f}%",
                "status": "🚨 PENUH",
                "guide_solution": "RAM hampir penuh sehingga aplikasi berisiko tertutup otomatis atau patah-patah.\nPenyelesaian: Tutup paksa aplikasi berat/latar belakang yang tidak dipakai dan bersihkan cache.",
                "action_cb": self.action_boost_ram_and_cache,
                "action_txt": "Legakan RAM Sekarang",
            })
        elif mem_pct >= 72.0:
            score -= 8
            prescriptions.append("boost_ram")
            findings.append({
                "needs_action": True,
                "aspect": "💾 Penggunaan RAM",
                "condition": f"RAM Terpakai {mem_pct:.1f}%",
                "status": "⚠️ TINGGI",
                "guide_solution": "Pemakaian RAM cukup tinggi.\nPenyelesaian: Bersihkan cache dan tutup aplikasi yang tidak diperlukan bila terasa lambat.",
                "action_cb": self.action_boost_ram_and_cache,
                "action_txt": "Bersihkan Cache & RAM",
            })
        else:
            findings.append({
                "needs_action": False,
                "aspect": "💾 Penggunaan RAM",
                "condition": f"RAM Terpakai {mem_pct:.1f}%",
                "status": "✅ NORMAL",
                "guide_solution": "Kapasitas RAM tersedia cukup longgar.",
            })

        cpu_pct = m["cpu_pct"]
        if cpu_pct >= 80.0:
            score -= 16
            prescriptions.append("boost_ram")
            findings.append({
                "needs_action": True,
                "aspect": "🧠 Beban Prosesor (CPU)",
                "condition": f"CPU {cpu_pct:.1f}% | Proses aktif: {len(run_procs)}",
                "status": "🚨 TINGGI",
                "guide_solution": "Beban CPU tinggi terdeteksi pada saat pemindaian.\nPenyelesaian: Hentikan proses/aplikasi berat yang berjalan di latar belakang.",
                "action_cb": self.action_boost_ram_and_cache,
                "action_txt": "Ringankan Beban CPU",
            })
        else:
            findings.append({
                "needs_action": False,
                "aspect": "🧠 Beban Prosesor (CPU)",
                "condition": f"CPU {cpu_pct:.1f}% | Proses aktif: {len(run_procs)}",
                "status": "✅ NORMAL",
                "guide_solution": "Beban kerja prosesor terpantau normal.",
            })

        drv_pct = m["drv_pct"]
        if drv_pct >= 90.0:
            score -= 18
            prescriptions.append("clean_cache")
            findings.append({
                "needs_action": True,
                "aspect": "💿 Penyimpanan Internal",
                "condition": f"Terpakai {drv_pct:.1f}%",
                "status": "🚨 KRITIS",
                "guide_solution": "Penyimpanan internal hampir penuh (≥90%).\nPenyelesaian: Bersihkan cache/file sampah dan pindahkan file besar ke laptop atau cloud.",
                "action_cb": self.action_clean_hidden_and_cache,
                "action_txt": "Bersihkan Cache & Sampah",
            })
        elif drv_pct >= 78.0:
            score -= 8
            prescriptions.append("clean_cache")
            findings.append({
                "needs_action": True,
                "aspect": "💿 Penyimpanan Internal",
                "condition": f"Terpakai {drv_pct:.1f}%",
                "status": "⚠️ MULAI PENUH",
                "guide_solution": "Penyimpanan internal sudah terpakai lebih dari 78%.\nPenyelesaian: Bersihkan cache berkala dan cek file berukuran besar.",
                "action_cb": self.action_clean_hidden_and_cache,
                "action_txt": "Bersihkan Cache",
            })
        else:
            findings.append({
                "needs_action": False,
                "aspect": "💿 Penyimpanan Internal",
                "condition": f"Terpakai {drv_pct:.1f}%",
                "status": "✅ NORMAL",
                "guide_solution": "Ruang penyimpanan internal masih mencukupi.",
            })

        if cache_dir_cnt > 0 or hidden_cnt > 0:
            score -= 6 if (cache_dir_cnt + hidden_cnt) < 25 else 12
            prescriptions.append("clean_cache")
            findings.append({
                "needs_action": True,
                "aspect": "🗂️ Cache & File Tersembunyi (/sdcard)",
                "condition": f"{cache_dir_cnt} folder cache | {hidden_cnt} item tersembunyi (.*)",
                "status": "⚠️ TERDETEKSI",
                "guide_solution": "Ditemukan folder cache dan/atau file/folder berawalan titik (.*) di penyimpanan.\nPenyelesaian: Periksa daftar pada laporan di bawah; bersihkan cache yang aman dan tinjau file tersembunyi sebelum menghapus.",
                "action_cb": self.action_clean_hidden_and_cache,
                "action_txt": "Bersihkan Cache Aman",
            })
        else:
            findings.append({
                "needs_action": False,
                "aspect": "🗂️ Cache & File Tersembunyi (/sdcard)",
                "condition": "0 folder cache | 0 item tersembunyi",
                "status": "✅ BERSIH",
                "guide_solution": "Tidak ditemukan folder cache atau item tersembunyi pada pemindaian.",
            })

        if has_proxy or has_tcp_or_wifi_adb:
            score -= 15
            prescriptions.append("reset_proxy_adb")
            detail_sec = []
            if has_proxy:
                detail_sec.append(f"HTTP Proxy aktif ({http_proxy})")
            if has_tcp_or_wifi_adb:
                detail_sec.append(f"ADB TCP/Wi-Fi aktif (port={adb_tcp}, wifi={adb_wifi})")
            findings.append({
                "needs_action": True,
                "aspect": "🛡️ Proxy Jaringan & Port ADB",
                "condition": " | ".join(detail_sec),
                "status": "🚨 RISIKO JARINGAN",
                "guide_solution": "Terdeteksi pengaturan proxy jaringan atau port ADB terbuka di luar USB.\nPenyelesaian: Reset proxy ke :0 dan kembalikan ADB ke mode USB saja jika Anda tidak sedang menggunakannya.",
                "action_cb": self.action_reset_proxy_and_tcp_adb,
                "action_txt": "Reset Proxy & Tutup Port ADB",
            })
        else:
            findings.append({
                "needs_action": False,
                "aspect": "🛡️ Proxy Jaringan & Port ADB",
                "condition": "Proxy: Tidak aktif | ADB: Mode USB",
                "status": "✅ AMAN",
                "guide_solution": "Tidak ada proxy global maupun port ADB jaringan yang terbuka.",
            })

        sec_notes = []
        if has_acc:
            sec_notes.append(f"Layanan Aksesibilitas aktif: {acc_raw[:160]}")
        if has_adm:
            sec_notes.append(f"Device Admin aktif ({len(adm_raw)} entri)")
        if has_sideload:
            sec_notes.append(f"Riwayat instalasi non-Play Store / sideload ({len(sideloads)} paket)")
        if has_vpn:
            sec_notes.append("Antarmuka tunnel VPN (tun/tap) terdeteksi aktif")

        if sec_notes:
            score -= 6
            findings.append({
                "needs_action": True,
                "aspect": "🔐 Izin Sistem, Aksesibilitas & Paket",
                "condition": f"{len(sec_notes)} indikator terdeteksi",
                "status": "🔍 PERLU DITINJAU",
                "guide_solution": "Beberapa fitur sensitif/riwayat instalasi terdeteksi aktif:\n• " + "\n• ".join(sec_notes) + "\nPastikan seluruh aplikasi dan layanan tersebut memang Anda kenali.",
                "action_cb": None,
            })
        else:
            findings.append({
                "needs_action": False,
                "aspect": "🔐 Izin Sistem, Aksesibilitas & Paket",
                "condition": "Tidak ada anomali mencolok",
                "status": "✅ AMAN",
                "guide_solution": "Layanan aksesibilitas, device admin, dan riwayat paket tidak menunjukkan indikator mencurigakan.",
            })

        if slow_anim or timeout_ms >= 120000:
            score -= 5
            prescriptions.append("speedup_ui")
            findings.append({
                "needs_action": True,
                "aspect": "⚡ Respons Animasi & Timeout Layar",
                "condition": f"Skala animasi: {anim_vals} | Timeout: {timeout_ms // 1000} dtk",
                "status": "💡 BISA DIPERCEPAT",
                "guide_solution": "Skala animasi atau batas waktu layar mati masih panjang.\nPenyelesaian: Setel skala animasi ke 0.5x dan timeout layar ke 30 detik agar terasa lebih responsif.",
                "action_cb": self.action_speedup_animations,
                "action_txt": "Percepat Animasi (0.5x)",
            })
        else:
            findings.append({
                "needs_action": False,
                "aspect": "⚡ Respons Animasi & Timeout Layar",
                "condition": f"Skala animasi: {anim_vals or ['0.5']} | Timeout: {timeout_ms // 1000} dtk",
                "status": "✅ OPTIMAL",
                "guide_solution": "Pengaturan animasi dan waktu tunggu layar sudah responsif.",
            })

        sig_dbm = m.get("signal_dbm")
        if sig_dbm is not None and sig_dbm <= -105:
            score -= 6
            prescriptions.append("network_check")
            findings.append({
                "needs_action": True,
                "aspect": "📶 Kekuatan Sinyal Jaringan",
                "condition": f"Sinyal {sig_dbm} dBm",
                "status": "⚠️ LEMAH",
                "guide_solution": "Sinyal seluler/Wi-Fi tergolong lemah (≤ -105 dBm), yang dapat memicu koneksi terputus dan konsumsi daya lebih besar.\nPenyelesaian: Segarkan koneksi jaringan dan uji ping ke 8.8.8.8.",
                "action_cb": self.action_refresh_network,
                "action_txt": "Segarkan Jaringan & Ping",
            })
        else:
            sig_str = f"{sig_dbm} dBm" if sig_dbm is not None else "Terpantau"
            findings.append({
                "needs_action": False,
                "aspect": "📶 Kekuatan Sinyal Jaringan",
                "condition": f"Sinyal {sig_str} | VPN: {'Aktif' if has_vpn else 'Tidak'} | Hotspot: {'Aktif' if has_hotspot else 'Tidak'}",
                "status": "✅ NORMAL",
                "guide_solution": "Status antarmuka jaringan terpantau normal.",
            })

        findings.append({
            "needs_action": False,
            "aspect": "🆕 Kelayakan & Integritas HP Baru (QC)",
            "condition": f"{self.qc_summary_verdict.get()} | {self.qc_bootloader_state.get()}",
            "status": "📋 QC TERCERMIN",
            "guide_solution": (
                f"Serial: {self.qc_serial_no.get()} | {self.qc_root_status.get()}\n"
                f"Kamera & Sensor: {self.qc_cameras_info.get()} — {self.qc_sensors_info.get()}\n"
                "Tip beli HP baru: Cek juga fisik layar (dead pixel), tombol fisik, mikrofon/speaker, dan kamera secara langsung."
            ),
            "action_cb": self.scan_new_phone_qc_button,
            "action_txt": "Perbarui Cek HP Baru",
        })

        score = max(0, min(100, score))
        action_needed_count = sum(1 for f in findings if f.get("needs_action"))

        unique_presc = []
        for p in prescriptions:
            if p not in unique_presc:
                unique_presc.append(p)
        self.active_prescriptions = unique_presc

        brand_model = m.get("brand_model") or device_id
        self.doc_device_context.set(f"Perangkat Terdiagnosa: {brand_model} ({device_id})")
        self.doc_health_score.set(f"Skor: {score}/100")

        if action_needed_count == 0:
            self.doc_verdict_title.set("Hasil Diagnosa: Seluruh Aspek Utama Terpantau Normal")
            self.doc_verdict_desc.set(
                f"Pemindaian selesai untuk {brand_model}. Tidak ada poin yang memerlukan tindakan mendesak saat ini. Rincian lengkap tetap tersedia di bawah."
            )
        else:
            self.doc_verdict_title.set(f"Hasil Diagnosa: {action_needed_count} Aspek Memerlukan Perhatian / Tindakan")
            self.doc_verdict_desc.set(
                "Item yang membutuhkan langkah lanjutan ditampilkan di bagian paling atas. Anda dapat menanganinya satu per satu atau menekan tombol perbaikan otomatis di bawah."
            )

        self.diagnosis_executed = True
        self.doc_primary_btn_text.set("🔄 Diagnosa Ulang Perangkat")
        self.doc_results_container.pack(fill="x", pady=(0, 12))
        self._render_finding_cards(findings)

        # Paksa hitung ulang ukuran kartu setelah wraplength selesai di-layout pada diagnosa pertama
        self.root.update_idletasks()
        self._refresh_active_scroll()
        self.root.after(150, self._refresh_active_scroll)

        report_lines = [
            f"Waktu Pemindaian : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Perangkat        : {brand_model} [{device_id}]",
            f"Skor Kesehatan   : {score}/100 ({action_needed_count} poin perlu perhatian)",
            "",
            "--- 1. RINGKASAN CACHE & FILE TERSEMBUNYI (/sdcard) ---",
            f"Jumlah folder cache terdeteksi : {cache_dir_cnt}",
            f"Jumlah file/folder (.*)        : {hidden_cnt}",
        ]
        if cache_sizes:
            report_lines.append("Ukuran beberapa direktori cache:")
            for cs in cache_sizes[:15]:
                report_lines.append(f"  • {cs}")
        if hidden_items:
            report_lines.append("Contoh file/folder tersembunyi (.*):")
            for hi in hidden_items[:25]:
                report_lines.append(f"  • {hi}")
        if not cache_sizes and not hidden_items:
            report_lines.append("  (Tidak ada detail ukuran cache atau item tersembunyi tambahan)")

        report_lines += [
            "",
            "--- 2. INDIKATOR KEAMANAN, PROXY, ADB & KONFIGURASI ---",
            f"HTTP Proxy        : {http_proxy or 'Tidak diatur'}",
            f"ADB TCP Port      : {adb_tcp or 'Nonaktif'}",
            f"ADB Wi-Fi         : {adb_wifi or '0'}",
            f"Accessibility     : {acc_raw.replace(chr(10), ', ') if has_acc else 'Tidak ada'}",
            f"Device Admin      : {', '.join(adm_raw) if has_adm else 'Tidak ada'}",
            f"Antarmuka VPN/Hotspot: {', '.join(tether_if) if tether_if else 'Tidak ada'}",
            f"Sideload / Installer: {', '.join(sideloads[:10]) if sideloads else 'Tidak tercatat'}",
            f"Wakelock Aktif    : {len(wakelocks)} baris terdeteksi",
        ]

        self.sec_report_box.configure(state="normal")
        self.sec_report_box.delete("1.0", "end")
        self.sec_report_box.insert("1.0", "\n".join(report_lines))
        self.sec_report_box.configure(state="disabled")
        self.status.set(f"🩺 Diagnosa selesai ({score}/100) — {action_needed_count} poin perlu perhatian.")
        self.root.after(60, self._refresh_active_scroll)

    def _apply_ios_diagnosis(self, ios_infos):
        """Membangun diagnosa khusus perangkat iOS/iPhone yang terhubung."""
        first = ios_infos[0]
        dev = first["dev"]
        info = first.get("info") or {}
        name = info.get("DeviceName") or dev.get("udid") or "iPhone/iOS"
        model = info.get("ProductType") or "iOS Device"
        ver = info.get("ProductVersion") or "-"
        bat = info.get("BatteryCurrentCapacity")

        self.active_prescriptions = []
        self.doc_device_context.set(f"Perangkat Terdiagnosa: {name} ({model}, iOS {ver})")
        self.doc_health_score.set("iOS Terdeteksi")
        self.doc_verdict_title.set("Perangkat iOS Terhubung — Mode Pemeriksaan Dasar")
        self.doc_verdict_desc.set(
            "Perintah shell/root Android tidak berlaku pada iOS. Informasi dasar perangkat yang terbaca ditampilkan di bawah."
        )

        findings = [
            {
                "needs_action": False,
                "aspect": "📱 Identitas Perangkat iOS",
                "condition": f"{name} | Model: {model} | iOS {ver}",
                "status": "ℹ️ TERBACA",
                "guide_solution": "Perangkat iOS terdeteksi oleh sistem. Fitur kontrol mendalam berbasis ADB hanya tersedia untuk perangkat Android.",
            },
            {
                "needs_action": False,
                "aspect": "🔋 Kapasitas Baterai iOS",
                "condition": f"{bat}%" if bat is not None else "Tidak tersedia via diagnostik dasar",
                "status": "ℹ️ TERBACA",
                "guide_solution": "Informasi baterai dibaca dari layanan perangkat iOS bila tersedia.",
            },
        ]

        self.diagnosis_executed = True
        self.doc_primary_btn_text.set("🔄 Diagnosa Ulang Perangkat")
        self.doc_results_container.pack(fill="x", pady=(0, 12))
        self._render_finding_cards(findings)
        
        self.root.update_idletasks()
        self._refresh_active_scroll()
        self.root.after(150, self._refresh_active_scroll)

        report_txt = "\n".join([
            f"Waktu Pemindaian : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Platform         : iOS / iPadOS",
            f"Nama Perangkat   : {name}",
            f"Tipe Produk      : {model}",
            f"Versi OS         : {ver}",
            f"UDID             : {dev.get('udid', '-')}",
        ])
        self.sec_report_box.configure(state="normal")
        self.sec_report_box.delete("1.0", "end")
        self.sec_report_box.insert("1.0", report_txt)
        self.sec_report_box.configure(state="disabled")
        self.status.set(f"🩺 Diagnosa iOS selesai untuk {name}.")
        self.root.after(60, self._refresh_active_scroll)

    def _collect_new_phone_qc(self, device_id):
        qc_script = (
            "echo '===SERIAL==='; getprop ro.serialno; "
            "echo '===FINGERPRINT==='; getprop ro.build.fingerprint; "
            "echo '===BUILDDATE==='; getprop ro.build.date; "
            "echo '===BOOTSTATE==='; getprop ro.boot.verifiedbootstate; echo 'LOCK='$(getprop ro.boot.flash.locked); "
            "echo '===ROOTCHECK==='; command -v su || ls /system/xbin/su /system/bin/su /sbin/su 2>/dev/null || echo 'NO_SU'; "
            "echo '===BATFULL==='; cat /sys/class/power_supply/battery/charge_full 2>/dev/null || echo '-'; "
            "echo '===CAMERAS==='; dumpsys media.camera 2>/dev/null | grep -E 'Camera [0-9]+|Facing|Lens facing|Number of cameras' | head -n 12; "
            "echo '===SENSORS==='; dumpsys sensorservice 2>/dev/null | grep -E 'Accelerometer|Gyroscope|Proximity|Light|Magnetic' | head -n 10; "
            "echo '===SIMBIO==='; echo 'SIM='$(getprop gsm.sim.operator.alpha); dumpsys fingerprint 2>/dev/null | grep -i -E 'Sensor|enrolled|state' | head -n 5"
        )
        raw = self.run_adb(device_id, args=["shell", qc_script], timeout=15)

        sections = {}
        curr = None
        for line in raw.splitlines():
            s = line.strip()
            if s.startswith("===") and s.endswith("==="):
                curr = s.strip("=")
                sections[curr] = []
            elif curr:
                sections[curr].append(s)

        serial = " | ".join(sections.get("SERIAL", [])) or device_id
        fp = " | ".join(sections.get("FINGERPRINT", [])) or "-"
        bdate = " | ".join(sections.get("BUILDDATE", [])) or "-"

        boot_lines = sections.get("BOOTSTATE", [])
        boot_state = boot_lines[0] if boot_lines else "-"
        lock_raw = next((x.split("=", 1)[1] for x in boot_lines if x.startswith("LOCK=")), "")
        lock_lbl = "Terkunci (Locked=1)" if lock_raw == "1" else ("Terbuka (Unlocked=0)" if lock_raw == "0" else "-")
        boot_summary = f"Verified Boot: {boot_state} | Bootloader: {lock_lbl}"

        root_lines = [x for x in sections.get("ROOTCHECK", []) if x]
        has_su = any("NO_SU" not in x for x in root_lines)
        root_summary = "⚠️ Terdeteksi binary 'su' (Periksa status root)" if has_su else "✅ Tidak terdeteksi binary 'su' (Bersih)"

        bat_full_raw = "".join(sections.get("BATFULL", [])).strip()
        if bat_full_raw.isdigit() and int(bat_full_raw) > 0:
            mah_full = int(bat_full_raw) / 1000.0 if int(bat_full_raw) >= 10000 else float(bat_full_raw)
            bat_full_str = f"{mah_full:.0f} mAh (terbaca dari kernel)"
        else:
            bat_full_str = "Tidak terekspos kernel (lihat Kapasitas Tersisa di tab Battery)"

        cam_lines = [x for x in sections.get("CAMERAS", []) if x]
        cam_str = "; ".join(cam_lines[:4]) if cam_lines else "Terbaca via layanan media.camera (cek fisik lensa & fokus)"

        sensor_lines = [x for x in sections.get("SENSORS", []) if x]
        sensor_str = f"{len(sensor_lines)} sensor inti terdeteksi ({', '.join(sensor_lines[:4])})" if sensor_lines else "Cek sensor di dumpsys sensorservice"

        sim_bio_lines = [x for x in sections.get("SIMBIO", []) if x]
        sim_bio_str = " | ".join(sim_bio_lines[:3]) if sim_bio_lines else "-"

        verdict_parts = []
        if boot_state == "green" or lock_raw == "1":
            verdict_parts.append("Bootloader/Verified Boot Aman")
        if not has_su:
            verdict_parts.append("Tanpa Root")
        verdict_str = ("✅ " + " • ".join(verdict_parts)) if verdict_parts else "⚠️ Perlu Verifikasi Detail"

        return {
            "serial": serial,
            "build": f"{fp} ({bdate})",
            "boot": boot_summary,
            "root": root_summary,
            "bat_full": bat_full_str,
            "cameras": cam_str,
            "sensors": sensor_str,
            "sim_bio": sim_bio_str,
            "verdict": verdict_str,
        }

    def _apply_qc_to_ui(self, q):
        self.qc_serial_no.set(q["serial"])
        self.qc_build_info.set(q["build"])
        self.qc_bootloader_state.set(q["boot"])
        self.qc_root_status.set(q["root"])
        self.qc_battery_full_cap.set(q["bat_full"])
        self.qc_cameras_info.set(q["cameras"])
        self.qc_sensors_info.set(q["sensors"])
        self.qc_biometric_sim_info.set(q["sim_bio"])
        self.qc_summary_verdict.set(q["verdict"])

    def scan_new_phone_qc_button(self):
        dev_id = self.device.get().strip()
        if not dev_id:
            messagebox.showwarning("Belum Ada Perangkat", "Hubungkan HP Android via USB terlebih dahulu.", parent=self.root)
            return
        self.status.set("🔍 Sedang memeriksa kelayakan, keaslian & sensor HP baru...")

        def _worker():
            try:
                q = self._collect_new_phone_qc(dev_id)
                self.root.after(0, lambda d=q: [
                    self._apply_qc_to_ui(d),
                    self.status.set("✅ Pengecekan HP baru (QC) selesai ditampilkan."),
                ])
            except Exception as exc:
                self.root.after(0, lambda err=exc: self.show_error("Gagal Cek HP Baru", err))

        threading.Thread(target=_worker, daemon=True).start()

    def execute_doctor_one_click_fix(self):
        """Menjalankan tindakan perbaikan hanya untuk aspek yang benar-benar terdeteksi bermasalah saat diagnosa."""
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat Android terlebih dahulu.", parent=self.root)
            return

        if not self.diagnosis_executed:
            messagebox.showinfo(
                "Jalankan Diagnosa Dulu",
                "Tekan 'Mulai Diagnosa HP Sekarang' terlebih dahulu agar aplikasi mengetahui aspek mana yang perlu diperbaiki.",
                parent=self.root,
            )
            return

        if not self.active_prescriptions:
            messagebox.showinfo(
                "Tidak Ada Tindakan Diperlukan",
                "Berdasarkan hasil diagnosa terakhir, tidak ada aspek yang memerlukan perbaikan otomatis.",
                parent=self.root,
            )
            return

        label_map = {
            "cool_down": "Redupkan layar & aktifkan Mode Hemat Daya",
            "boost_ram": "Bersihkan cache & tutup aplikasi latar belakang non-sistem",
            "clean_cache": "Bersihkan cache aman perangkat",
            "reset_proxy_adb": "Reset HTTP proxy (:0) & kembalikan ADB ke mode USB",
            "speedup_ui": "Atur skala animasi ke 0.5x & timeout layar ke 30 detik",
            "network_check": "Segarkan jaringan & uji ping ke 8.8.8.8",
        }
        rincian = "\n".join(f"• {label_map.get(k, k)}" for k in self.active_prescriptions)
        if not messagebox.askyesno(
            "Konfirmasi Solusi Otomatis",
            f"Tindakan berikut akan diterapkan pada {device_id}:\n\n{rincian}\n\nLanjutkan?",
            parent=self.root,
        ):
            return

        presc_list = list(self.active_prescriptions)
        self.status.set("⚡ Menerapkan tindakan perbaikan sesuai hasil diagnosa...")

        def _worker():
            logs = []
            for key in presc_list:
                try:
                    if key == "cool_down":
                        self.run_adb(device_id, args=["shell", "settings", "put", "system", "screen_brightness", "45"])
                        self.run_adb(device_id, args=["shell", "cmd", "power", "set-mode", "1"])
                        logs.append("✓ Mode hemat daya aktif & kecerahan diturunkan")
                    elif key == "boost_ram":
                        res_c = self.os_handler.clean_system_cache(device_id)
                        pkgs_out = self.run_adb(device_id, args=["shell", "pm", "list", "packages", "-3"])
                        skip_kw = ("launcher", "inputmethod", "keyboard", "gboard", "swiftkey", "gms", "whatsapp", "line", "telegram")
                        stopped = 0
                        for line in pkgs_out.splitlines():
                            if line.startswith("package:"):
                                pkg = line.replace("package:", "", 1).strip()
                                if pkg and not any(k in pkg.lower() for k in skip_kw):
                                    self.run_adb(device_id, args=["shell", "am", "force-stop", pkg])
                                    stopped += 1
                        logs.append(f"✓ Cache dibersihkan ({res_c}) & {stopped} aplikasi latar ditutup")
                    elif key == "clean_cache":
                        res_c = self.os_handler.clean_system_cache(device_id)
                        logs.append(f"✓ Pembersihan cache selesai ({res_c})")
                    elif key == "reset_proxy_adb":
                        self.run_adb(device_id, args=["shell", "settings", "put", "global", "http_proxy", ":0"])
                        self.run_adb(device_id, args=["shell", "setprop", "service.adb.tcp.port", "-1"])
                        self.run_adb(device_id, args=["usb"])
                        logs.append("✓ Proxy direset ke :0 & ADB dikembalikan ke USB")
                    elif key == "speedup_ui":
                        for prop in ("window_animation_scale", "transition_animation_scale", "animator_duration_scale"):
                            self.run_adb(device_id, args=["shell", "settings", "put", "global", prop, "0.5"])
                        self.run_adb(device_id, args=["shell", "settings", "put", "system", "screen_off_timeout", "30000"])
                        logs.append("✓ Skala animasi 0.5x & screen timeout 30 detik diterapkan")
                    elif key == "network_check":
                        ping_out = self.run_adb(device_id, args=["shell", "ping", "-c", "2", "-W", "2", "8.8.8.8"], timeout=8)
                        logs.append(f"✓ Uji ping selesai:\n{ping_out.strip()}")
                except Exception as e:
                    logs.append(f"✗ {key}: {e}")

            summary = "\n".join(logs)
            self.root.after(0, lambda: [
                self.status.set("⚡ Tindakan perbaikan selesai. Menjalankan diagnosa ulang..."),
                messagebox.showinfo("Hasil Tindakan", summary, parent=self.root),
                self.start_full_diagnosis(),
            ])

        threading.Thread(target=_worker, daemon=True).start()

    def action_cool_and_save_battery(self):
        self.toggle_power_saver(True)
        self.change_brightness(45)

    def action_boost_ram_and_cache(self):
        device_id = self.device.get().strip()
        if not device_id:
            return
        self.clean_system_cache()

    def action_clean_hidden_and_cache(self):
        self.clean_system_cache()

    def action_speedup_animations(self):
        device_id = self.device.get().strip()
        if not device_id:
            return

        def _w():
            try:
                for prop in ("window_animation_scale", "transition_animation_scale", "animator_duration_scale"):
                    self.run_adb(device_id, args=["shell", "settings", "put", "global", prop, "0.5"])
                self.run_adb(device_id, args=["shell", "settings", "put", "system", "screen_off_timeout", "30000"])
                self.root.after(0, lambda: self.status.set("⚡ Animasi diatur ke 0.5x & timeout layar 30 detik."))
            except Exception as exc:
                self.root.after(0, lambda err=exc: self.show_error("Gagal Mengatur Animasi", err))

        threading.Thread(target=_w, daemon=True).start()

    def action_reset_proxy_and_tcp_adb(self):
        device_id = self.device.get().strip()
        if not device_id:
            return

        def _w():
            try:
                self.run_adb(device_id, args=["shell", "settings", "put", "global", "http_proxy", ":0"])
                self.run_adb(device_id, args=["shell", "setprop", "service.adb.tcp.port", "-1"])
                self.run_adb(device_id, args=["usb"])
                self.root.after(0, lambda: self.status.set("🛡️ HTTP Proxy direset ke :0 dan port ADB TCP ditutup."))
            except Exception as exc:
                self.root.after(0, lambda err=exc: self.show_error("Gagal Reset Proxy / ADB", err))

        threading.Thread(target=_w, daemon=True).start()

    def action_refresh_network(self):
        self.run_ping_test()
    
    # =========================================================================
    # HALAMAN 2: MEMORY (RAM & SWAP + TABEL RAM APLIKASI RAMAH PEMULA)
    # =========================================================================
    def _build_memory_page(self, parent):
        self._add_info_box(
            parent,
            "Memory (RAM & Swap/ZRAM)",
            "RAM adalah ruang kerja sementara HP. Klik salah satu aplikasi di daftar bawah untuk melihat rincian penggunaan RAM-nya dalam satuan MB yang mudah dibaca, lalu Anda bisa langsung menutup paksa atau membersihkan sampahnya."
        )
        self.mem_sparkline = AreaSparkline(
            parent, title="Memory Usage", subtitle="",
            line_color="#C084FC", fill_color="#4A1D42", unit="%", height=400
        )
        self.mem_sparkline.pack(fill="x", pady=(0, 10))

        self._add_properties_card(parent, "💾 Rincian Kapasitas Memori HP", [
            ("RAM Terpakai / Total:", self.dashboard_ram),
            ("Sisa RAM Tersedia (Free):", self.dashboard_ram_free),
            ("Memori Cache Sistem:", self.dashboard_ram_cached),
            ("Swap / ZRAM (Memori Virtual):", self.dashboard_swap),
        ])

        # Kartu Kontrol RAM & Aplikasi (Grid 4 Kolom Simetris Penuh)
        mem_ctrl = ttk.LabelFrame(parent, text="⚡ Kontrol & Analisis Memori Aplikasi", padding=12)
        mem_ctrl.pack(fill="x", pady=(4, 10))
        for c in range(4):
            mem_ctrl.columnconfigure(c, weight=1, uniform="mem_btn_col")

        mem_buttons = [
            (0, "🔄 Muat Daftar Aplikasi", "Action.TButton", self.load_memory_packages_list),
            (1, "📊 Analisis RAM Terpilih", "Primary.TButton", self.load_memory_details_for_selected),
            (2, "🛑 Tutup Paksa Aplikasi", "Danger.TButton", self.force_stop_from_mem_tab),
            (3, "🧹 Bersihkan Sampah Cache", "Success.TButton", self.clean_system_cache),
        ]
        for c_idx, txt, st, cmd in mem_buttons:
            ttk.Button(mem_ctrl, text=txt, style=st, command=cmd).grid(
                row=0,
                column=c_idx,
                sticky="ew",
                padx=(0 if c_idx == 0 else 6, 0),
            )

        # Split Panel Kiri (35%) & Kanan (65%)
        mem_split = ttk.Frame(parent)
        mem_split.pack(fill="both", expand=True, pady=4)
        mem_split.columnconfigure(0, weight=35, uniform="mem_split_col")
        mem_split.columnconfigure(1, weight=65, uniform="mem_split_col")
        mem_split.rowconfigure(0, weight=1)

        # --- PANEL KIRI: Daftar Aplikasi dengan Horizontal Scrollbar Aktif ---
        left_mem = ttk.Frame(mem_split)
        left_mem.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left_mem.grid_propagate(False)
        left_mem.rowconfigure(0, weight=1)
        left_mem.columnconfigure(0, weight=1)

        mem_left_canvas = tk.Canvas(
            left_mem,
            borderwidth=0,
            highlightthickness=0,
            bg=THEMES[self.current_theme]["card_bg"],
        )
        mem_left_canvas.grid(row=0, column=0, sticky="nsew")

        mem_sy = ttk.Scrollbar(left_mem, orient="vertical")
        mem_sx = ttk.Scrollbar(left_mem, orient="horizontal", command=mem_left_canvas.xview)
        mem_left_canvas.configure(xscrollcommand=mem_sx.set)
        mem_sy.grid(row=0, column=1, sticky="ns")
        mem_sx.grid(row=1, column=0, sticky="ew")

        self.mem_tree = ttk.Treeview(mem_left_canvas, columns=("Nama Aplikasi", "Package"), show="headings", height=13)
        mem_sy.configure(command=self.mem_tree.yview)
        self.mem_tree.configure(yscrollcommand=mem_sy.set)

        self.mem_tree.heading("Nama Aplikasi", text="Nama Aplikasi")
        self.mem_tree.heading("Package", text="Nama Paket Sistem")
        self.mem_tree.column("Nama Aplikasi", width=165, minwidth=60, anchor="w", stretch=True)
        self.mem_tree.column("Package", width=360, minwidth=80, anchor="w", stretch=True)

        mem_left_win = mem_left_canvas.create_window((0, 0), window=self.mem_tree, anchor="nw")

        def _sync_mem_left(_event=None):
            vw = max(mem_left_canvas.winfo_width(), 200)
            vh = max(mem_left_canvas.winfo_height(), 150)
            actual_w = sum(int(self.mem_tree.column(c, "width")) for c in ("Nama Aplikasi", "Package"))
            tw = max(vw + 160, actual_w)
            mem_left_canvas.itemconfig(mem_left_win, width=tw, height=vh)
            mem_left_canvas.configure(scrollregion=(0, 0, tw, vh))

        mem_left_canvas.bind("<Configure>", _sync_mem_left)
        self.mem_tree.bind("<ButtonRelease-1>", lambda e: self.root.after(10, _sync_mem_left))
        self.mem_tree.bind("<Left>", lambda e: mem_left_canvas.xview_scroll(-3, "units"))
        self.mem_tree.bind("<Right>", lambda e: mem_left_canvas.xview_scroll(3, "units"))
        self.mem_tree.bind("<Shift-Button-4>", lambda e: mem_left_canvas.xview_scroll(-3, "units"))
        self.mem_tree.bind("<Shift-Button-5>", lambda e: mem_left_canvas.xview_scroll(3, "units"))
        self.root.after(120, _sync_mem_left)

        self.mem_tree.bind("<<TreeviewSelect>>", lambda e: self.load_memory_details_for_selected())

        # --- PANEL KANAN: Tabel Komponen Memori dengan Horizontal Scrollbar Aktif + Raw Log ---
        right_mem = ttk.Frame(mem_split)
        right_mem.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        right_mem.rowconfigure(0, weight=3)
        right_mem.rowconfigure(1, weight=2)
        right_mem.columnconfigure(0, weight=1)

        bd_wrap = ttk.Frame(right_mem)
        bd_wrap.grid(row=0, column=0, sticky="nsew", pady=(0, 8))
        bd_wrap.grid_propagate(False)
        bd_wrap.rowconfigure(0, weight=1)
        bd_wrap.columnconfigure(0, weight=1)

        bd_canvas = tk.Canvas(
            bd_wrap,
            borderwidth=0,
            highlightthickness=0,
            bg=THEMES[self.current_theme]["card_bg"],
        )
        bd_canvas.grid(row=0, column=0, sticky="nsew")

        bd_sy = ttk.Scrollbar(bd_wrap, orient="vertical")
        bd_sx = ttk.Scrollbar(bd_wrap, orient="horizontal", command=bd_canvas.xview)
        bd_canvas.configure(xscrollcommand=bd_sx.set)
        bd_sy.grid(row=0, column=1, sticky="ns")
        bd_sx.grid(row=1, column=0, sticky="ew")

        self.mem_breakdown_tree = ttk.Treeview(
            bd_canvas,
            columns=("Komponen Memori", "Ukuran", "Penjelasan Pemula"),
            show="headings",
            height=8,
        )
        bd_sy.configure(command=self.mem_breakdown_tree.yview)
        self.mem_breakdown_tree.configure(yscrollcommand=bd_sy.set)

        self.mem_breakdown_tree.heading("Komponen Memori", text="Komponen Memori")
        self.mem_breakdown_tree.heading("Ukuran", text="Ukuran")
        self.mem_breakdown_tree.heading("Penjelasan Pemula", text="Penjelasan Sederhana")
        self.mem_breakdown_tree.column("Komponen Memori", width=190, minwidth=70, anchor="w", stretch=True)
        self.mem_breakdown_tree.column("Ukuran", width=95, minwidth=55, anchor="center", stretch=True)
        self.mem_breakdown_tree.column("Penjelasan Pemula", width=680, minwidth=150, anchor="w", stretch=True)

        bd_win = bd_canvas.create_window((0, 0), window=self.mem_breakdown_tree, anchor="nw")

        def _sync_mem_right(_event=None):
            vw = max(bd_canvas.winfo_width(), 300)
            vh = max(bd_canvas.winfo_height(), 150)
            actual_w = sum(
                int(self.mem_breakdown_tree.column(c, "width"))
                for c in ("Komponen Memori", "Ukuran", "Penjelasan Pemula")
            )
            tw = max(vw + 250, actual_w)
            bd_canvas.itemconfig(bd_win, width=tw, height=vh)
            bd_canvas.configure(scrollregion=(0, 0, tw, vh))

        bd_canvas.bind("<Configure>", _sync_mem_right)
        self.mem_breakdown_tree.bind("<ButtonRelease-1>", lambda e: self.root.after(10, _sync_mem_right))
        self.mem_breakdown_tree.bind("<Left>", lambda e: bd_canvas.xview_scroll(-3, "units"))
        self.mem_breakdown_tree.bind("<Right>", lambda e: bd_canvas.xview_scroll(3, "units"))
        self.mem_breakdown_tree.bind("<Shift-Button-4>", lambda e: bd_canvas.xview_scroll(-3, "units"))
        self.mem_breakdown_tree.bind("<Shift-Button-5>", lambda e: bd_canvas.xview_scroll(3, "units"))
        self.root.after(120, _sync_mem_right)

        raw_card = ttk.LabelFrame(right_mem, text="📄 Raw Log Memori (dumpsys meminfo)", padding=6)
        raw_card.grid(row=1, column=0, sticky="nsew")
        self.raw_mem_box = tk.Text(raw_card, wrap="word", font=("DejaVu Sans Mono", 9), height=5, bd=0, highlightthickness=0)
        self.raw_mem_box.pack(fill="both", expand=True)
        self.raw_mem_box.insert("1.0", "Pilih salah satu aplikasi di tabel kiri untuk menampilkan rincian penggunaan RAM...")
    # =========================================================================
    # HALAMAN 3: GPU & SPESIFIKASI LAYAR
    # =========================================================================
    def _build_gpu_page(self, parent):
        self._add_info_box(
            parent,
            "GPU & Spesifikasi Layar",
            "GPU mengolah seluruh animasi layar dan grafis game. Di bawah ini juga ditampilkan resolusi piksel, ketajaman DPI, dan kecepatan refresh rate layar HP."
        )
        self.gpu_sparkline = AreaSparkline(
            parent, title="GPU Activity", subtitle="",
            line_color="#F87171", fill_color="#4A1E24", unit="%", height=1000
        )
        self.gpu_sparkline.pack(fill="x", pady=(0, 8))

        self._add_properties_card(parent, "🎮 Properties GPU & Layar HP", [
            ("Chip / Renderer GPU:", self.dashboard_gpu),
            ("Frekuensi GPU:", self.dashboard_gpu_freq),
            ("Resolusi Layar:", self.dashboard_resolution),
            ("Kerapatan Piksel (DPI):", self.dashboard_density),
            ("Refresh Rate Layar:", self.dashboard_refresh_rate),
            ("Kondisi & Orientasi Layar:", self.live_screen_state),
        ])

    # =========================================================================
    # HALAMAN 4: STORAGE / DRIVE & FILE MANAGER INTERAKTIF
    # =========================================================================
    # =========================================================================
    # HALAMAN 4: STORAGE / DRIVE & FILE MANAGER INTERAKTIF
    # =========================================================================
    def _build_storage_page(self, parent):
        self._add_info_box(
            parent,
            "Storage / Drive & File Manager HP",
            "Memantau kapasitas ruang penyimpanan internal HP dan mengelola file/folder (/sdcard). Anda bisa menghapus file besar, memindahkan file ke laptop, atau membersihkan cache sampah."
        )
        self.drive_sparkline = AreaSparkline(
            parent, title="Storage Usage", subtitle="",
            line_color="#FB923C", fill_color="#4A3219", unit="%", height=400
        )
        self.drive_sparkline.pack(fill="x", pady=(0, 10))

        self._add_properties_card(parent, "💿 Properties Penyimpanan Internal", [
            ("Kapasitas Terpakai / Sisa:", self.dashboard_storage),
            ("Tipe Penyimpanan:", self.dashboard_storage_fs),
        ])

        # Kartu Kontrol File Manager HP (Grid 4 Kolom Simetris)
        fm_ctrl = ttk.LabelFrame(parent, text="📁 Navigasi & Kontrol File Manager HP", padding=12)
        fm_ctrl.pack(fill="x", pady=(4, 10))
        for c in range(4):
            fm_ctrl.columnconfigure(c, weight=1, uniform="fm_btn_col")

        # Baris 0: Path + Tombol Muat Folder
        path_wrap = ttk.Frame(fm_ctrl)
        path_wrap.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 8))
        ttk.Label(path_wrap, text="Folder HP:", font=("DejaVu Sans", 10, "bold"), style="Card.TLabel").pack(side="left")
        path_entry = ttk.Entry(path_wrap, textvariable=self.current_android_path, font=("DejaVu Sans", 11))
        path_entry.pack(side="left", fill="x", expand=True, padx=(8, 8), ipady=4)
        path_entry.bind("<Return>", lambda _e: self.load_android_files())
        ttk.Button(path_wrap, text="🔄 Muat Folder", style="Action.TButton", command=self.load_android_files).pack(side="left")

        # Baris 1: Navigasi & Tarik Multi-Item (4 Kolom Simetris)
        row1_btns = [
            (0, "📂 Buka Folder Terpilih", "Action.TButton", self.open_selected_android_folder),
            (1, "⬆️ Naik Tingkat", "Action.TButton", self.navigate_up_android_dir),
            (2, "📦 Tarik Beberapa File Terpilih", "Success.TButton", self.pull_selected_android_items),
            (3, "🗂️ Tarik Isi Folder", "Action.TButton", self.pull_selected_folders_content),
        ]
        for c_idx, txt, st, cmd in row1_btns:
            ttk.Button(fm_ctrl, text=txt, style=st, command=cmd).grid(
                row=1,
                column=c_idx,
                sticky="ew",
                padx=(0 if c_idx == 0 else 6, 0),
                pady=(0, 8),
            )

        # Baris 2: Transfer Single File & Backup (4 Kolom Simetris)
        row2_btns = [
            (0, "📤 Kirim File ke HP", "Primary.TButton", self.push_file),
            (1, "📥 Tarik 1 File", "Success.TButton", self.pull_selected_android_file),
            (2, "💾 Backup User Data", "Primary.TButton", self.pull_all_user_data),
            (3, "🗄️ Backup Perangkat", "Action.TButton", self.pull_all_device_data_including_built_in),
        ]
        for c_idx, txt, st, cmd in row2_btns:
            ttk.Button(fm_ctrl, text=txt, style=st, command=cmd).grid(
                row=2,
                column=c_idx,
                sticky="ew",
                padx=(0 if c_idx == 0 else 6, 0),
                pady=(0, 8),
            )

        # Baris 3: Hapus & Bersihkan Cache (2 Kolom Besar Simetris)
        ttk.Button(
            fm_ctrl, text="🗑️ Hapus File Terpilih", style="Danger.TButton", command=self.delete_selected_android_file
        ).grid(row=3, column=0, columnspan=2, sticky="ew", padx=(0, 3))

        ttk.Button(
            fm_ctrl, text="🧹 Bersihkan Sampah Cache", style="Action.TButton", command=self.clean_system_cache
        ).grid(row=3, column=2, columnspan=2, sticky="ew", padx=(3, 0))

        fm_box = ttk.Frame(parent)
        fm_box.pack(fill="both", expand=True, pady=4)
        self.fm_tree = ttk.Treeview(
            fm_box,
            columns=("Tipe", "Nama File / Folder", "Ukuran", "Modifikasi", "Hak Akses"),
            show="headings",
            selectmode="extended",
            height=14,
        )
        for col, w in [("Tipe", 120), ("Nama File / Folder", 320), ("Ukuran", 95), ("Modifikasi", 155), ("Hak Akses", 110)]:
            self.fm_tree.heading(col, text=col)
            self.fm_tree.column(col, width=w, anchor="w" if col == "Nama File / Folder" else "center")
        self.fm_tree.bind("<Double-1>", self.on_fm_double_click)
        self.fm_tree.bind("<ButtonPress-1>", self._on_fm_press_start)
        self.fm_tree.bind("<B1-Motion>", self._on_fm_drag_select)
        self.fm_tree.bind("<ButtonRelease-1>", self._on_fm_press_end)
        self.fm_tree.pack(side="left", fill="both", expand=True)
        fm_scroll = ttk.Scrollbar(fm_box, orient="vertical", command=self.fm_tree.yview)
        self.fm_tree.configure(yscrollcommand=fm_scroll.set)
        fm_scroll.pack(side="right", fill="y")
        
    def open_selected_android_folder(self):
        sel = self.fm_tree.selection()
        if not sel:
            messagebox.showinfo("Pilih Folder", "Pilih salah satu folder terlebih dahulu.", parent=self.root)
            return
        ftype, name = self.fm_tree.item(sel[0])["values"][:2]
        if "Folder" in str(ftype):
            curr = self.current_android_path.get().rstrip("/") or "/sdcard"
            self.current_android_path.set(f"{curr}/{name}" if curr != "/" else f"/{name}")
            self.load_android_files()
        else:
            messagebox.showinfo("Bukan Folder", f"'{name}' bukan folder.", parent=self.root)

    def navigate_up_android_dir(self):
        curr = self.current_android_path.get().strip().rstrip("/") or "/sdcard"
        if curr in ("", "/", "/sdcard"):
            self.current_android_path.set("/sdcard")
        else:
            parent_dir = os.path.dirname(curr)
            self.current_android_path.set(parent_dir if parent_dir else "/sdcard")
        self.load_android_files()
        
    # =========================================================================
    # HALAMAN 5: INTERNET & JARINGAN (DATA SELULER / WI-FI / OPERATOR / IP / PING)
    # =========================================================================
    def _build_network_page(self, parent):
        self._add_info_box(
            parent,
            "Monitor Internet, Operator Seluler, Wi-Fi & Uji Kecepatan Ping",
            "Mendeteksi jenis internet yang aktif (Paket Data Seluler maupun Wi-Fi), nama operator SIM/SSID, kekuatan sinyal, IP lokal, DNS, serta grafik kecepatan Download & Upload secara real-time."
        )

        net_ctrl = ttk.LabelFrame(parent, text="⚡ Kontrol Koneksi & Uji Kecepatan Jaringan", padding=12)
        net_ctrl.pack(fill="x", pady=(0, 10))
        for c in range(3):
            net_ctrl.columnconfigure(c, weight=1, uniform="net_btn_col")

        ttk.Button(
            net_ctrl,
            text="📶 Nyalakan / Matikan Wi-Fi",
            style="Action.TButton",
            command=self.toggle_wifi_connection,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ttk.Button(
            net_ctrl,
            text="📡 Nyalakan / Matikan Paket Data",
            style="Action.TButton",
            command=self.toggle_data_connection,
        ).grid(row=0, column=1, sticky="ew", padx=4)

        ttk.Button(
            net_ctrl,
            text="🚀 Tes Ping Internet (8.8.8.8)",
            style="Primary.TButton",
            command=self.run_ping_test,
        ).grid(row=0, column=2, sticky="ew", padx=(8, 0))

        graphs_row = ttk.Frame(parent)
        graphs_row.pack(fill="x", pady=6)
        self.net_dl_sparkline = AreaSparkline(
            graphs_row, title="Download Speed", subtitle="",
            line_color="#22D3EE", fill_color="#193E46", unit="KB/s", height=800
        )
        self.net_dl_sparkline.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.net_ul_sparkline = AreaSparkline(
            graphs_row, title="Upload Speed", subtitle="",
            line_color="#38BDF8", fill_color="#172554", unit="KB/s", height=800
        )
        self.net_ul_sparkline.pack(side="right", fill="x", expand=True, padx=(6, 0))

        self._add_properties_card(parent, "🌐 Detail Koneksi Internet & Jaringan HP", [
            ("Jenis Koneksi Aktif:", self.net_conn_type),
            ("Operator SIM / Nama Wi-Fi:", self.net_operator_ssid),
            ("Jenis Jaringan Seluler:", self.net_gen),
            ("Kekuatan Sinyal:", self.net_signal),
            ("Kecepatan Download:", self.net_speed_dl),
            ("Kecepatan Upload:", self.net_speed_ul),
            ("Uji Latensi (Ping):", self.net_ping_result),
            ("Alamat IP Lokal HP:", self.net_local_ip),
            ("Server DNS Aktif:", self.net_dns),
            ("Total Data Sesi Ini:", self.net_total_quota),
        ])

    # =========================================================================
    # HALAMAN 6: BATTERY, MODE HEMAT DAYA, KECERAHAN & KONTROL DAYA HP
    # =========================================================================
    def _build_battery_page(self, parent):
        self._add_info_box(
            parent,
            "Battery, Mode Hemat Daya & Kontrol Daya HP",
            "Memantau kesehatan baterai, kapasitas mAh, arus pengisian/pengurasan, dan suhu perangkat. Anda dapat langsung mengaktifkan Mode Hemat Daya, meredupkan layar, mengunci, merestart, atau mematikan HP."
        )
        self.bat_sparkline = AreaSparkline(
            parent, title="Battery Level", subtitle="",
            line_color="#4ADE80", fill_color="#1B4332", unit="%", height=700
        )
        self.bat_sparkline.pack(fill="x", pady=(0, 8))

        ctrl_box = ttk.LabelFrame(parent, text="⚡ Kontrol Hemat Daya, Layar & Tombol Daya HP", padding=12)
        ctrl_box.pack(fill="x", pady=8)

        btn_grid = ttk.Frame(ctrl_box)
        btn_grid.pack(fill="x")
        for col_idx in range(4):
            btn_grid.columnconfigure(col_idx, weight=1, uniform="bat_btn_col")

        bat_buttons = [
            # Baris 1: Penghematan Daya & Kecerahan Layar
            (0, 0, "🔋 Mode Hemat Daya ON", "Success.TButton", lambda: self.toggle_power_saver(True)),
            (0, 1, "⚡ Mode Hemat Daya OFF", "Action.TButton", lambda: self.toggle_power_saver(False)),
            (0, 2, "🔅 Redupkan Layar (Hemat)", "Action.TButton", lambda: self.change_brightness(35)),
            (0, 3, "🔆 Layar Terang Normal", "Primary.TButton", lambda: self.change_brightness(160)),
            # Baris 2: Kontrol Layar & Daya Perangkat
            (1, 0, "🔒 Kunci Layar HP", "Action.TButton", self.lock_screen),
            (1, 1, "💡 Bangunkan Layar", "Primary.TButton", self.wake_screen),
            (1, 2, "🔄 Restart HP", "Danger.TButton", lambda: self.power_device_action("reboot")),
            (1, 3, "🛑 Matikan HP (Shutdown)", "Danger.TButton", lambda: self.power_device_action("shutdown")),
        ]

        for r_idx, c_idx, text, btn_style, cmd in bat_buttons:
            ttk.Button(btn_grid, text=text, style=btn_style, command=cmd).grid(
                row=r_idx,
                column=c_idx,
                sticky="ew",
                padx=(0 if c_idx == 0 else 6, 0),
                pady=(0 if r_idx == 0 else 8, 0),
            )

        guard_row = ttk.Frame(ctrl_box)
        guard_row.pack(fill="x", pady=(10, 0))
        ttk.Checkbutton(
            guard_row,
            text="🔔 Aktifkan Peringatan Otomatis jika Suhu Baterai > 42.0°C (Thermal Guard)",
            variable=self.overheat_alert_enabled,
        ).pack(side="left")

        self._add_properties_card(parent, "🔋 Rincian Kesehatan Baterai & Termal", [
            ("Persentase Baterai:", self.dashboard_battery_level),
            ("Kapasitas Tersisa (mAh):", self.dashboard_battery_cap),
            ("Mode Hemat Daya:", self.dashboard_power_saver),
            ("Status Pengisian:", self.dashboard_battery_status),
            ("Kesehatan Baterai:", self.dashboard_battery_health),
            ("Tegangan Baterai:", self.dashboard_battery_volt),
            ("Arus Listrik Saat Ini:", self.dashboard_battery_curr),
            ("Suhu Baterai:", self.dashboard_battery_temp),
            ("Suhu Prosesor (SoC):", self.dashboard_soc_temp),
        ])

    # =========================================================================
    # HALAMAN 7: APPS & KONTROL (DENGAN KOTAK PENCARIAN CEPAT)
    # =========================================================================
    def _build_apps_page(self, parent):
        self._add_info_box(
            parent,
            "Apps & Kontrol Aplikasi Pengguna",
            "Cari aplikasi dengan cepat dan kelola aktivitasnya:\n"
            "• Hapus Sampah (Cache): Aman, hanya membuang file sementara tanpa menghapus login/akun.\n"
            "• Hapus Data Total: Mengembalikan aplikasi seperti baru diinstal.\n"
            "• Tidurkan (Hibernasi) / Paksa Berhenti: Menghentikan aplikasi yang berjalan diam-diam di latar belakang."
        )

        # Baris Pencarian yang Melebar Penuh
        search_row = ttk.Frame(parent)
        search_row.pack(fill="x", pady=(0, 10))
        ttk.Label(search_row, text="🔍 Cari Aplikasi:", font=("DejaVu Sans", 10, "bold")).pack(side="left")
        search_entry = ttk.Entry(search_row, textvariable=self.app_search_var, font=("DejaVu Sans", 11))
        search_entry.pack(side="left", fill="x", expand=True, padx=10, ipady=4)
        search_entry.bind("<KeyRelease>", lambda e: self.filter_apps_table())
        ttk.Button(
            search_row, text="🔄 Muat Ulang Daftar", style="Primary.TButton", command=self.load_packages
        ).pack(side="right")

        # Panel Grid 4 Kolom untuk Seluruh Tombol Aksi
        ctrl_card = ttk.LabelFrame(parent, text="⚡ Kontrol Aplikasi Terpilih", padding=12)
        ctrl_card.pack(fill="x", pady=(0, 10))

        for col_idx in range(4):
            ctrl_card.columnconfigure(col_idx, weight=1, uniform="app_btn_col")

        buttons_grid = [
            # (Baris, Kolom, Teks Tombol, Style Warna, Command)
            (0, 0, "📦 Detail Paket", "Action.TButton", self.inspect_selected_package),
            (0, 1, "😴 Tidurkan (Hibernasi)", "Action.TButton", lambda: self.toggle_selected_app_hibernation(True)),
            (0, 2, "☀️ Bangunkan Aplikasi", "Success.TButton", lambda: self.toggle_selected_app_hibernation(False)),
            (0, 3, "🛑 Paksa Berhenti", "Danger.TButton", self.force_stop_selected),
            (1, 0, "🧹 Hapus Sampah (Cache)", "Action.TButton", self.clear_cache_selected),
            (1, 1, "🗑️ Hapus Data Total", "Danger.TButton", self.clear_app_data_selected),
            (1, 2, "📲 Instal APK Baru", "Primary.TButton", self.install_apk),
        ]

        for r_idx, c_idx, text, btn_style, cmd in buttons_grid:
            ttk.Button(ctrl_card, text=text, style=btn_style, command=cmd).grid(
                row=r_idx,
                column=c_idx,
                sticky="ew",
                padx=(0 if c_idx == 0 else 6, 0),
                pady=(0 if r_idx == 0 else 8, 0),
            )

        self.app_tree = ttk.Treeview(
            parent,
            columns=("Nama Aplikasi", "Package Name", "Status Latar Belakang"),
            show="headings",
            selectmode="extended",
            height=18,
        )
        self.app_tree.heading("Nama Aplikasi", text="Nama Aplikasi")
        self.app_tree.heading("Package Name", text="Nama Paket Sistem")
        self.app_tree.heading("Status Latar Belakang", text="Status Latar Belakang")
        self.app_tree.column("Nama Aplikasi", width=240)
        self.app_tree.column("Package Name", width=360)
        self.app_tree.column("Status Latar Belakang", width=230)
        self.app_tree.pack(fill="both", expand=True, pady=6)

    # =========================================================================
    # HALAMAN 8: PROCESSES (PM RT + PENCARIAN + RENICE + KILL)
    # =========================================================================
    def _build_process_page(self, parent):
        self._add_info_box(
            parent,
            "Processes (PM RT Real-Time)",
            "Memantau seluruh proses aktif di kernel Linux HP. Gunakan kotak pencarian untuk menemukan proses tertentu dan hentikan proses yang memberatkan HP."
        )
        # Baris Pencarian Proses yang Melebar Penuh
        search_row = ttk.Frame(parent)
        search_row.pack(fill="x", pady=(0, 10))
        ttk.Label(search_row, text="🔍 Filter Proses:", font=("DejaVu Sans", 10, "bold")).pack(side="left")
        p_entry = ttk.Entry(search_row, textvariable=self.proc_search_var, font=("DejaVu Sans", 11))
        p_entry.pack(side="left", fill="x", expand=True, padx=(10, 0), ipady=4)
        p_entry.bind("<KeyRelease>", lambda e: self._smart_update_proc_tree(self.last_raw_processes))

        # Kartu Kontrol Proses (Grid 3 Kolom Simetris Penuh)
        proc_ctrl = ttk.LabelFrame(parent, text="⚡ Kontrol Proses Aktif", padding=12)
        proc_ctrl.pack(fill="x", pady=(0, 10))
        for c in range(3):
            proc_ctrl.columnconfigure(c, weight=1, uniform="proc_btn_col")

        ttk.Button(
            proc_ctrl,
            text="🔄 Refresh Proses",
            style="Primary.TButton",
            command=self.load_processes,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ttk.Button(
            proc_ctrl,
            text="⚙️ Ubah Prioritas (Renice)",
            style="Action.TButton",
            command=self.change_process_priority,
        ).grid(row=0, column=1, sticky="ew", padx=4)

        ttk.Button(
            proc_ctrl,
            text="🛑 End Process (Kill)",
            style="Danger.TButton",
            command=self.kill_selected_process,
        ).grid(row=0, column=2, sticky="ew", padx=(8, 0))

        tree_frame = ttk.Frame(parent)
        tree_frame.pack(fill="both", expand=True, pady=6)
        tree_frame.grid_propagate(False)  # Kunci bingkai agar tidak melampaui lebar jendela!
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)

        cols = (
            "PID", "USER", "STATUS", "PR", "NI",
            "VIRT", "RES", "SHR", "CPU (%)", "MEM (%)",
            "TIME+", "Nama Aplikasi", "Perintah Asli"
        )
        col_widths = {
            "PID": 75,
            "USER": 120,
            "STATUS": 195,
            "PR": 60,
            "NI": 60,
            "VIRT": 85,
            "RES": 85,
            "SHR": 85,
            "CPU (%)": 95,
            "MEM (%)": 95,
            "TIME+": 100,
            "Nama Aplikasi": 240,
            "Perintah Asli": 750,
        }

        h_canvas = tk.Canvas(
            tree_frame,
            borderwidth=0,
            highlightthickness=0,
            bg=THEMES[self.current_theme]["card_bg"],
        )
        h_canvas.grid(row=0, column=0, sticky="nsew")

        p_scroll_y = ttk.Scrollbar(tree_frame, orient="vertical")
        p_scroll_x = ttk.Scrollbar(tree_frame, orient="horizontal", command=h_canvas.xview)
        h_canvas.configure(xscrollcommand=p_scroll_x.set)

        p_scroll_y.grid(row=0, column=1, sticky="ns")
        p_scroll_x.grid(row=1, column=0, sticky="ew")

        self.proc_tree = ttk.Treeview(h_canvas, columns=cols, show="headings", height=16)
        p_scroll_y.configure(command=self.proc_tree.yview)
        self.proc_tree.configure(yscrollcommand=p_scroll_y.set)

        for c in cols:
            self.proc_tree.heading(c, text=c)
            is_left = c in ("USER", "STATUS", "Nama Aplikasi", "Perintah Asli")
            self.proc_tree.column(
                c,
                width=col_widths[c],
                minwidth=50,
                stretch=True,  # Semua kolom tetap stretch=True & bebas ditarik dengan mouse
                anchor="w" if is_left else "center",
            )

        tree_win = h_canvas.create_window((0, 0), window=self.proc_tree, anchor="nw")

        def _sync_proc_viewport(_event=None):
            view_w = max(h_canvas.winfo_width(), 400)
            view_h = max(h_canvas.winfo_height(), 200)
            # Hitung total lebar aktual seluruh kolom saat ini (termasuk setelah ditarik user)
            actual_cols_w = sum(int(self.proc_tree.column(col, "width")) for col in cols)
            target_w = max(view_w + 350, actual_cols_w)
            h_canvas.itemconfig(tree_win, width=target_w, height=view_h)
            h_canvas.configure(scrollregion=(0, 0, target_w, view_h))

        h_canvas.bind("<Configure>", _sync_proc_viewport)
        self.proc_tree.bind("<ButtonRelease-1>", lambda e: self.root.after(10, _sync_proc_viewport))
        self.root.after(120, _sync_proc_viewport)

        # Scroll horizontal pakai Panah Kiri/Kanan atau Shift + Scroll Mouse
        self.proc_tree.bind("<Left>", lambda e: h_canvas.xview_scroll(-3, "units"))
        self.proc_tree.bind("<Right>", lambda e: h_canvas.xview_scroll(3, "units"))
        self.proc_tree.bind("<Shift-Button-4>", lambda e: h_canvas.xview_scroll(-3, "units"))
        self.proc_tree.bind("<Shift-Button-5>", lambda e: h_canvas.xview_scroll(3, "units"))
        self.proc_tree.bind("<Shift-MouseWheel>", lambda e: h_canvas.xview_scroll(int(-1 * (e.delta / 120)), "units"))
        
    # =========================================================================
    # HALAMAN 9: INTERAKSI 2 ARAH, SCREENSHOT, RECORD & CLIPBOARD
    # =========================================================================
    def _build_interact_page(self, parent):
        self._add_info_box(
            parent,
            "Interaksi 2 Arah, Screenshot, Rekam Layar & Clipboard",
            "Ambil screenshot/video layar HP ke laptop, kirim teks jarak jauh, tarik clipboard HP, pantau sentuhan layar, atau pasang timer kunci otomatis."
        )

        # Card 1: Screenshot & Rekam Layar (Grid 3 Kolom Simetris)
        media_box = ttk.LabelFrame(parent, text="📸 Screenshot & Rekam Layar ke Laptop", padding=16)
        media_box.pack(fill="x", pady=12)
        for c in range(3):
            media_box.columnconfigure(c, weight=1, uniform="media_col")

        ttk.Button(
            media_box, text="📸 Ambil Screenshot", style="Primary.TButton", command=self.capture_instant_screenshot
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.btn_record_screen = ttk.Button(
            media_box, text="🎥 Mulai Rekam Layar (MP4)", style="Danger.TButton", command=self.toggle_screen_recording
        )
        self.btn_record_screen.grid(row=0, column=1, sticky="ew", padx=4)

        ttk.Button(
            media_box, text="📂 Buka Folder Hasil", style="Action.TButton", command=self.open_capture_folder
        ).grid(row=0, column=2, sticky="ew", padx=(8, 0))

        # Card 2: Clipboard & Kirim Teks (Grid Langsung di Dalam LabelFrame agar Background Menyatu)
        clip_box = ttk.LabelFrame(parent, text="📋 Kirim Teks Cepat", padding=16)
        clip_box.pack(fill="x", pady=12)
        clip_box.columnconfigure(1, weight=1)

        ttk.Label(clip_box, text="Teks ke HP:", font=("DejaVu Sans", 10, "bold"), style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 10)
        )
        ttk.Entry(clip_box, textvariable=self.remote_text_input, font=("DejaVu Sans", 11)).grid(
            row=0, column=1, sticky="ew", padx=(0, 10), ipady=5
        )
        ttk.Button(
            clip_box, text="⌨️ Ketik di HP", style="Primary.TButton", command=self.send_remote_keyboard_text
        ).grid(row=0, column=2, sticky="ew", padx=(0, 8))
        ttk.Label(clip_box, textvariable=self.clipboard_preview, font=("DejaVu Sans", 10), style="Card.TLabel").grid(
            row=1, column=1, columnspan=3, sticky="w", pady=(12, 0)
        )

        # Card 3: Sensor & Sentuhan Layar HP
        hp_box = ttk.LabelFrame(parent, text="📱 Sensor & Sentuhan Layar HP", padding=16)
        hp_box.pack(fill="x", pady=12)
        hp_box.columnconfigure(1, weight=1)

        for idx, (lbl, var) in enumerate([
            ("Status Layar:", self.live_screen_state),
            ("Orientasi:", self.live_orientation),
            ("Aplikasi Aktif:", self.live_foreground_app),
            ("Log Sentuhan:", self.live_touch_event),
        ]):
            ttk.Label(hp_box, text=lbl, font=("DejaVu Sans", 10, "bold"), style="Card.TLabel").grid(
                row=idx, column=0, sticky="w", pady=4, padx=(0, 16)
            )
            ttk.Label(hp_box, textvariable=var, font=("DejaVu Sans", 10), style="Card.TLabel").grid(
                row=idx, column=1, sticky="ew", pady=4
            )

        self.btn_touch_stream = ttk.Button(
            hp_box, text="▶️ Mulai Tangkap Sentuhan HP", style="Success.TButton", command=self.toggle_touch_sensor_stream
        )
        self.btn_touch_stream.grid(row=4, column=0, columnspan=2, sticky="w", pady=(12, 0))

        # Card 4: Mirroring, Navigasi & Timer Sesi (Grid 5 Kolom Simetris)
        pc_box = ttk.LabelFrame(parent, text="💻 Mirroring, Navigasi & Timer Sesi", padding=16)
        pc_box.pack(fill="x", pady=12)
        for c in range(5):
            pc_box.columnconfigure(c, weight=1, uniform="pc_nav_col")

        nav_btns = [
            (0, "🖥️ Mirroring (scrcpy)", "Primary.TButton", self.start_mirroring),
            (1, "🌑 Mirroring (Layar Mati)", "Action.TButton", self.start_mirroring_screen_off),
            (2, "◀️ Back", "Action.TButton", lambda: self.send_remote_key(4, "Back")),
            (3, "🏠 Home", "Action.TButton", lambda: self.send_remote_key(3, "Home")),
            (4, "⬆️ Swipe Atas", "Action.TButton", lambda: self.send_remote_swipe("UP")),
        ]
        for c_idx, txt, st, cmd in nav_btns:
            ttk.Button(pc_box, text=txt, style=st, command=cmd).grid(
                row=0,
                column=c_idx,
                sticky="ew",
                padx=(0 if c_idx == 0 else 6, 0),
                pady=(0, 14),
            )

        ttk.Label(pc_box, text="Timer Sesi (menit):", font=("DejaVu Sans", 10, "bold"), style="Card.TLabel").grid(
            row=1, column=0, sticky="w"
        )
        ttk.Entry(pc_box, textvariable=self.minutes, font=("DejaVu Sans", 11), justify="center").grid(
            row=1, column=1, sticky="ew", padx=(0, 8), ipady=5
        )
        ttk.Button(
            pc_box, text="⏱️ Mulai Timer", style="Success.TButton", command=self.start_timer
        ).grid(row=1, column=2, sticky="ew", padx=(0, 8))
        ttk.Button(
            pc_box, text="⏹️ Stop Timer", style="Danger.TButton", command=self.stop_timer
        ).grid(row=1, column=3, sticky="ew", padx=(0, 12))
        self.timer_label = ttk.Label(pc_box, text="00:00", font=("DejaVu Sans", 16, "bold"), style="Card.TLabel", anchor="center")
        self.timer_label.grid(row=1, column=4, sticky="ew")

    # =========================================================================
    # HALAMAN 10: LOGCAT & SHELL AUTOMATION
    # =========================================================================
    def _build_logcat_shell_page(self, parent):
        self._add_info_box(
            parent,
            "Logcat & Shell Automation",
            "Pantau log sistem Android secara langsung atau jalankan perintah shell dan perawatan sistem cepat."
        )

        # --- KARTU 1: LIVE LOGCAT ---
        log_card = ttk.LabelFrame(parent, text="📜 Live Logcat Sistem Android", padding=12)
        log_card.pack(fill="both", expand=True, pady=(0, 12))
        log_card.columnconfigure(1, weight=1)
        log_card.rowconfigure(1, weight=1)

        ttk.Label(
            log_card, text="🔍 Filter Log:", font=("DejaVu Sans", 10, "bold"), style="Card.TLabel"
        ).grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 10))

        self.logcat_filter_var = tk.StringVar()
        ttk.Entry(log_card, textvariable=self.logcat_filter_var, font=("DejaVu Sans", 11)).grid(
            row=0, column=1, sticky="ew", padx=(0, 10), pady=(0, 10), ipady=4
        )

        self.btn_logcat_toggle = ttk.Button(
            log_card, text="▶️ Mulai Logcat", style="Primary.TButton", command=self.toggle_logcat_stream
        )
        self.btn_logcat_toggle.grid(row=0, column=2, sticky="ew", padx=(0, 6), pady=(0, 10))

        ttk.Button(
            log_card, text="🧹 Bersihkan", style="Action.TButton", command=self.clear_logcat_box
        ).grid(row=0, column=3, sticky="ew", padx=(0, 6), pady=(0, 10))

        ttk.Button(
            log_card, text="💾 Simpan Log", style="Success.TButton", command=self.export_logcat_to_file
        ).grid(row=0, column=4, sticky="ew", pady=(0, 10))

        log_wrap = ttk.Frame(log_card)
        log_wrap.grid(row=1, column=0, columnspan=5, sticky="nsew")
        log_wrap.rowconfigure(0, weight=1)
        log_wrap.columnconfigure(0, weight=1)

        self.logcat_text = tk.Text(log_wrap, wrap="none", font=("DejaVu Sans Mono", 9), height=14, bd=0, highlightthickness=0)
        self.logcat_text.grid(row=0, column=0, sticky="nsew")

        log_sy = ttk.Scrollbar(log_wrap, orient="vertical", command=self.logcat_text.yview)
        log_sx = ttk.Scrollbar(log_wrap, orient="horizontal", command=self.logcat_text.xview)
        self.logcat_text.configure(yscrollcommand=log_sy.set, xscrollcommand=log_sx.set)
        log_sy.grid(row=0, column=1, sticky="ns")
        log_sx.grid(row=1, column=0, sticky="ew")

        # --- KARTU 2: SHELL AUTOMATION & PERINTAH KUSTOM ---
        shell_card = ttk.LabelFrame(parent, text="💻 Shell Automation & Perintah ADB Kustom", padding=12)
        shell_card.pack(fill="both", expand=True)
        shell_card.columnconfigure(1, weight=1)
        shell_card.rowconfigure(2, weight=1)

        # Baris 1: Tombol Perawatan Cepat Simetris Penuh
        quick_row = ttk.Frame(shell_card)
        quick_row.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 10))
        quick_row.columnconfigure(0, weight=1, uniform="shell_q_col")
        quick_row.columnconfigure(1, weight=1, uniform="shell_q_col")

        ttk.Button(
            quick_row,
            text="🧹 Trim Cache Sistem (512M)",
            style="Action.TButton",
            command=lambda: self.run_shell_macro([["pm", "trim-caches", "512M"]], "Trim Cache"),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6))

        ttk.Button(
            quick_row,
            text="🌐 Cek Alamat IP Perangkat",
            style="Action.TButton",
            command=lambda: self.run_shell_macro([["ip", "-brief", "addr"]], "Cek IP"),
        ).grid(row=0, column=1, sticky="ew", padx=(6, 0))

        # Baris 2: Input Perintah Shell Kustom Melebar Penuh
        ttk.Label(
            shell_card, text="adb shell", font=("DejaVu Sans Mono", 10, "bold"), style="Card.TLabel"
        ).grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(0, 10))

        self.custom_cmd_var = tk.StringVar()
        cmd_entry = ttk.Entry(shell_card, textvariable=self.custom_cmd_var, font=("DejaVu Sans Mono", 10))
        cmd_entry.grid(row=1, column=1, sticky="ew", padx=(0, 8), pady=(0, 10), ipady=4)
        cmd_entry.bind("<Return>", lambda e: self.run_custom_shell_input())

        ttk.Button(
            shell_card, text="▶️ Jalankan Perintah", style="Primary.TButton", command=self.run_custom_shell_input
        ).grid(row=1, column=2, sticky="ew", pady=(0, 10))

        # Baris 3: Output Terminal Shell
        self.macro_output_box = tk.Text(
            shell_card, wrap="word", font=("DejaVu Sans Mono", 9), height=10, bd=0, highlightthickness=0
        )
        self.macro_output_box.grid(row=2, column=0, columnspan=3, sticky="nsew")

    # =========================================================================
    # LOOP TELEMETRI BERKALA (MENGAMBIL SELURUH RAW DATA & MENGOLAHNYA)
    # =========================================================================
    def refresh_telemetry_loop(self):
        # Cek perubahan status koneksi USB/ADB setiap siklus
        self.refresh_devices(silent=True)

        device_id = self.device.get().strip()
        if device_id and not self.is_polling:
            self.is_polling = True
            threading.Thread(target=self._poll_all_telemetry, args=(device_id,), daemon=True).start()
        self.root.after(1000, self.refresh_telemetry_loop)

    def _poll_all_telemetry(self, device_id):
        try:
            # 1. Ambil spesifikasi statis 1x saja saat perangkat terhubung
            if self.static_specs_loaded_for != device_id:
                hw_static = self.os_handler.get_static_hardware_specs(device_id)
                self.static_specs_loaded_for = device_id
                self.root.after(0, lambda s=hw_static, d_id=device_id: [
                    self.dashboard_model.set(s["brand_model"]),
                    self.dashboard_chipset.set(s["chipset"]),
                    self.dashboard_abi.set(s["abi"]),
                    self.dashboard_cores.set(s["cpu_cores"]),
                    self.dashboard_android.set(s["android_ver"]),
                    self.dashboard_sec_patch.set(s["security_patch"]),
                    self.dashboard_kernel.set(s["kernel"]),
                    self.dashboard_gpu.set(s["renderer"]),
                    self.dashboard_resolution.set(s["resolution"]),
                    self.dashboard_density.set(s["density"]),
                    self.dashboard_refresh_rate.set(s["refresh_rate"]),
                    self.dashboard_storage_fs.set(s["fs_type"]),
                    self.doc_device_context.set(
                        f"Target Perangkat: {s['brand_model']} ({d_id})"
                    ) if not self.diagnosis_executed else None,
                ])

            # 2. Ambil seluruh data dinamis dalam 1x panggilan ADB
            on_proc_page = (getattr(self, "active_page", "") == "PM RT (Proses & CPU)")
            on_net_page = (getattr(self, "active_page", "") == "Monitor Jaringan")
            fetch_net = on_net_page or (self.net_conn_type.get() == "Memeriksa...")
            snap = self.os_handler.get_realtime_fast_snapshot(
                device_id, include_processes=on_proc_page, include_network=fetch_net
            )

            ios_devs = detect_ios_devices()

            # 3. Parsing Status Layar, Mode Hemat Daya & Timeout Layar (PWR)
            screen_state = "Menyala (Aktif)"
            power_saver_str = "Nonaktif"
            is_low_pwr = False
            timeout_ms_val = 60000
            for line in snap.get("PWR", "").splitlines():
                s_line = line.strip()
                if ("mWakefulness=" in s_line and ("Asleep" in s_line or "Dormant" in s_line)) or "state=OFF" in s_line:
                    screen_state = "Mati / Terkunci"
                elif s_line.startswith("LOWPWR="):
                    is_low_pwr = (s_line.split("=", 1)[1].strip() == "1")
                    power_saver_str = "Aktif (Mode Hemat Daya)" if is_low_pwr else "Nonaktif"
                elif s_line.startswith("SCREEN_OFF_TIMEOUT="):
                    t_raw = s_line.split("=", 1)[1].strip()
                    if t_raw.isdigit():
                        timeout_ms_val = int(t_raw)

            # 4. Parsing CPU Real-Time (/proc/stat)
            cpu_pct = 0.0
            diff_tot = 0
            stat_line = snap.get("STAT", "")
            if stat_line.startswith("cpu "):
                nums = [int(x) for x in stat_line.split()[1:8]]
                idle = nums[3] + nums[4]
                total = sum(nums)
                diff_tot = total - self.prev_cpu_total
                diff_idle = idle - self.prev_cpu_idle
                if self.prev_cpu_total > 0 and diff_tot > 0:
                    cpu_pct = max(0.0, min(100.0, (1.0 - (diff_idle / diff_tot)) * 100.0))
                self.prev_cpu_total, self.prev_cpu_idle = total, idle

            # 5. Parsing RAM & Swap (/proc/meminfo)
            mem_map = {}
            for line in snap.get("MEM", "").splitlines():
                p = line.split()
                if len(p) >= 2 and p[1].isdigit():
                    mem_map[p[0].rstrip(":")] = int(p[1])
            tot_kb = mem_map.get("MemTotal", 0)
            avail_kb = mem_map.get("MemAvailable", mem_map.get("MemFree", 0))
            cached_kb = mem_map.get("Cached", 0)
            used_kb = max(0, tot_kb - avail_kb)
            mem_pct = (used_kb / tot_kb * 100.0) if tot_kb > 0 else 0.0

            s_tot = mem_map.get("SwapTotal", 0)
            s_used = max(0, s_tot - mem_map.get("SwapFree", 0))
            swap_pct = (s_used / s_tot * 100.0) if s_tot > 0 else 0.0

            # 6. Parsing Network Speed (/proc/net/dev) per-interface agar tidak double-count
            curr = time.monotonic()
            delta = max(0.2, curr - self.prev_net_time)
            iface_bytes = {}
            ignored_prefixes = (
                "lo", "dummy", "sit", "ip6tnl", "ip_vti", "p2p",
                "rmnet_ipa", "v4-", "clat", "tun"
            )

            for line in snap.get("NET", "").splitlines():
                if ":" in line:
                    iface, data = line.split(":", 1)
                    iface_clean = iface.strip()
                    if not iface_clean.startswith(ignored_prefixes):
                        p = data.split()
                        if len(p) >= 9 and p[0].isdigit() and p[8].isdigit():
                            iface_bytes[iface_clean] = (int(p[0]), int(p[8]))

            prev_map = getattr(self, "prev_iface_bytes", None)
            dl_kbps = 0.0
            ul_kbps = 0.0
            if prev_map is not None:
                diff_rx = 0
                diff_tx = 0
                for ifc, (rx_now, tx_now) in iface_bytes.items():
                    # Hanya hitung selisih jika interface sudah ada di siklus sebelumnya
                    if ifc in prev_map:
                        rx_old, tx_old = prev_map[ifc]
                        if rx_now >= rx_old:
                            diff_rx += (rx_now - rx_old)
                        if tx_now >= tx_old:
                            diff_tx += (tx_now - tx_old)

                # Filter lonjakan anomali (> 150 MB/s tidak wajar untuk mobile/Wi-Fi HP)
                max_sane_bytes = int(150 * 1024 * 1024 * delta)
                if diff_rx <= max_sane_bytes and diff_tx <= max_sane_bytes:
                    dl_kbps = (diff_rx / delta) / 1024.0
                    ul_kbps = (diff_tx / delta) / 1024.0
                    self.total_session_bytes += (diff_rx + diff_tx)

            self.prev_iface_bytes = iface_bytes
            self.prev_net_time = curr
            session_bytes = self.total_session_bytes
            
            # 7. Parsing Frekuensi CPU, Suhu SoC & Uptime
            cpu_freq_raw = snap.get("CPUFREQ", "").strip()
            cpu_freq_str = f"{int(cpu_freq_raw)/1000.0:.0f} MHz" if cpu_freq_raw.isdigit() else "-"

            soc_temp_c = None
            for line in snap.get("TEMP", "").splitlines():
                s = line.strip()
                if ":" in s and not s.startswith("Temperature"):
                    z_type, z_val = s.split(":", 1)
                    z_val = z_val.strip()
                    if z_val.lstrip("-").isdigit():
                        raw_t = int(z_val)
                        c = raw_t / 1000.0 if abs(raw_t) > 1000 else (raw_t / 10.0 if abs(raw_t) > 120 else float(raw_t))
                        if 15.0 <= c <= 105.0:
                            if any(k in z_type.lower() for k in ("cpu", "soc", "ap", "mtkts", "tsens")):
                                soc_temp_c = c
                                break
                            if soc_temp_c is None:
                                soc_temp_c = c
                elif "mValue=" in s and soc_temp_c is None:
                    m_t = re.search(r"mValue=([\d.]+)", s)
                    if m_t:
                        c = float(m_t.group(1))
                        if 15.0 <= c <= 105.0:
                            soc_temp_c = c

            soc_temp_str = f"{soc_temp_c:.1f}°C" if soc_temp_c is not None else "Tidak tersedia (Dibatasi SELinux)"

            uptime_secs = 0
            uptime_str = "-"
            up_raw = snap.get("UPTIME", "").strip()
            if up_raw:
                try:
                    uptime_secs = int(float(up_raw.split()[0]))
                    days, rem = divmod(uptime_secs, 86400)
                    hrs, rem = divmod(rem, 3600)
                    mins, _ = divmod(rem, 60)
                    uptime_str = f"{days} hari, {hrs} jam, {mins} menit"
                except Exception:
                    pass

            # 8. Parsing Storage (/sdcard df -h)
            drv_str, drv_pct = "-", 0.0
            df_cols = snap.get("DF", "").split()
            if len(df_cols) >= 5:
                drv_str = f"{df_cols[2]} terpakai dari {df_cols[1]} (Sisa bebas {df_cols[3]})"
                pct_clean = df_cols[4].replace("%", "").strip()
                if pct_clean.isdigit():
                    drv_pct = float(pct_clean)

            # 9. Parsing Baterai & Arus Listrik (mA)
            bat_level_num, bat_level_str = 0.0, "-"
            bat_temp_c, bat_temp_str = 0.0, "-"
            bat_status, bat_health, bat_volt, bat_cap = "-", "Normal", "-", "-"
            health_map = {"2": "Baik (Good)", "3": "Overheat!", "4": "Rusak (Dead)", "5": "Tegangan Berlebih"}
            status_map = {"2": "Sedang Mengisi (Charging)", "3": "Memakai Baterai (Discharging)", "5": "Penuh (Full)"}

            bat_curr_str = "Menghitung arus..."
            ma_val = None
            is_estimated = False
            charge_uah_now = None

            for line in snap.get("BAT", "").splitlines():
                if ":" not in line:
                    continue
                k, v = [x.strip() for x in line.split(":", 1)]
                if k == "level" and v.isdigit():
                    bat_level_num = float(v)
                    bat_level_str = f"{v}%"
                elif k == "temperature" and v.lstrip("-").isdigit():
                    bat_temp_c = int(v) / 10.0
                    cond = "Panas!" if bat_temp_c >= 42.0 else ("Hangat" if bat_temp_c >= 38.0 else "Normal")
                    bat_temp_str = f"{bat_temp_c:.1f}°C ({cond})"
                elif k == "health":
                    bat_health = health_map.get(v, v)
                elif k == "status":
                    bat_status = status_map.get(v, v)
                elif k == "voltage" and v.isdigit():
                    bat_volt = f"{int(v)/1000.0:.2f} V ({v} mV)"
                elif k == "Charge counter" and v.lstrip("-").isdigit():
                    charge_uah_now = int(v)
                    if int(v) > 0:
                        bat_cap = f"{int(v)/1000.0:.0f} mAh"
                elif k.lower() in ("current now", "current average") and v.lstrip("-").isdigit():
                    abs_i = abs(int(v))
                    ma_val = (abs_i / 1000.0) if abs_i >= 5000 else float(abs_i)

            if ma_val is None:
                for line in snap.get("CURR", "").splitlines():
                    s = line.strip()
                    if s.startswith("SYS_UA="):
                        raw_str = s.split("=", 1)[1].strip()
                        if raw_str.lstrip("-").isdigit():
                            abs_i = abs(int(raw_str))
                            ma_val = (abs_i / 1000.0) if abs_i >= 5000 else float(abs_i)
                            if ma_val > 0:
                                break
                    else:
                        m_c = re.search(r"current[^:]*:\s*(-?\d+)", s, re.IGNORECASE)
                        if m_c and ma_val is None:
                            abs_i = abs(int(m_c.group(1)))
                            ma_val = (abs_i / 1000.0) if abs_i >= 5000 else float(abs_i)

            if ma_val is None and charge_uah_now is not None and charge_uah_now > 0:
                now_c = time.monotonic()
                if self.prev_charge_uah is not None:
                    diff_uah = abs(charge_uah_now - self.prev_charge_uah)
                    dt_hours = (now_c - self.prev_charge_time) / 3600.0
                    if diff_uah > 0 and dt_hours > 0:
                        calc_ma = (diff_uah / 1000.0) / dt_hours
                        if 5.0 <= calc_ma <= 6000.0:
                            self.last_est_ma = calc_ma
                        self.prev_charge_uah = charge_uah_now
                        self.prev_charge_time = now_c
                else:
                    self.prev_charge_uah = charge_uah_now
                    self.prev_charge_time = now_c

                if self.last_est_ma is not None:
                    ma_val = self.last_est_ma
                    is_estimated = True
                else:
                    bat_curr_str = "Mengukur perubahan mAh..."

            if ma_val is not None:
                if ma_val > 0:
                    sign_lbl = "Mengisi +" if "Charging" in bat_status else "Terpakai -"
                    suffix = " (Estimasi Fuel-Gauge)" if is_estimated else ""
                    bat_curr_str = f"{sign_lbl}{ma_val:.0f} mA{suffix}"
                else:
                    bat_curr_str = "0 mA (Standby)"

            if self.overheat_alert_enabled.get() and bat_temp_c >= 42.0:
                now = time.monotonic()
                if now - self.last_overheat_warn > 120:
                    self.last_overheat_warn = now
                    self.root.after(0, lambda t_c=bat_temp_c: messagebox.showwarning(
                        "🔥 Peringatan Suhu Tinggi",
                        f"Suhu baterai HP mencapai {t_c:.1f}°C!\nKurangi beban berat atau lepas charger sementara.",
                        parent=self.root,
                    ))

            # 10. Parsing Orientasi & Foreground App
            orient = "Tegak (Portrait)"
            fg_raw = "Beranda / Home"
            fg_pkg = ""
            for line in snap.get("ACT", "").splitlines():
                if "ROTATION_90" in line or "ROTATION_270" in line:
                    orient = "Miring (Landscape)"
                m = re.search(r"u0\s+([a-zA-Z0-9_.]+)/([a-zA-Z0-9_.]+)", line)
                if m:
                    fg_raw = f"{m.group(1)}/{m.group(2)}"
                    fg_pkg = m.group(1).lower()
            self.current_fg_pkg = fg_pkg
            fg_label = self.extract_app_name(fg_raw)

            # 11. Parsing GPU
            gpu_raw = snap.get("GPUFREQ", "").strip()
            gpu_act_raw = snap.get("GPUACT", "").strip()
            gpu_freq_str = "0% (Idle)"
            gpu_load = 0.0
            first_line = gpu_raw.splitlines()[0].replace("%", "").strip() if gpu_raw else ""

            if "@" in first_line and first_line.split("@")[0].isdigit():
                first_line = first_line.split("@")[0]

            if first_line.isdigit():
                val = int(first_line)
                if val <= 100:
                    gpu_load = float(val)
                    gpu_freq_str = f"Beban GPU {val}% (Driver Kernel)"
                else:
                    mhz = val / 1_000_000.0 if val > 100_000 else float(val)
                    gpu_freq_str = f"{mhz:.1f} MHz"
                    gpu_load = min(100.0, max(2.0, (mhz / 680.0) * 100.0))
            else:
                now_gpu = time.monotonic()
                dt_gpu = max(0.2, now_gpu - self.prev_gpu_time)
                flips_val = None
                gpu_irq_total = 0
                gles_layers = 0
                hwc_layers = 0

                for line in gpu_act_raw.splitlines():
                    s = line.strip()
                    m_flip = re.search(r"(?:flips|totalFrames|numFrames)\s*=\s*(\d+)", s)
                    if m_flip and flips_val is None:
                        flips_val = int(m_flip.group(1))
                    elif ":" in s and any(k in s.lower() for k in ("mali", "gpu", "kgsl", "pvrsrv", "g3d")):
                        irq_nums = [int(x) for x in s.split(":", 1)[1].split() if x.isdigit()]
                        gpu_irq_total += sum(irq_nums)
                    elif "GLES" in s and ("|" in s or "layer" in s.lower()):
                        gles_layers += 1
                    elif "HWC" in s and ("|" in s or "layer" in s.lower()):
                        hwc_layers += 1

                if gpu_irq_total > 0:
                    prev_irq = getattr(self, "prev_gpu_irq", None)
                    irq_rate = 0.0
                    if prev_irq is not None and gpu_irq_total >= prev_irq:
                        irq_rate = (gpu_irq_total - prev_irq) / dt_gpu
                    self.prev_gpu_irq = gpu_irq_total
                    gpu_load = round(min(100.0, (irq_rate / 180.0) * 100.0), 1)
                    gpu_freq_str = f"{gpu_load:.1f}%  |  {irq_rate:.0f} GPU IRQ/s (Hardware Mali/GPU)"
                elif flips_val is not None:
                    fps_now = 0.0
                    if self.prev_gpu_flips is not None and flips_val >= self.prev_gpu_flips:
                        fps_now = (flips_val - self.prev_gpu_flips) / dt_gpu
                    self.prev_gpu_flips = flips_val
                    gpu_load = round(min(100.0, (fps_now / 60.0) * 85.0), 1)
                    gpu_freq_str = f"{fps_now:.0f} FPS  |  Compositor SurfaceFlinger"
                else:
                    total_l = gles_layers + hwc_layers
                    if total_l > 0:
                        gpu_load = round(min(100.0, (gles_layers / total_l) * 70.0 + (total_l * 4.0)), 1)
                    gpu_freq_str = f"Layer GLES: {gles_layers} | HWC: {hwc_layers} (SurfaceFlinger)"

                self.prev_gpu_time = now_gpu

            # 12. Parsing Detail Koneksi Internet & Jaringan (NETINFO)
            net_parsed = None
            signal_dbm_val = None
            if "NETINFO" in snap:
                net_parsed = {
                    "conn_type": "Tidak Terhubung / Offline",
                    "operator": "-",
                    "gen": "-",
                    "signal": "-",
                    "ip": "-",
                    "dns": "-",
                }
                wifi_on = mobile_on = ""
                op_name = net_gen = ""
                dns_list, ip_list = [], []
                wifi_conn = False
                ssid_found = ""
                rssi_val = None
                cell_dbm = None

                for line in snap["NETINFO"].splitlines():
                    s = line.strip()
                    if s.startswith("WIFI_ON="):
                        wifi_on = s.split("=", 1)[1].strip()
                    elif s.startswith("DATA_ON="):
                        mobile_on = s.split("=", 1)[1].strip()
                    elif s.startswith("OP="):
                        op_name = s.split("=", 1)[1].strip().strip(",")
                    elif s.startswith("NETGEN="):
                        net_gen = s.split("=", 1)[1].strip().strip(",")
                    elif s.startswith(("DNS1=", "DNS2=")):
                        d_val = s.split("=", 1)[1].strip()
                        if d_val and d_val != "null":
                            dns_list.append(d_val)
                    elif "UP" in s and ("192." in s or "10." in s or "172." in s):
                        parts = s.split()
                        if len(parts) >= 3:
                            ip_list.append(f"{parts[2]} ({parts[0]})")
                    elif "mNetworkInfo" in s and "CONNECTED/CONNECTED" in s:
                        wifi_conn = True
                    elif "SSID:" in s and not ssid_found:
                        m_s = re.search(r'SSID:\s*"?([^",]+)"?', s)
                        if m_s and m_s.group(1) not in ("<unknown ssid>", "0x"):
                            ssid_found = m_s.group(1)
                    elif "RSSI:" in s and rssi_val is None:
                        m_r = re.search(r"RSSI:\s*(-\d+)", s)
                        if m_r:
                            rssi_val = int(m_r.group(1))
                    elif ("rsrp=" in s.lower() or "dbm=" in s.lower()) and cell_dbm is None:
                        m_c = re.search(r"rsrp=(-\d+)|dbm=(-\d+)", s, re.IGNORECASE)
                        if m_c:
                            val = int(m_c.group(1) or m_c.group(2))
                            if -140 <= val <= -40:
                                cell_dbm = val

                if op_name:
                    net_parsed["operator"] = f"Operator SIM: {op_name}"
                if net_gen:
                    net_parsed["gen"] = net_gen
                if ip_list:
                    net_parsed["ip"] = ", ".join(ip_list)
                if dns_list:
                    net_parsed["dns"] = ", ".join(dns_list)

                if wifi_conn or (wifi_on in ("1", "2") and any("wlan" in x for x in ip_list)):
                    net_parsed["conn_type"] = "📶 Wi-Fi Terhubung"
                    if ssid_found:
                        net_parsed["operator"] = f"Wi-Fi: {ssid_found}" + (f" (SIM: {op_name})" if op_name else "")
                    if rssi_val is not None:
                        signal_dbm_val = rssi_val
                        qual = "Sangat Kuat" if rssi_val >= -55 else ("Bagus" if rssi_val >= -70 else "Lemah")
                        net_parsed["signal"] = f"{rssi_val} dBm ({qual})"
                elif mobile_on == "1":
                    net_parsed["conn_type"] = "📡 Paket Data Seluler (Mobile Data)"
                    if cell_dbm is not None:
                        signal_dbm_val = cell_dbm
                        qual = "Sangat Kuat" if cell_dbm >= -85 else ("Cukup Baik" if cell_dbm >= -105 else "Lemah")
                        net_parsed["signal"] = f"{cell_dbm} dBm ({qual})"

            # 13. Parsing Daftar Proses Real-Time
            procs = []
            if on_proc_page and "PROCS" in snap:
                procs = self._parse_proc_batch_snapshot(
                    snap.get("PROCS", ""),
                    snap.get("CMD", ""),
                    snap.get("STATM", ""),
                    diff_tot,
                    tot_kb,
                )
                self.last_raw_processes = procs

            # 14. Parsing IP Lokal & Server DNS
            ip_list, dns_list = [], []
            for line in snap.get("IPDNS", "").splitlines():
                s = line.strip()
                if s.startswith("inet "):
                    parts = s.split()
                    iface = parts[-1] if len(parts) >= 2 else ""
                    ip_list.append(f"{parts[1]} ({iface})" if iface else parts[1])
                elif s.startswith(("DNS1=", "DNS2=")):
                    d_val = s.split("=", 1)[1].strip()
                    if d_val and d_val != "null" and d_val not in dns_list:
                        dns_list.append(d_val)
                elif "DnsAddresses:" in s:
                    for d_ip in re.findall(r"/([0-9a-fA-F.:]+)", s):
                        if d_ip not in dns_list:
                            dns_list.append(d_ip)

            local_ip_str = ", ".join(ip_list) if ip_list else "-"
            dns_str = ", ".join(dns_list) if dns_list else "-"

            # 15. Update UI Sekaligus
            def _apply_ui():
                self.dashboard_connection.set("Terhubung (Real-Time 1s ADB Aktif)")
                self.dashboard_cpu_freq.set(cpu_freq_str)
                self.dashboard_soc_temp.set(soc_temp_str)
                self.dashboard_uptime.set(uptime_str)

                self.dashboard_ram.set(f"{used_kb/1048576:.2f} GB / {tot_kb/1048576:.2f} GB ({mem_pct:.1f}%)")
                self.dashboard_ram_free.set(f"{avail_kb/1048576:.2f} GB siap pakai")
                self.dashboard_ram_cached.set(f"{cached_kb/1048576:.2f} GB")
                self.dashboard_swap.set(f"{s_used/1048576:.2f} GB / {s_tot/1048576:.2f} GB ({swap_pct:.1f}%)")

                self.dashboard_gpu_freq.set(gpu_freq_str)
                self.dashboard_storage.set(drv_str)

                self.latest_metrics.update({
                    "cpu_pct": cpu_pct,
                    "mem_pct": mem_pct,
                    "swap_pct": swap_pct,
                    "drv_pct": drv_pct,
                    "bat_pct": bat_level_num,
                    "bat_temp": bat_temp_c,
                    "soc_temp": soc_temp_c if soc_temp_c is not None else 0.0,
                    "bat_status": bat_status,
                    "ma_val": ma_val,
                    "power_saver": is_low_pwr,
                    "screen_timeout_ms": timeout_ms_val,
                    "uptime_sec": uptime_secs,
                    "brand_model": self.dashboard_model.get(),
                    "signal_dbm": signal_dbm_val if signal_dbm_val is not None else self.latest_metrics.get("signal_dbm"),
                    "ios_devices": ios_devs,
                })

                self.dashboard_battery_curr.set(bat_curr_str)
                self.dashboard_battery_level.set(bat_level_str)
                self.dashboard_battery_cap.set(bat_cap)
                self.dashboard_battery_status.set(bat_status)
                self.dashboard_battery_health.set(bat_health)
                self.dashboard_battery_volt.set(bat_volt)
                self.dashboard_battery_temp.set(bat_temp_str)
                self.dashboard_power_saver.set(power_saver_str)

                self.live_screen_state.set(f"{screen_state} ({orient})")
                self.live_orientation.set(orient)
                self.live_foreground_app.set(fg_label)

                dl_str = f"{dl_kbps:.1f} KB/s" if dl_kbps < 1024 else f"{dl_kbps/1024:.2f} MB/s"
                ul_str = f"{ul_kbps:.1f} KB/s" if ul_kbps < 1024 else f"{ul_kbps/1024:.2f} MB/s"
                self.net_speed_dl.set(dl_str)
                self.net_speed_ul.set(ul_str)
                self.net_total_quota.set(f"{session_bytes / 1048576:.2f} MB")
                self.net_local_ip.set(local_ip_str)
                self.net_dns.set(dns_str)
                if net_parsed:
                    self.net_conn_type.set(net_parsed["conn_type"])
                    self.net_operator_ssid.set(net_parsed["operator"])
                    self.net_gen.set(net_parsed["gen"])
                    self.net_signal.set(net_parsed["signal"])

                for c_name, val in [
                    ("cpu_sparkline", cpu_pct),
                    ("mem_sparkline", mem_pct),
                    ("gpu_sparkline", gpu_load),
                    ("drive_sparkline", drv_pct),
                    ("net_dl_sparkline", dl_kbps),
                    ("net_ul_sparkline", ul_kbps),
                    ("bat_sparkline", bat_level_num),
                ]:
                    if hasattr(self, c_name):
                        getattr(self, c_name).push_value(val)

                if on_proc_page and procs:
                    self._smart_update_proc_tree(procs)

            self.root.after(0, _apply_ui)
        except Exception as exc:
            err_msg = str(exc)

            def _on_disconnect(msg=err_msg):
                self.status.set(f"⚠️ Koneksi HP terputus: {msg}")
                self.device.set("")
                self._reset_device_state()

            self.root.after(0, _on_disconnect)
        finally:
            self.is_polling = False
            
    def _parse_top_snapshot(self, output_top):
        """Helper cepat untuk mem-parsing output section TOP dari snapshot real-time."""
        processes = []
        header_found = False
        for line in output_top.splitlines():
            line_str = line.strip()
            if not line_str:
                continue
            if "PID" in line_str and ("USER" in line_str or "ARGS" in line_str or "NAME" in line_str or "CPU" in line_str):
                header_found = True
                continue
            if not header_found:
                continue
            tokens = line_str.split(None, 11)
            if len(tokens) >= 12:
                pid, user, pr, ni, virt, res, shr, stat, cpu, mem, time_val, cmd = tokens
            elif len(tokens) >= 9:
                pid, user, cpu, mem, cmd = tokens[0], tokens[1], tokens[2], tokens[3], tokens[-1]
                pr, ni, virt, res, shr, stat, time_val = "-", "-", "-", "-", "-", "S", "-"
            else:
                continue
            if not pid.isdigit():
                continue
            status_display = "Aktif Berjalan (R)" if stat.startswith("R") else ("Siaga / Tidur (S)" if stat.startswith(("S", "D")) else f"Status ({stat})")
            cpu_pct = cpu if cpu.endswith("%") else cpu + "%"
            mem_pct = mem if mem.endswith("%") else mem + "%"
            processes.append((pid, user, status_display, pr, ni, virt, res, shr, cpu_pct, mem_pct, time_val, cmd))
        return processes
        
    def _parse_proc_batch_snapshot(self, raw_stat, raw_cmd, raw_statm, cpu_diff_tot, mem_total_kb):
        """Mem-parsing output batch head /proc/[pid] dan menghitung %CPU real-time."""
        cmd_map = {}
        user_map = {}
        for line in raw_cmd.splitlines():
            parts = line.strip().split(None, 2)
            if len(parts) >= 3 and parts[0].isdigit():
                user_map[parts[0]] = parts[1]
                cmd_map[parts[0]] = parts[2].split()[0]

        statm_map = {}
        curr_pid = None
        for line in raw_statm.splitlines():
            s = line.strip()
            if s.startswith("==> /proc/") and s.endswith("/statm <=="):
                curr_pid = s[10:-10]
            elif curr_pid and s:
                statm_map[curr_pid] = s.split()
                curr_pid = None

        processes = []
        new_ticks = {}
        page_kb = 4
        curr_pid = None

        for line in raw_stat.splitlines():
            s = line.strip()
            if s.startswith("==> /proc/") and s.endswith("/stat <=="):
                curr_pid = s[10:-9]
                continue
            if not curr_pid or not s or not curr_pid.isdigit():
                continue

            pid = curr_pid
            curr_pid = None

            l_paren = s.find("(")
            r_paren = s.rfind(")")
            if l_paren == -1 or r_paren == -1 or r_paren <= l_paren:
                continue

            comm = s[l_paren + 1:r_paren]
            fields = s[r_paren + 2:].split()
            if len(fields) < 17:
                continue

            state_char = fields[0]
            utime = int(fields[11]) if fields[11].isdigit() else 0
            stime = int(fields[12]) if fields[12].isdigit() else 0
            pr = fields[15]
            ni = fields[16]

            proc_ticks = utime + stime
            new_ticks[pid] = proc_ticks

            prev_t = self.prev_proc_ticks.get(pid)
            if prev_t is not None and cpu_diff_tot > 0 and proc_ticks >= prev_t:
                p_cpu = ((proc_ticks - prev_t) / cpu_diff_tot) * 100.0
            else:
                p_cpu = 0.0

            sm_cols = statm_map.get(pid, [])
            virt_str = res_str = shr_str = "-"
            mem_pct_val = 0.0
            if len(sm_cols) >= 3 and sm_cols[0].isdigit() and sm_cols[1].isdigit():
                virt_mb = (int(sm_cols[0]) * page_kb) / 1024.0
                res_kb = int(sm_cols[1]) * page_kb
                shr_mb = (int(sm_cols[2]) * page_kb) / 1024.0
                virt_str = f"{virt_mb:.0f}M"
                res_str = f"{res_kb / 1024.0:.1f}M"
                shr_str = f"{shr_mb:.1f}M"
                if mem_total_kb > 0:
                    mem_pct_val = (res_kb / mem_total_kb) * 100.0

            total_sec = proc_ticks // 100
            time_val = f"{total_sec // 60:02d}:{total_sec % 60:02d}"
            status_display = (
                "Aktif Berjalan (R)" if state_char == "R"
                else ("Siaga / Tidur (S)" if state_char in ("S", "D", "I") else f"Status ({state_char})")
            )
            cmd_clean = cmd_map.get(pid, f"[{comm}]")
            cpu_str = f"{p_cpu:.2f}%" if 0.0 < p_cpu < 1.0 else f"{p_cpu:.1f}%"

            processes.append((
                pid,
                user_map.get(pid, "-"),
                status_display,
                pr,
                ni,
                virt_str,
                res_str,
                shr_str,
                cpu_str,
                f"{mem_pct_val:.1f}%",
                time_val,
                cmd_clean,
            ))

        self.prev_proc_ticks = new_ticks
        return processes
        
    def _smart_update_proc_tree(self, raw_processes):
        if not raw_processes:
            return
        kw = self.proc_search_var.get().strip().lower()
        processed_list = []
        for proc in raw_processes:
            pid, user, status, pr, ni, virt, res, shr, cpu_pct, mem_pct, time_plus, command = proc[:12]
            app_label = "Sistem Android"
            pkg_name = "-"
            clean_token = command.strip("()[]{}")
            if "." in clean_token and not clean_token.startswith("/") and not clean_token.startswith("0:"):
                parts = clean_token.split(".")
                if len(parts) >= 2 and not all(p.isdigit() for p in parts):
                    pkg_name = clean_token
                    app_label = self.extract_app_name(pkg_name)

            if kw and kw not in app_label.lower() and kw not in command.lower() and kw not in str(pid):
                continue

            try:
                cpu_float = float(str(cpu_pct).replace("%", "").strip())
            except ValueError:
                cpu_float = 0.0

            fg_pkg = getattr(self, "current_fg_pkg", "")
            is_foreground = bool(fg_pkg) and (
                fg_pkg in command.lower() or (len(fg_pkg) >= 10 and fg_pkg[:12] in command.lower())
            )
            is_running = status.startswith("Aktif Berjalan") or cpu_float > 0.0

            if is_foreground:
                priority = 0
                status = "🖥️ Aktif di Layar (FG)"
            elif is_running:
                priority = 1
            elif pkg_name != "-":
                priority = 2
            else:
                priority = 3

            vals = (pid, user, status, pr, ni, virt, res, shr, cpu_pct, mem_pct, time_plus, app_label, command)
            processed_list.append({"pid_str": str(pid), "vals": vals, "priority": priority, "cpu_float": cpu_float})

        processed_list.sort(key=lambda x: (x["priority"], -x["cpu_float"]))
        existing_items = {str(self.proc_tree.item(item, "values")[0]): item for item in self.proc_tree.get_children() if self.proc_tree.item(item, "values")}

        new_pids = set()
        for idx, item_data in enumerate(processed_list):
            pid_str = item_data["pid_str"]
            vals = item_data["vals"]
            new_pids.add(pid_str)
            if pid_str in existing_items:
                item_id = existing_items[pid_str]
                if self.proc_tree.item(item_id, "values") != vals:
                    self.proc_tree.item(item_id, values=vals)
                self.proc_tree.move(item_id, "", idx)
            else:
                self.proc_tree.insert("", idx, values=vals)

        for pid_str, item_id in existing_items.items():
            if pid_str not in new_pids:
                self.proc_tree.delete(item_id)

    # =========================================================================
    # AKSI INTERAKTIF PENGGUNA
    # =========================================================================
    def run_ping_test(self):
        device_id = self.device.get().strip()
        if not device_id:
            return
        self.net_ping_result.set("Sedang mengukur ping ke 8.8.8.8...")

        def _worker():
            res = self.os_handler.ping_internet_from_phone(device_id)
            self.root.after(0, lambda: self.net_ping_result.set(res))

        threading.Thread(target=_worker, daemon=True).start()

    def toggle_power_saver(self, enable=True):
        try:
            self.os_handler.set_power_saver_mode(self.device.get().strip(), enable=enable)
            msg = "Mode Hemat Daya DIAKTIFKAN." if enable else "Mode Hemat Daya DIMATIKAN."
            self.status.set(msg)
            messagebox.showinfo("Mode Hemat Daya", msg, parent=self.root)
        except Exception as exc:
            self.show_error("Gagal Mengubah Mode Daya", exc)

    def change_brightness(self, level):
        try:
            self.os_handler.set_screen_brightness(self.device.get().strip(), level)
            self.status.set(f"Kecerahan layar diatur ke tingkat {level}/255.")
        except Exception as exc:
            self.show_error("Gagal Mengatur Kecerahan", exc)

    def power_device_action(self, action):
        label = "MERESTART" if action == "reboot" else "MEMATIKAN TOTAL"
        if not messagebox.askyesno(
            "Konfirmasi Daya HP",
            f"Yakin ingin {label} HP yang terhubung sekarang?",
            parent=self.root,
            icon="warning",
        ):
            return
        try:
            if action == "reboot":
                self.run_adb_local(["reboot"], timeout=10)
            else:
                self.run_adb_local(["shell", "reboot", "-p"], timeout=10)
            self.status.set(f"Perintah {action} dikirim ke HP.")
        except Exception as exc:
            self.show_error("Gagal", exc)

    def clean_system_cache(self):
        try:
            self.run_adb_local(["shell", "pm", "trim-caches", "1024M"], timeout=15)
            self.status.set("Pembersihan sampah cache sistem selesai.")
            messagebox.showinfo("Berhasil", "Sampah cache aplikasi/sistem berhasil dibersihkan.", parent=self.root)
        except Exception as exc:
            self.show_error("Gagal Membersihkan Cache", exc)

    def _get_capture_dir(self):
        out_dir = os.path.join(os.path.expanduser("~"), "Pictures", "AndroidRemote")
        os.makedirs(out_dir, exist_ok=True)
        return out_dir

    def open_capture_folder(self):
        folder = self._get_capture_dir()
        try:
            if os.name == "nt":
                os.startfile(folder)
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as exc:
            self.show_error("Gagal Membuka Folder", exc)

    def capture_instant_screenshot(self):
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat HP terlebih dahulu.", parent=self.root)
            return

        def _worker():
            try:
                png_bytes = run_adb_binary(device_id, args=["exec-out", "screencap", "-p"], timeout=15)
                if not png_bytes or len(png_bytes) < 100:
                    raise RuntimeError("Data tangkapan layar kosong.")
                save_path = os.path.join(self._get_capture_dir(), f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
                with open(save_path, "wb") as f:
                    f.write(png_bytes)
                self.root.after(0, lambda: [
                    self.status.set(f"Screenshot tersimpan: {save_path}"),
                    messagebox.showinfo("Berhasil", f"Screenshot disimpan di:\n{save_path}", parent=self.root),
                ])
            except Exception as exc:
                self.root.after(0, lambda: self.show_error("Gagal Screenshot", exc))

        threading.Thread(target=_worker, daemon=True).start()

    def toggle_screen_recording(self):
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat HP terlebih dahulu.", parent=self.root)
            return

        if not self.is_recording:
            try:
                self.recording_proc = start_adb_stream(device_id, args=["shell", "screenrecord", self.remote_record_path])
                self.is_recording = True
                self.btn_record_screen.configure(text="⏹️ Stop & Simpan Video")
                self.status.set("🔴 Sedang merekam layar HP...")
            except Exception as exc:
                self.show_error("Gagal Merekam", exc)
        else:
            self.is_recording = False
            self.btn_record_screen.configure(text="🎥 Mulai Rekam Layar (MP4)")

            def _stop_and_pull():
                try:
                    if self.recording_proc:
                        self.recording_proc.terminate()
                        self.recording_proc = None
                    time.sleep(1.5)
                    save_path = os.path.join(self._get_capture_dir(), f"record_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4")
                    run_adb_cmd(device_id, args=["pull", self.remote_record_path, save_path], timeout=60)
                    run_adb_cmd(device_id, args=["shell", "rm", "-f", self.remote_record_path], timeout=10)
                    self.root.after(0, lambda: [
                        self.status.set(f"Video tersimpan: {save_path}"),
                        messagebox.showinfo("Selesai", f"Video disimpan di:\n{save_path}", parent=self.root),
                    ])
                except Exception as exc:
                    self.root.after(0, lambda: self.show_error("Gagal Menyimpan Video", exc))

            threading.Thread(target=_stop_and_pull, daemon=True).start()

    def send_remote_keyboard_text(self):
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat HP terlebih dahulu.", parent=self.root)
            return
        txt = self.remote_text_input.get()
        if not txt:
            return
        try:
            self.os_handler.send_text_to_device(device_id, txt)
            self.remote_text_input.set("")
            self.status.set("Teks dikirim ke HP.")
        except Exception as exc:
            self.show_error("Gagal Kirim Teks", exc)

        def _worker():
            clip_txt = self.os_handler.get_device_clipboard(device_id)
            if clip_txt:
                self.root.after(0, lambda: [
                    self.clipboard_preview.set(clip_txt[:120]),
                    self.root.clipboard_clear(),
                    self.root.clipboard_append(clip_txt),
                    self.status.set("Clipboard HP disalin ke laptop."),
                ])
            else:
                self.root.after(0, lambda: messagebox.showinfo("Clipboard", "Tidak ada teks clipboard yang terbaca.", parent=self.root))

        threading.Thread(target=_worker, daemon=True).start()

    def toggle_selected_app_hibernation(self, hibernate=True):
        sel = self.app_tree.selection()
        if not sel:
            messagebox.showwarning("Pilih Aplikasi", "Pilih aplikasi terlebih dahulu.", parent=self.root)
            return
        device_id = self.device.get().strip()
        for item in sel:
            app_name, pkg, _ = self.app_tree.item(item)["values"]
            try:
                self.os_handler.set_app_standby_state(device_id, pkg, hibernate=hibernate)
                st = "😴 Tertidur (Hibernasi)" if hibernate else "☀️ Aktif Normal"
                self.app_tree.item(item, values=(app_name, pkg, st))
            except Exception as exc:
                self.show_error("Gagal", exc)
                return
        messagebox.showinfo("Berhasil", "Status aplikasi diperbarui.", parent=self.root)

    def send_remote_key(self, keycode, label=""):
        try:
            self.run_adb_local(["shell", "input", "keyevent", str(keycode)], timeout=4)
            self.status.set(f"Tombol {label} dikirim.")
        except Exception as exc:
            self.show_error("Gagal", exc)

    def send_remote_swipe(self, direction):
        coords = {"UP": ("500", "1400", "500", "500"), "DOWN": ("500", "500", "500", "1400")}
        x1, y1, x2, y2 = coords[direction]
        try:
            self.run_adb_local(["shell", "input", "swipe", x1, y1, x2, y2, "250"], timeout=4)
            self.status.set(f"Swipe {direction} dikirim.")
        except Exception as exc:
            self.show_error("Gagal", exc)

    def toggle_touch_sensor_stream(self):
        if self.touch_running:
            self.touch_running = False
            if self.touch_proc:
                self.touch_proc.terminate()
            self.btn_touch_stream.configure(text="▶️ Mulai Tangkap Sentuhan HP")
            self.live_touch_event.set("Dihentikan.")
            return

        device_id = self.device.get().strip()
        if not device_id:
            return
        self.touch_running = True
        self.btn_touch_stream.configure(text="⏹️ Stop Tangkap Sentuhan")

        def _worker():
            try:
                self.touch_proc = start_adb_stream(device_id, args=["shell", "getevent", "-lt"])
                for line in self.touch_proc.stdout:
                    if not self.touch_running:
                        break
                    clean = line.strip()
                    if "ABS_MT_POSITION_X" in clean or "KEY_" in clean:
                        self.root.after(0, lambda m=clean[-45:]: self.live_touch_event.set(m))
            except Exception:
                pass
            finally:
                self.touch_running = False

        threading.Thread(target=_worker, daemon=True).start()

    def kill_selected_process(self):
        selected = self.proc_tree.selection()
        if not selected:
            return
        vals = self.proc_tree.item(selected[0])["values"]
        pid, raw_cmd = vals[0], str(vals[12]).strip("()[]{}")
        if messagebox.askyesno("Konfirmasi Kill Proses", f"Hentikan proses PID {pid} ({raw_cmd})?", parent=self.root):
            try:
                self.run_adb_local(["shell", "kill", "-9", str(pid)], timeout=5)
                self.load_processes()
            except Exception as exc:
                self.show_error("Gagal", exc)

    def toggle_logcat_stream(self):
        if self.logcat_running:
            self.logcat_running = False
            if self.logcat_proc:
                self.logcat_proc.terminate()
            self.btn_logcat_toggle.configure(text="▶️ Mulai Logcat")
            return
        device_id = self.device.get().strip()
        if not device_id:
            return
        self.logcat_running = True
        self.btn_logcat_toggle.configure(text="⏹️ Stop Logcat")

        def _reader():
            try:
                self.logcat_proc = start_adb_stream(device_id, args=["logcat", "-v", "time"])
                for line in self.logcat_proc.stdout:
                    if not self.logcat_running:
                        break
                    kw = self.logcat_filter_var.get().strip().lower()
                    if kw and kw not in line.lower():
                        continue
                    self.root.after(0, lambda l=line: [self.logcat_text.insert(tk.END, l), self.logcat_text.see(tk.END)])
            except Exception:
                pass
            finally:
                self.logcat_running = False

        threading.Thread(target=_reader, daemon=True).start()

    def clear_logcat_box(self):
        self.logcat_text.delete("1.0", tk.END)

    def export_logcat_to_file(self):
        content = self.logcat_text.get("1.0", tk.END).strip()
        if not content:
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="logcat_hp.txt")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            messagebox.showinfo("Berhasil", f"Log disimpan ke:\n{path}", parent=self.root)

    def run_shell_macro(self, cmd_list, title="Skrip"):
        def _exec():
            try:
                out = []
                for c in cmd_list:
                    res = self.run_adb_local(["shell", *c], timeout=20)
                    out.append(f"$ adb shell {' '.join(c)}\n{res}\n")
                self.macro_output_box.delete("1.0", tk.END)
                self.macro_output_box.insert(tk.END, "\n".join(out))
            except Exception as exc:
                self.root.after(0, lambda: self.show_error("Gagal", exc))

        threading.Thread(target=_exec, daemon=True).start()

    def run_custom_shell_input(self):
        cmd = self.custom_cmd_var.get().strip()
        if cmd:
            self.run_shell_macro([cmd.split()], title="Shell Kustom")

    def load_android_files(self):
        device_id = self.device.get().strip()
        if not device_id:
            return
        raw_path = self.current_android_path.get().strip() or "/sdcard"
        query_path = raw_path.rstrip("/") + "/"
        try:
            entries = self.os_handler.list_android_directory(device_id, query_path)
            for item in self.fm_tree.get_children():
                self.fm_tree.delete(item)
            for ftype, name, size, mtime, perms in entries:
                self.fm_tree.insert("", "end", values=(ftype, name, size, mtime, perms))
            self._fit_tree_to_width(self.fm_tree, weights=[120, 340, 95, 155, 110])
        except Exception as exc:
            self.show_error("Gagal", exc)

    def on_fm_double_click(self, event):
        sel = self.fm_tree.selection()
        if not sel:
            return
        ftype, name = self.fm_tree.item(sel[0])["values"][:2]
        if "Folder" in ftype:
            curr = self.current_android_path.get().rstrip("/")
            self.current_android_path.set(f"{curr}/{name}")
            self.load_android_files()

    def fm_go_up(self):
        curr = self.current_android_path.get().rstrip("/")
        self.current_android_path.set(os.path.dirname(curr) or "/sdcard")
        self.load_android_files()

    def delete_selected_android_file(self):
        sel = self.fm_tree.selection()
        if not sel:
            return
        curr_dir = self.current_android_path.get().rstrip("/")
        for item in sel:
            name = self.fm_tree.item(item)["values"][1]
            if messagebox.askyesno("Konfirmasi Hapus", f"Hapus '{name}' dari HP?", parent=self.root):
                try:
                    self.os_handler.delete_android_path(self.device.get().strip(), f"{curr_dir}/{name}")
                    self.load_android_files()
                except Exception as exc:
                    self.show_error("Gagal", exc)

    def pull_selected_android_file(self):
        sel = self.fm_tree.selection()
        if not sel:
            return
        name = self.fm_tree.item(sel[0])["values"][1]
        save = filedialog.asksaveasfilename(initialfile=name)
        if save:
            try:
                self.run_adb_local(["pull", f"{self.current_android_path.get().rstrip('/')}/{name}", save], timeout=120)
                messagebox.showinfo("Berhasil", "File ditarik ke laptop.", parent=self.root)
            except Exception as exc:
                self.show_error("Gagal", exc)

    def push_file(self):
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat HP terlebih dahulu.", parent=self.root)
            return
        path = filedialog.askopenfilename(parent=self.root)
        if not path:
            return
        name = os.path.basename(path)
        dest = self.current_android_path.get().rstrip("/") or "/sdcard/Download"
        self.status.set(f"📤 Mengirim '{name}' ke HP...")

        def _worker():
            try:
                run_adb_cmd(device_id, args=["push", path, f"{dest}/{name}"], timeout=180)
                self.root.after(0, lambda: [
                    self.status.set(f"✅ File '{name}' berhasil dikirim ke {dest}."),
                    self.load_android_files(),
                    messagebox.showinfo("Berhasil", f"File '{name}' berhasil dikirim ke HP.", parent=self.root),
                ])
            except Exception as exc:
                self.root.after(0, lambda err=exc: self.show_error("Gagal Kirim File", err))

        threading.Thread(target=_worker, daemon=True).start()

    def install_apk(self):
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat HP terlebih dahulu.", parent=self.root)
            return
        path = filedialog.askopenfilename(filetypes=[("APK", "*.apk")], parent=self.root)
        if not path:
            return
        name = os.path.basename(path)
        self.status.set(f"📲 Menginstal '{name}' ke HP...")

        def _worker():
            try:
                out = run_adb_cmd(device_id, args=["install", "-r", path], timeout=240)
                self.root.after(0, lambda: [
                    self.status.set(f"✅ Instalasi '{name}' selesai."),
                    self.load_packages(),
                    messagebox.showinfo("Instalasi APK", out or "Instalasi selesai.", parent=self.root),
                ])
            except Exception as exc:
                self.root.after(0, lambda err=exc: self.show_error("Gagal Instal APK", err))

        threading.Thread(target=_worker, daemon=True).start()

    def load_packages(self):
        device_id = self.device.get().strip()
        if not device_id:
            return

        def _worker():
            try:
                output = self.run_adb(device_id, args=["shell", "pm", "list", "packages", "-3"], timeout=20)
                app_list = []
                for l in output.splitlines():
                    if l.startswith("package:"):
                        pkg = l.replace("package:", "").strip()
                        app_list.append((self.extract_app_name(pkg), pkg, "☀️ Aktif Normal"))
                app_list.sort(key=lambda x: x[0].lower())
                self.all_apps_cache = app_list
                self.root.after(0, self.filter_apps_table)
            except Exception as exc:
                self.root.after(0, lambda: self.show_error("Gagal", exc))

        threading.Thread(target=_worker, daemon=True).start()

    def filter_apps_table(self):
        kw = self.app_search_var.get().strip().lower()
        for i in self.app_tree.get_children():
            self.app_tree.delete(i)
        for row in self.all_apps_cache:
            if not kw or kw in row[0].lower() or kw in row[1].lower():
                self.app_tree.insert("", "end", values=row)
        self._fit_tree_to_width(self.app_tree, weights=[240, 380, 210])

    def inspect_selected_package(self):
        sel = self.app_tree.selection()
        if not sel:
            messagebox.showwarning("Pilih Aplikasi", "Pilih aplikasi terlebih dahulu.", parent=self.root)
            return
        app_name, pkg = self.app_tree.item(sel[0])["values"][:2]
        raw_info = self.os_handler.get_package_detail(self.device.get().strip(), pkg)

        detail_win = tk.Toplevel(self.root)
        detail_win.title(f"Detail Paket: {app_name}")
        detail_win.geometry("780x500")

        header = ttk.Frame(detail_win, padding=12)
        header.pack(fill="x")
        ttk.Label(header, text=f"📦 {app_name}", font=("DejaVu Sans", 11, "bold")).pack(anchor="w")
        ttk.Label(header, text=pkg, font=("DejaVu Sans", 9)).pack(anchor="w")

        tree = ttk.Treeview(detail_win, columns=("Atribut", "Nilai"), show="headings", height=14)
        tree.heading("Atribut", text="Atribut")
        tree.heading("Nilai", text="Nilai / Keterangan")
        tree.column("Atribut", width=220)
        tree.column("Nilai", width=520)
        tree.pack(fill="both", expand=True, padx=12, pady=6)

        attr_map = {
            "versionName": "Versi Aplikasi",
            "versionCode": "Kode Build",
            "codePath": "Lokasi APK",
            "dataDir": "Folder Data",
            "firstInstallTime": "Waktu Instalasi",
        }
        for line in raw_info.splitlines():
            if "=" in line:
                k, v = [x.strip() for x in line.split("=", 1)]
                if "Time" in k and v.isdigit() and len(v) > 9:
                    try:
                        v = datetime.fromtimestamp(int(v) / 1000.0).strftime("%Y-%m-%d %H:%M:%S")
                    except Exception:
                        pass
                tree.insert("", "end", values=(attr_map.get(k, k), v))

        ttk.Button(detail_win, text="Tutup", command=detail_win.destroy).pack(pady=8)

    def force_stop_selected(self):
        sel = self.app_tree.selection()
        if not sel:
            return
        for item in sel:
            pkg = self.app_tree.item(item)["values"][1]
            self.run_adb_local(["shell", "am", "force-stop", pkg], timeout=10)
        messagebox.showinfo("Selesai", "Aplikasi dihentikan paksa.", parent=self.root)

    def force_stop_from_mem_tab(self):
        sel = self.mem_tree.selection()
        if not sel:
            messagebox.showwarning("Pilih Aplikasi", "Pilih aplikasi dari daftar memori terlebih dahulu.", parent=self.root)
            return
        app_name, pkg = self.mem_tree.item(sel[0])["values"]
        self.run_adb_local(["shell", "am", "force-stop", pkg], timeout=10)
        messagebox.showinfo("Berhasil", f"{app_name} telah ditutup paksa untuk melegakan RAM.", parent=self.root)

    def clear_cache_selected(self):
        sel = self.app_tree.selection()
        if not sel:
            return
        pkg = self.app_tree.item(sel[0])["values"][1]
        if messagebox.askyesno("Bersihkan Sampah Cache", f"Bersihkan file sampah cache untuk {pkg}?\n(Akun & data penting tetap aman).", parent=self.root):
            try:
                self.run_adb_local(["shell", "pm", "trim-caches", "1024M"], timeout=10)
                messagebox.showinfo("Berhasil", "Sampah cache dibersihkan.", parent=self.root)
            except Exception as exc:
                self.show_error("Gagal", exc)

    def clear_app_data_selected(self):
        sel = self.app_tree.selection()
        if not sel:
            return
        pkg = self.app_tree.item(sel[0])["values"][1]
        if messagebox.askyesno(
            "⚠️ Hapus Data Total",
            f"Hapus SELURUH DATA aplikasi {pkg}?\nData login dan pengaturan akan hilang seperti baru diinstal.",
            parent=self.root,
            icon="warning",
        ):
            try:
                self.run_adb_local(["shell", "pm", "clear", pkg], timeout=10)
                messagebox.showinfo("Selesai", "Data aplikasi dihapus total.", parent=self.root)
            except Exception as exc:
                self.show_error("Gagal", exc)

    def load_memory_packages_list(self):
        device_id = self.device.get().strip()
        if not device_id:
            return

        def _worker():
            try:
                output = self.run_adb(device_id, args=["shell", "pm", "list", "packages", "-3"], timeout=15)
                app_list = [(self.extract_app_name(l.replace("package:", "").strip()), l.replace("package:", "").strip()) for l in output.splitlines() if l.startswith("package:")]
                app_list.sort(key=lambda x: x[0].lower())
                self.root.after(0, lambda: [
                    [self.mem_tree.delete(i) for i in self.mem_tree.get_children()],
                    [self.mem_tree.insert("", "end", values=x) for x in app_list],
                    [self._fit_tree_to_width(self.mem_tree, weights=[160, 200])],
                ])
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def load_memory_details_for_selected(self):
        sel = self.mem_tree.selection()
        if not sel:
            return
        app_name, pkg = self.mem_tree.item(sel[0])["values"]
        

        def _worker():
            try:
                rows, raw = self.os_handler.parse_app_meminfo_friendly(self.device.get().strip(), pkg)

                def _update():
                    for item in self.mem_breakdown_tree.get_children():
                        self.mem_breakdown_tree.delete(item)
                    if rows:
                        for r in rows:
                            self.mem_breakdown_tree.insert("", "end", values=r)
                    else:
                        self.mem_breakdown_tree.insert("", "end", values=("Aplikasi Sedang Tidur", "0 MB", "Aplikasi belum aktif memakan RAM saat ini."))

                    self._fit_tree_to_width(self.mem_breakdown_tree, weights=[175, 80, 560])
                    self.raw_mem_box.delete("1.0", tk.END)
                    self.raw_mem_box.insert(tk.END, f"Raw Log Memori ({app_name}):\n{raw[:1500]}")

                self.root.after(0, _update)
            except Exception as exc:
                self.root.after(0, lambda: self.show_error("Gagal", exc))

        threading.Thread(target=_worker, daemon=True).start()

    def load_processes(self):
        if self.device.get().strip() and not self.is_fetching_proc:
            self.is_fetching_proc = True
            threading.Thread(target=self._fetch_processes_worker, daemon=True).start()

    def _fetch_processes_worker(self):
        device_id = self.device.get().strip()
        if device_id:
            try:
                procs, _ = self.os_handler.get_process_table(device_id)
                self.last_raw_processes = procs
                if procs:
                    self.root.after(0, self._smart_update_proc_tree, procs)
            finally:
                self.is_fetching_proc = False
        else:
            self.is_fetching_proc = False

    def change_process_priority(self):
        sel = self.proc_tree.selection()
        if not sel:
            return
        pid = self.proc_tree.item(sel[0])["values"][0]
        val = simpledialog.askinteger("Renice", f"PID {pid} — Nilai Nice (-20 s/d 19):", minvalue=-20, maxvalue=19, parent=self.root)
        if val is not None:
            self.run_adb_local(["shell", "renice", str(val), str(pid)], timeout=5)
            self.load_processes()

    def refresh_devices(self, silent=False):
        try:
            devices, unauthorized = get_adb_devices()
            self.device_combo["values"] = devices
            current_dev = self.device.get().strip()

            if devices:
                # Jika belum ada perangkat terpilih atau perangkat lama sudah dicabut
                if current_dev not in devices:
                    self._reset_device_state()
                    self.device.set(devices[0])
                    self.doc_device_context.set(f"Target Perangkat: {devices[0]} (Memuat info perangkat...)")
                    self.status.set(f"✅ Terhubung otomatis ke {devices[0]}.")
                    self.switch_page(getattr(self, "active_page", "Dashboard"))
            else:
                if current_dev != "" or self.dashboard_model.get() != "-":
                    self.device.set("")
                    self._reset_device_state()
                ios_now = detect_ios_devices()
                self.latest_metrics["ios_devices"] = ios_now
                if ios_now:
                    udid = ios_now[0].get("udid", "iOS Device")
                    self.doc_device_context.set(f"Target Perangkat: iPhone / iOS ({udid})")
                    self.status.set(f"✅ Perangkat iOS terdeteksi ({udid}).")
                elif unauthorized:
                    self.doc_device_context.set("Target Perangkat: Menunggu otorisasi USB Debugging di layar HP...")
                    self.status.set("⚠️ Perangkat belum diotorisasi. Izinkan 'USB Debugging' di layar HP.")
                else:
                    self.doc_device_context.set("Target Perangkat: Tidak ada perangkat terhubung...")
                    self.status.set("⚠️ Tidak ada HP terdeteksi. Silakan sambungkan kabel USB.")
        except Exception as exc:
            if not silent:
                self.show_error("Gagal", exc)

    def _reset_device_state(self):
        """Mengosongkan seluruh tampilan data & grafik ketika HP terputus."""
        self.is_polling = False
        self.static_specs_loaded_for = None
        self.current_fg_pkg = ""
        self.prev_cpu_total = 0
        self.prev_cpu_idle = 0
        self.prev_proc_ticks.clear()
        self.prev_gpu_flips = None
        self.prev_charge_uah = None
        self.last_est_ma = None
        self.prev_rx_bytes = None
        self.prev_tx_bytes = None
        self.total_session_bytes = 0
        self.prev_rx_bytes = None
        self.prev_tx_bytes = None
        self.prev_iface_bytes = None
        self.total_session_bytes = 0
        self.all_apps_cache.clear()
        self.last_raw_processes.clear()
        # Di dalam _reset_device_state(), tambahkan reset variabel QC:
        self.qc_serial_no.set("Belum dipindai (klik 'Cek Kelayakan HP Baru')")
        self.qc_build_info.set("-")
        self.qc_bootloader_state.set("-")
        self.qc_root_status.set("-")
        self.qc_battery_full_cap.set("-")
        self.qc_cameras_info.set("-")
        self.qc_sensors_info.set("-")
        self.qc_biometric_sim_info.set("-")
        self.qc_summary_verdict.set("Belum dicek")

        # Reset seluruh StringVar kembali ke "-"
        vars_to_reset = [
            self.dashboard_model, self.dashboard_chipset, self.dashboard_abi,
            self.dashboard_cores, self.dashboard_cpu_freq, self.dashboard_android,
            self.dashboard_sec_patch, self.dashboard_kernel, self.dashboard_uptime,
            self.dashboard_ram, self.dashboard_ram_free, self.dashboard_ram_cached,
            self.dashboard_swap, self.dashboard_gpu, self.dashboard_gpu_freq,
            self.dashboard_resolution, self.dashboard_density, self.dashboard_refresh_rate,
            self.dashboard_storage, self.dashboard_storage_fs, self.dashboard_battery_level,
            self.dashboard_battery_cap, self.dashboard_battery_temp, self.dashboard_battery_health,
            self.dashboard_battery_status, self.dashboard_battery_volt, self.dashboard_battery_curr,
            self.dashboard_soc_temp, self.live_screen_state, self.live_orientation,
            self.live_foreground_app, self.net_operator_ssid, self.net_signal,
            self.net_gen, self.net_local_ip, self.net_dns,
        ]
        for var in vars_to_reset:
            var.set("-")

        self.dashboard_connection.set("Tidak Terhubung (Menunggu perangkat HP...)")
        self.dashboard_power_saver.set("Nonaktif")
        self.net_conn_type.set("Tidak Terhubung / Offline")
        self.net_speed_dl.set("0 KB/s")
        self.net_speed_ul.set("0 KB/s")
        self.net_total_quota.set("0 MB")
        self.net_ping_result.set("Sambungkan HP terlebih dahulu untuk tes ping")

        # Kosongkan semua tabel Treeview
        for tree_name in ("app_tree", "proc_tree", "mem_tree", "mem_breakdown_tree", "fm_tree"):
            if hasattr(self, tree_name):
                tree = getattr(self, tree_name)
                for item in tree.get_children():
                    tree.delete(item)

        # Nolkan seluruh grafik Sparkline
        for chart_name in (
            "cpu_sparkline", "mem_sparkline", "gpu_sparkline",
            "drive_sparkline", "net_dl_sparkline", "net_ul_sparkline", "bat_sparkline"
        ):
            if hasattr(self, chart_name):
                chart = getattr(self, chart_name)
                chart.data = deque([0.0] * chart.data.maxlen, maxlen=chart.data.maxlen)
                chart.redraw()
        
        # Reset halaman Dokter HP ke kondisi awal saat perangkat dicabut
        self.diagnosis_executed = False
        self.active_prescriptions.clear()
        if hasattr(self, "is_diagnosing") and self.is_diagnosing:
            self._stop_diag_animation(success=False)

        self.doc_health_score.set("Belum Didiagnosa")
        self.doc_device_context.set("Target Perangkat: Tidak ada perangkat terhubung...")
        self.doc_verdict_title.set("Siap Melakukan Diagnosa Perangkat")
        self.doc_verdict_desc.set(
            "Perangkat terputus. Sambungkan kembali HP via USB (aktifkan USB Debugging), lalu tekan '🩺 Mulai Diagnosa HP Sekarang'."
        )
        self.doc_primary_btn_text.set("🩺 Mulai Diagnosa HP Sekarang")

        if hasattr(self, "doc_cards_container"):
            for child in self.doc_cards_container.winfo_children():
                child.destroy()
            self.doc_finding_cards.clear()

        if hasattr(self, "sec_report_box"):
            self.sec_report_box.configure(state="normal")
            self.sec_report_box.delete("1.0", "end")
            self.sec_report_box.configure(state="disabled")

        if hasattr(self, "doc_results_container"):
            self.doc_results_container.pack_forget()

        self._refresh_active_scroll()
    
    # Handler seleksi seret (drag) & operasi file/backup di File Manager:
    def _on_fm_press_start(self, event):
        row_id = self.fm_tree.identify_row(event.y)
        if row_id:
            self.drag_selecting = True
            self.drag_anchor_item = row_id

    def _on_fm_drag_select(self, event):
        if not self.drag_selecting or not self.drag_anchor_item:
            return
        curr_row = self.fm_tree.identify_row(event.y)
        if not curr_row:
            return
        children = list(self.fm_tree.get_children())
        if self.drag_anchor_item in children and curr_row in children:
            i1 = children.index(self.drag_anchor_item)
            i2 = children.index(curr_row)
            lo, hi = min(i1, i2), max(i1, i2)
            self.fm_tree.selection_set(children[lo:hi + 1])

    def _on_fm_press_end(self, _event):
        self.drag_selecting = False
        self.drag_anchor_item = None

    def _get_backup_root_dir(self):
        b_dir = os.path.join(os.path.expanduser("~"), "Downloads", "DroidPulse_Backup")
        os.makedirs(b_dir, exist_ok=True)
        return b_dir

    def pull_selected_android_items(self):
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat HP terlebih dahulu.", parent=self.root)
            return
        sel = self.fm_tree.selection()
        if not sel:
            messagebox.showwarning("Pilih Item", "Pilih 1 atau beberapa file/folder di tabel terlebih dahulu.", parent=self.root)
            return

        dest_dir = filedialog.askdirectory(title="Pilih Folder Tujuan di Laptop", initialdir=self._get_backup_root_dir(), parent=self.root)
        if not dest_dir:
            return

        curr_dir = self.current_android_path.get().rstrip("/") or "/sdcard"
        items_to_pull = [(self.fm_tree.item(i)["values"][0], self.fm_tree.item(i)["values"][1]) for i in sel]
        self.status.set(f"📥 Menarik {len(items_to_pull)} item terpilih ke laptop...")

        def _worker():
            ok_cnt = 0
            err_list = []
            for ftype, name in items_to_pull:
                remote_p = f"{curr_dir}/{name}"
                local_p = os.path.join(dest_dir, name)
                try:
                    if "Folder" in ftype:
                        os.makedirs(local_p, exist_ok=True)
                        run_adb_cmd(device_id, args=["pull", f"{remote_p}/.", local_p], timeout=240)
                    else:
                        run_adb_cmd(device_id, args=["pull", remote_p, local_p], timeout=180)
                    ok_cnt += 1
                except Exception as exc:
                    err_list.append(f"{name}: {exc}")

            def _done():
                self.status.set(f"✅ Selesai menarik {ok_cnt}/{len(items_to_pull)} item terpilih.")
                msg = f"Berhasil menarik {ok_cnt} dari {len(items_to_pull)} item ke:\n{dest_dir}"
                if err_list:
                    msg += "\n\nKendala:\n" + "\n".join(err_list[:8])
                messagebox.showinfo("Hasil Tarik Item Terpilih", msg, parent=self.root)

            self.root.after(0, _done)

        threading.Thread(target=_worker, daemon=True).start()

    def pull_selected_folders_content(self):
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat HP terlebih dahulu.", parent=self.root)
            return
        sel = self.fm_tree.selection()
        if not sel:
            messagebox.showwarning("Pilih Folder", "Pilih folder yang ingin diambil seluruh isinya.", parent=self.root)
            return

        folders = [self.fm_tree.item(i)["values"][1] for i in sel if "Folder" in str(self.fm_tree.item(i)["values"][0])]
        if not folders:
            messagebox.showwarning("Bukan Folder", "Item terpilih bukan folder. Gunakan 'Tarik Terpilih ke Laptop' untuk file.", parent=self.root)
            return

        dest_dir = filedialog.askdirectory(title="Pilih Folder Tujuan di Laptop", initialdir=self._get_backup_root_dir(), parent=self.root)
        if not dest_dir:
            return

        curr_dir = self.current_android_path.get().rstrip("/") or "/sdcard"
        self.status.set(f"📁 Mengambil seluruh isi {len(folders)} folder terpilih...")

        def _worker():
            ok_cnt = 0
            err_list = []
            for fname in folders:
                remote_folder = f"{curr_dir}/{fname}"
                local_folder = os.path.join(dest_dir, fname)
                os.makedirs(local_folder, exist_ok=True)
                try:
                    run_adb_cmd(device_id, args=["pull", f"{remote_folder}/.", local_folder], timeout=300)
                    ok_cnt += 1
                except Exception as exc:
                    err_list.append(f"{fname}: {exc}")

            def _done():
                self.status.set(f"✅ Selesai mengambil isi {ok_cnt}/{len(folders)} folder.")
                msg = f"Seluruh isi folder yang dapat diakses telah disalin ke:\n{dest_dir}"
                if err_list:
                    msg += "\n\nBeberapa item/sub-folder terkendala:\n" + "\n".join(err_list[:8])
                messagebox.showinfo("Hasil Ambil Isi Folder", msg, parent=self.root)

            self.root.after(0, _done)

        threading.Thread(target=_worker, daemon=True).start()

    def pull_all_user_data(self):
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat HP terlebih dahulu.", parent=self.root)
            return

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target_root = os.path.join(self._get_backup_root_dir(), f"Data_Pengguna_{device_id}_{stamp}")
        os.makedirs(target_root, exist_ok=True)
        self.status.set("📦 Mengambil semua data pengguna (Foto, Video, Dokumen, Download, dll.)...")

        def _worker():
            pulled_ok = []
            skipped_or_err = []
            try:
                top_entries = self.os_handler.list_sdcard_top_entries(device_id)
                system_or_app_folders = {"Android"}
                for name in top_entries:
                    if name in system_or_app_folders:
                        continue
                    remote_p = f"/sdcard/{name}"
                    local_p = os.path.join(target_root, name)
                    try:
                        run_adb_cmd(device_id, args=["pull", remote_p, local_p], timeout=300)
                        pulled_ok.append(name)
                    except Exception as exc:
                        skipped_or_err.append(f"{name}: {exc}")

                try:
                    media_out = os.path.join(target_root, "Android_media")
                    os.makedirs(media_out, exist_ok=True)
                    run_adb_cmd(device_id, args=["pull", "/sdcard/Android/media/.", media_out], timeout=240)
                    pulled_ok.append("Android/media")
                except Exception:
                    pass
            except Exception as exc:
                skipped_or_err.append(f"Daftar /sdcard: {exc}")

            def _done():
                self.status.set(f"✅ Selesai mengambil {len(pulled_ok)} kelompok data pengguna.")
                summary = (
                    f"Data pengguna tersimpan di:\n{target_root}\n\n"
                    f"Berhasil diambil ({len(pulled_ok)}): {', '.join(pulled_ok[:15]) or '-'}"
                )
                if skipped_or_err:
                    summary += f"\n\nCatatan/Lewati ({len(skipped_or_err)}): " + "; ".join(skipped_or_err[:5])
                messagebox.showinfo("Ambil Semua Data HP (Non-Bawaan)", summary, parent=self.root)

            self.root.after(0, _done)

        threading.Thread(target=_worker, daemon=True).start()

    def pull_all_device_data_including_built_in(self):
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat HP terlebih dahulu.", parent=self.root)
            return

        if not messagebox.askyesno(
            "Konfirmasi Ambil Keseluruhan Data",
            "Ini akan menarik seluruh isi penyimpanan /sdcard (termasuk folder Android/media & Android/obb bila diizinkan OS) ke laptop.\n"
            "Proses dapat memakan waktu tergantung ukuran data. Lanjutkan?",
            parent=self.root,
        ):
            return

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target_root = os.path.join(self._get_backup_root_dir(), f"Keseluruhan_Data_{device_id}_{stamp}")
        os.makedirs(target_root, exist_ok=True)
        self.status.set("🗄️ Sedang menarik keseluruhan data perangkat ke laptop...")

        def _worker():
            pulled_ok = []
            restricted = []
            try:
                top_entries = self.os_handler.list_sdcard_top_entries(device_id)
                for name in top_entries:
                    remote_p = f"/sdcard/{name}"
                    local_p = os.path.join(target_root, name)
                    try:
                        run_adb_cmd(device_id, args=["pull", remote_p, local_p], timeout=600)
                        pulled_ok.append(name)
                    except Exception as exc:
                        restricted.append(f"{name} ({str(exc).splitlines()[0] if str(exc) else 'akses terbatas'})")

                for extra_dir in ("/sdcard/Android/media", "/sdcard/Android/obb"):
                    sub_name = "Android_" + os.path.basename(extra_dir)
                    local_sub = os.path.join(target_root, sub_name)
                    try:
                        os.makedirs(local_sub, exist_ok=True)
                        run_adb_cmd(device_id, args=["pull", f"{extra_dir}/.", local_sub], timeout=600)
                        pulled_ok.append(extra_dir)
                    except Exception:
                        restricted.append(f"{extra_dir} (dibatasi Android/SELinux)")
            except Exception as exc:
                restricted.append(str(exc))

            def _done():
                self.status.set(f"✅ Selesai menarik keseluruhan data ({len(pulled_ok)} bagian).")
                msg = (
                    f"Folder backup keseluruhan:\n{target_root}\n\n"
                    f"Berhasil ditarik ({len(pulled_ok)}): {', '.join(pulled_ok) or '-'}"
                )
                if restricted:
                    msg += "\n\nDibatasi sistem/izin HP:\n• " + "\n• ".join(restricted[:10])
                messagebox.showinfo("Hasil Ambil Keseluruhan Data", msg, parent=self.root)

            self.root.after(0, _done)

        threading.Thread(target=_worker, daemon=True).start()
    
    def start_mirroring(self):
        if self.device.get():
            subprocess.Popen(["scrcpy", "-s", self.device.get()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def start_mirroring_screen_off(self):
        if self.device.get():
            subprocess.Popen(["scrcpy", "-s", self.device.get(), "--turn-screen-off"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def lock_screen(self):
        try:
            self.run_adb_local(["shell", "input", "keyevent", "26"], timeout=5)
            self.status.set("🔒 Perintah kunci layar dikirim.")
        except Exception as exc:
            self.show_error("Gagal Mengunci Layar", exc)

    def wake_screen(self):
        try:
            self.run_adb_local(["shell", "input", "keyevent", "224"], timeout=5)
            self.status.set("💡 Perintah bangunkan layar dikirim.")
        except Exception as exc:
            self.show_error("Gagal Membangunkan Layar", exc)

    def start_timer(self):
        try:
            mins = int(self.minutes.get())
            if not (1 <= mins <= 1440):
                raise ValueError
        except ValueError:
            messagebox.showwarning("Peringatan", "Masukkan angka 1 - 1440 menit.", parent=self.root)
            return
        self.stop_timer()
        self.timer_running = True
        self.timer_start = time.monotonic()
        self.timer_limit = mins * 60
        self._tick_timer()

    def stop_timer(self):
        self.timer_running = False
        if self.timer_job:
            self.root.after_cancel(self.timer_job)
            self.timer_job = None
        self.timer_label.configure(text="00:00")

    def _tick_timer(self):
        if not self.timer_running:
            return
        rem = max(0, self.timer_limit - int(time.monotonic() - self.timer_start))
        self.timer_label.configure(text=f"{rem // 60:02d}:{rem % 60:02d}")
        if rem <= 0:
            self.stop_timer()
            self.lock_screen()
            messagebox.showwarning("Waktu Habis", "Timer selesai. Layar HP dikunci.", parent=self.root)
            return
        self.timer_job = self.root.after(1000, self._tick_timer)

    def toggle_wifi_connection(self):
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat HP terlebih dahulu.", parent=self.root)
            return
        state = simpledialog.askstring(
            "Wi-Fi",
            "Ketik 'on' untuk menyalakan atau 'off' untuk mematikan Wi-Fi:",
            parent=self.root,
        )
        if state and state.strip().lower() in ("on", "off", "enable", "disable"):
            try:
                raw = state.strip().lower()
                adb_arg = "enable" if raw in ("on", "enable") else "disable"
                self.run_adb_local(["shell", "svc", "wifi", adb_arg], timeout=5)
                self.status.set(f"📶 Wi-Fi HP diatur ke {'ON' if adb_arg == 'enable' else 'OFF'}.")
            except Exception as exc:
                self.show_error("Gagal Mengubah Wi-Fi", exc)

    def toggle_data_connection(self):
        device_id = self.device.get().strip()
        if not device_id:
            messagebox.showwarning("Peringatan", "Pilih perangkat HP terlebih dahulu.", parent=self.root)
            return
        state = simpledialog.askstring(
            "Paket Data",
            "Ketik 'on' untuk menyalakan atau 'off' untuk mematikan Paket Data:",
            parent=self.root,
        )
        if state and state.strip().lower() in ("on", "off", "enable", "disable"):
            try:
                raw = state.strip().lower()
                adb_arg = "enable" if raw in ("on", "enable") else "disable"
                self.run_adb_local(["shell", "svc", "data", adb_arg], timeout=5)
                self.status.set(f"📡 Paket Data HP diatur ke {'ON' if adb_arg == 'enable' else 'OFF'}.")
            except Exception as exc:
                self.show_error("Gagal Mengubah Paket Data", exc)

    def on_close(self):
        self.stop_timer()
        self.logcat_running = False
        self.touch_running = False
        self.is_recording = False
        for proc in (self.logcat_proc, self.touch_proc, self.recording_proc):
            if proc:
                try:
                    proc.terminate()
                except Exception:
                    pass
        self.root.destroy()


def main():
    root = tk.Tk()
    RemoteControlApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()



# DroidPulse Studio

Aplikasi desktop berbasis Python (`tkinter`) untuk pemantauan telemetri real-time, diagnosa kesehatan perangkat, dan kendali jarak jauh Android melalui **Android Debug Bridge (ADB)** (serta deteksi informasi dasar perangkat iOS/iPadOS via `libimobiledevice`).

## Fitur Utama

* **🩺 Dokter HP & Solusi 1-Klik:** Diagnosa menyeluruh kondisi perangkat secara real-time (skor kesehatan, suhu baterai/SoC, beban RAM/CPU, ruang penyimpanan, cache & file tersembunyi `.*`, serta indikator keamanan seperti proxy global, port ADB jaringan, aksesibilitas, dan *device admin*) lengkap dengan perbaikan otomatis 1-klik.
* **🧠 Processor & Spesifikasi Lengkap (QC HP Baru):** Grafik beban CPU real-time, frekuensi inti, suhu SoC, *uptime*, spesifikasi hardware/OS, serta fitur **Cek Kelayakan HP Baru (QC)** untuk memeriksa *serial number*, status *bootloader / verified boot*, status *root*, kamera, sensor, dan biometrik.
* **💾 Manajemen Memori (RAM & Swap/ZRAM):** Grafik penggunaan memori, rincian kapasitas RAM terpakai/tersedia/cache dan Swap/ZRAM, analisis rincian memori per aplikasi dalam satuan MB (`dumpsys meminfo`), penutupan paksa aplikasi, dan pembersihan cache.
* **🎮 GPU & Spesifikasi Layar:** Pemantauan aktivitas GPU (beban driver kernel, laju interupsi hardware GPU, atau *frame flips* / komposisi layer), resolusi layar, kepadatan piksel (DPI), *refresh rate*, dan orientasi layar.
* **💿 Storage & File Manager HP:** Grafik penggunaan penyimpanan internal, penjelajahan folder `/sdcard`, seleksi seret (*drag-select*) multi-file/folder, tarik banyak item sekaligus, pencadangan (*backup*) data pengguna maupun keseluruhan data perangkat ke komputer, unggah file (`adb push`), serta penghapusan aman.
* **📶 Monitor Internet & Jaringan:** Deteksi jenis koneksi aktif (Wi-Fi atau paket data seluler), nama operator/SSID, kekuatan sinyal (dBm), IP lokal, DNS, grafik kecepatan *download* dan *upload* real-time, kontrol Wi-Fi/data, serta uji latensi *ping* ke `8.8.8.8`.
* **🔋 Battery & Kontrol Daya HP:** Grafik level baterai, kapasitas mAh, status pengisian, kesehatan baterai, tegangan, pengukuran/estimasi arus (mA), peringatan suhu tinggi (*thermal guard* > 42°C), mode hemat daya, kecerahan layar, kunci/bangunkan layar, *restart*, dan *shutdown*.
* **📦 Apps & Kontrol:** Pencarian cepat aplikasi pihak ketiga, rincian paket (`dumpsys package`), hibernasi/bangunkan aplikasi latar belakang, paksa berhenti, hapus cache, hapus data, dan instalasi APK.
* **⚡ Processes (PM RT):** Daftar proses aktif real-time dari `/proc` beserta sorotan aplikasi aktif di layar (*foreground*), filter pencarian, perubahan prioritas (*renice*), dan penghentian proses (*kill*).
* **🔗 Interaksi 2 Arah & Media:** Ambil *screenshot*, rekam layar (`.mp4`) dan tarik ke komputer, kirim teks ke kolom aktif di HP, pantau *event* sentuhan/tombol layar, luncurkan `scrcpy` (normal atau *turn-screen-off*), tombol navigasi/*swipe*, serta timer pengunci layar otomatis.
* **📜 Logcat & Shell Automation:** *Live streaming* `logcat` dengan filter kata kunci dan ekspor log ke berkas teks, serta eksekusi perintah `adb shell` kustom maupun *trim cache* dan cek IP cepat.
* **🌓 Tema Gelap & Terang:** Mendukung peralihan tema antarmuka *dark mode* dan *light mode*.

## Struktur Proyek

* `adb_helper.py` — Pembungkus perintah ADB berbasis teks, biner, *streaming* proses (`Popen`), serta deteksi perangkat Android & iOS (`idevice_id`/`ideviceinfo`).
* `os_features.py` — Kelas `OSFeaturesHandler` untuk mengambil spesifikasi statis, *snapshot* telemetri dinamis, pemindaian mendalam Dokter HP, memori/proses/jaringan/baterai, serta kontrol sistem.
* `android_remote_control.py` — Kelas `RemoteControlApp` beserta komponen UI (`AreaSparkline`, `ScrollableFrame`), loop pemantauan real-time, dan alur interaksi pengguna.
* `droidpulse-studio_1.0.0_all/` — Struktur direktori *packaging* untuk membangun paket instalasi `.deb` Debian/Ubuntu.

## Prasyarat

1. **Python 3.x** dengan modul standar `tkinter` (`python3-tk`).
2. **Android SDK Platform-Tools (`adb`)** tersedia di `PATH` sistem.
3. **scrcpy** (opsional) untuk fitur *screen mirroring* dari menu interaksi.
4. **Perangkat Android** dengan **USB Debugging** diaktifkan dan izin otorisasi komputer disetujui di layar HP.

## Cara Instalasi & Menjalankan

### Opsi 1: Instalasi via Paket `.deb` (Debian / Ubuntu / Linux Mint)

Unduh file `droidpulse-studio_1.0.0_all.deb` dari halaman [**Releases**](../../releases), lalu instal melalui terminal agar seluruh dependensi otomatis terpasang:

```bash
sudo apt install ./droidpulse-studio_1.0.0_all.deb

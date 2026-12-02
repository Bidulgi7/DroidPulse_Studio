# DroidPulse Studio

Aplikasi desktop berbasis Python (`tkinter`) untuk pemantauan telemetri real-time dan kendali jarak jauh perangkat Android melalui **Android Debug Bridge (ADB)**.

## Fitur Utama

* **Processor & Spesifikasi Perangkat:** Grafik beban CPU real-time, frekuensi inti CPU, suhu prosesor (SoC), waktu nyala (*uptime*), serta spesifikasi hardware dan sistem operasi (versi Android, *security patch*, kernel, arsitektur ABI).
* **Manajemen Memori (RAM & Swap/ZRAM):** Grafik penggunaan memori, rincian kapasitas RAM terpakai/tersedia/cache dan Swap/ZRAM, analisis rincian memori per aplikasi (`dumpsys meminfo`), penutupan paksa aplikasi, dan pembersihan cache.
* **GPU & Spesifikasi Layar:** Pemantauan aktivitas GPU (beban driver kernel, laju interupsi hardware GPU, atau *frame flips* / komposisi layer), resolusi layar, kepadatan piksel (DPI), *refresh rate*, dan orientasi layar.
* **Storage & File Manager HP:** Grafik penggunaan penyimpanan internal, penjelajahan folder `/sdcard`, unggah file ke HP (`adb push`), unduh file ke komputer (`adb pull`), penghapusan file/folder dengan perlindungan direktori sistem, dan pembersihan cache.
* **Monitor Internet & Jaringan:** Deteksi jenis koneksi aktif (Wi-Fi atau paket data seluler), nama operator/SSID, kekuatan sinyal, IP lokal, DNS, grafik kecepatan *download* dan *upload* real-time, kontrol Wi-Fi/data, serta uji latensi *ping* ke `8.8.8.8`.
* **Battery & Kontrol Daya HP:** Grafik level baterai, kapasitas mAh, status pengisian, kesehatan baterai, tegangan, estimasi/pengukuran arus (mA), suhu baterai, peringatan suhu tinggi (*thermal guard*), mode hemat daya, kecerahan layar, kunci/bangunkan layar, *restart*, dan *shutdown*.
* **Apps & Kontrol:** Pencarian cepat aplikasi pihak ketiga, rincian paket (`dumpsys package`), hibernasi/bangunkan aplikasi latar belakang, paksa berhenti, hapus cache, hapus data, dan instalasi APK.
* **Processes (PM RT):** Daftar proses aktif real-time dari `/proc`, filter pencarian, perubahan prioritas (*renice*), dan penghentian proses (*kill*).
* **Interaksi 2 Arah & Media:** Ambil *screenshot*, rekam layar (`.mp4`) dan tarik ke komputer, kirim teks ke kolom aktif di HP, tarik *clipboard* HP, pantau *event* sentuhan/tombol layar, luncurkan `scrcpy` (normal atau *turn-screen-off*), tombol navigasi/*swipe*, serta timer pengunci layar otomatis.
* **Logcat & Shell Automation:** *Live streaming* `logcat` dengan filter kata kunci dan ekspor log ke berkas teks, serta eksekusi perintah `adb shell` kustom maupun *trim cache* dan cek IP cepat.
* **Tema Gelap & Terang:** Mendukung peralihan tema antarmuka *dark mode* dan *light mode*.

## Struktur Proyek

* `adb_helper.py` — Pembungkus perintah ADB berbasis teks, biner, *streaming* proses (`Popen`), dan deteksi status perangkat.
* `os_features.py` — Kelas `OSFeaturesHandler` untuk mengambil spesifikasi statis, *snapshot* telemetri dinamis, informasi memori/proses/jaringan/baterai, serta aksi kontrol Android.
* `android_remote_control.py` — Kelas `RemoteControlApp` beserta komponen UI (`AreaSparkline`, `ScrollableFrame`), loop pemantauan latar belakang, dan alur interaksi pengguna.

## Prasyarat

1. **Python 3.x** dengan modul standar `tkinter` terpasang.
2. **Android SDK Platform-Tools (`adb`)** tersedia di `PATH` sistem.
3. **scrcpy** (opsional) jika ingin menggunakan fitur *screen mirroring* dari menu interaksi.
4. **Perangkat Android** dengan **USB Debugging** diaktifkan dan izin otorisasi komputer disetujui di layar HP.

## Cara Menjalankan

```bash
# 1. Clone repositori
git clone <URL-REPOSITORI-ANDA>
cd <NAMA-FOLDER-REPOSITORI>

# 2. Pastikan perangkat Android terdeteksi oleh ADB
adb devices

# 3. Jalankan aplikasi
python3 android_remote_control.py

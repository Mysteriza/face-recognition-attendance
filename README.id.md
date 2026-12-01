# Face ID Kiosk: absensi lokal di papan kecil

[English](README.md) | **Bahasa Indonesia**

> **Proyek belajar.** Dibuat untuk mempelajari pengenalan wajah dan aturan absensi.
> Ini bukan produk, bukan sertifikasi penggajian atau keputusan disiplin, dan bukan
> pengganti absensi yang diawasi.

Satu kiosk layar penuh untuk Raspberry Pi 4 dengan RAM 4 GB. Kamera mengawasi pintu,
satu wajah dikonfirmasi pada satu waktu, dan pegawai menekan CHECK-IN atau CHECK-OUT.
Semua berjalan di mesin ini: tanpa cloud, tanpa akun, tanpa jaringan setelah model wajah
diunduh sekali.

## Tangkapan layar

Tangkapan kiosk membiarkan kamera idle agar tidak ada wajah yang tampil. Layar admin
memakai nama dan baris absensi fiktif.

![Layar awal kiosk](screenshots/kiosk.png)

![Menu admin](screenshots/admin-menu.png)

![Gerbang PIN](screenshots/admin-pin.png)

![Daftar hadir](screenshots/admin-attendance.png)

![Input manual](screenshots/admin-manual.png)

![Registrasi wajah](screenshots/admin-enrollment.png)

## Kemampuan

- **Pengenalan sebelum klik.** Kamera memindai terus-menerus dan memberi nama serta
  confidence pada wajah. CHECK-IN atau CHECK-OUT menyiapkan penyimpanan otomatis; lebih
  dari satu wajah berarti tidak ada yang disimpan, dan tombol aktif untuk orang berikutnya.
- **Kompensasi keterlambatan.** Jam kerja bawaan 09:00 sampai 17:00 dengan toleransi 10
  menit, jadi batas check-in 09:10. Masuk 09:20 mencatat telat 10 menit dan kiosk
  menolak check-out sebelum 17:10.
- **Tanpa duplikat.** Check-in dan check-out masing-masing ditulis sekali per hari.
  Percobaan kedua menampilkan jam yang sudah tercatat.
- **Admin di balik PIN.** Menu admin mendaftarkan wajah, membuka daftar hadir, dan
  menulis absensi manual dengan alasan wajib. Baris yang dipilih disorot hijau; satu baris
  bisa diedit, satu atau banyak baris bisa dihapus. Check-out lebih awal memerlukan
  override admin dan masuk audit.
- **Penyimpanan lokal terenkripsi.** Nama, embedding wajah, catatan absensi, dan hash PIN
  admin dienkripsi dengan AES-GCM. Kunci database dan setiap salinannya hanya untuk
  pemilik.
- **Dirancang untuk perangkat lemah.** Board 4 GB memakai profil `sbc`: detektor 256
  piksel, satu thread inference, deteksi tiap frame keempat, kamera 20 FPS, dan thread
  ONNX Runtime yang tidur alih-alih berputar di antara frame.

## Cara kerja

1. Admin membuka ADMIN, memasukkan PIN, lalu mendaftarkan orang dengan lima pose
   terpandu dan diagram kepala bergerak untuk setiap pose. Tidak ada foto yang disimpan.
2. Kamera memindai terus-menerus dan kotak mengikuti setiap wajah, bahkan sebelum
   tombol ditekan.
3. Pegawai menekan CHECK-IN atau CHECK-OUT, lalu kiosk menyiapkan penyimpanan. Saat
   tepat satu wajah terkonfirmasi, baris ditulis otomatis dan tombol aktif lagi untuk
   orang berikutnya. Duplikat, check-out terlalu awal, atau foto menampilkan pesan yang
   jelas tanpa menulis data.
4. Hasil tampil enam detik saat kamera idle, lalu layar kembali ke keadaan awal.

Dashboard desktop yang dulu ada di proyek ini sudah dihapus. Kiosk adalah satu-satunya
GUI.

## Mulai cepat

```bash
python main.py
```

Di Linux, macOS, dan Raspberry Pi gunakan `python3 main.py`.

Jalan pertama memeriksa versi Python dan platform, membuat `.venv`, memasang dependency
yang dipin (sekitar 200 MB), mengunduh model wajah (sekitar 120 MB, sekali), membuat
kunci enkripsi, database, dan settings, lalu membuka kiosk. Internet hanya dibutuhkan
sekali; setelah itu aplikasi terbuka dalam beberapa detik.

`.venv` yang rusak atau disalin dari mesin lain akan diperbaiki atau dibuat ulang.
`install.py` tetap tersedia untuk setup eksplisit. Satu-satunya paket sistem yang mungkin
Anda perlukan adalah paket `venv`, lihat di bawah.

## Instalasi per sistem

Anda perlu Python 3.11 sampai 3.14 dan webcam. Python 3.15 belum didukung karena build
ONNX Runtime yang dipin belum punya wheel-nya; gunakan 3.12 atau 3.13.

### Windows 10 dan 11

Pasang Python 3.12 atau 3.13 dari [python.org](https://www.python.org/downloads/) dan
centang **Add python.exe to PATH**. Buka PowerShell di folder proyek, lalu:

```powershell
python main.py
```

Kalau `python` tidak ditemukan, pakai `py -3.12 main.py`. Izinkan kamera di
**Settings > Privacy > Camera**. Tidak perlu membuat virtualenv atau membuka terminal
administrator.

### Linux

Ubuntu dan Debian:

```bash
sudo apt update && sudo apt install python3 python3-venv
python3 main.py
```

Fedora: `sudo dnf install python3`, lalu `python3 main.py`. Kalau `python3 --version`
menunjukkan 3.15 atau lebih baru, panggil interpreter yang didukung, misalnya
`python3.12 main.py`.

### macOS

Pasang Python 3.12 atau 3.13 dari [python.org](https://www.python.org/downloads/) atau
dengan `brew install python@3.13`, lalu jalankan `python3 main.py`. Izinkan akses kamera
saat macOS meminta. Kalau Homebrew tidak terhubung sebagai `python3`, gunakan
`python3.13 main.py`.

### Raspberry Pi 4

Gunakan **Raspberry Pi OS Trixie 64-bit**, yang membawa Python 3.13:

```bash
sudo apt update && sudo apt install python3-venv
python3 main.py
```

Board otomatis memakai profil `sbc`. Hapus `settings.json` saat memindahkan proyek dari
mesin lain. Aktifkan network time atau pasang RTC, gunakan power supply dan pendingin
yang baik, dan utamakan SSD USB untuk database.

Agar jalan saat login, salin `deploy/faceid-kiosk.service` ke `~/.config/systemd/user/`,
perbaiki dua path di dalamnya, lalu jalankan
`systemctl --user enable --now faceid-kiosk.service`.

### Kalau setup berhenti

| Gejala | Yang dilakukan |
| --- | --- |
| `python` tidak ditemukan | Pasang Python, atau gunakan `py -3.12 main.py` di Windows |
| Python 3.15 atau lebih baru | Jalankan `python3.12 main.py` atau interpreter didukung lain |
| `No module named venv` | Debian/Ubuntu/Pi: `sudo apt install python3-venv` |
| Unduhan gagal | Periksa jaringan, lalu jalankan `python main.py` lagi |
| Kamera tidak terbuka | Tutup aplikasi kamera lain dan periksa izin kamera OS |

## Menjalankan

```bash
python main.py
```

`python main.py kiosk` adalah perintah yang sama. Layar mulai dengan kedua tombol siap.
Tekan CHECK-IN, berdiri di depan kamera, dan tunggu penyimpanan otomatis. Hijau berarti
tersimpan, kuning berarti peringatan atau duplikat, dan merah berarti ditolak. Layar
menampilkan wajah yang terlihat, progres pencocokan, dan alasan yang jelas. Tekan BATAL
untuk berhenti; mode aktif batal sendiri setelah 30 detik agar tidak siap untuk orang salah.

Pertama kali admin menekan ADMIN, layar meminta PIN enam digit. Anda bisa menyiapkannya
sebelum menjalankan:

```bash
FACEID_ADMIN_PIN=123456 python main.py
```

PIN disimpan sebagai hash scrypt terenkripsi di tabel `admin_credentials`. Lima
percobaan salah mengunci keypad selama satu menit, lockout bertahan setelah restart, dan
menu admin terkunci sendiri setelah dua menit tanpa aktivitas.

Lupa PIN:

```bash
python main.py admin-pin --reset
```

Menu admin mencakup daftar hadir, input manual, registrasi wajah, bahasa, dan keluar.
Klik satu baris untuk menyorotnya, lalu Edit baris. Pakai Ctrl+klik, Shift+klik, atau
Pilih semua untuk menandai beberapa baris, lalu Hapus N baris menghapusnya sekaligus.
Klik dua kali membuka editor. Ekspor, edit, dan hapus semuanya masuk audit.
Ganti bahasa dari ADMIN > Ganti bahasa / Language. Daftar dapat mengekspor CSV dan
menghapus baris yang salah; keduanya masuk audit.

### Perintah perawatan

```bash
python main.py status
python main.py attendance
python main.py attendance --export --start 2026-11-01 --end 2026-11-30
python main.py list
python main.py deactivate 003
python main.py delete 003
python main.py backup
python main.py audit
python main.py providers
python main.py benchmark
```

### Menghentikan aplikasi

Dari terminal tekan `Ctrl+C`. Kiosk menanganinya dan menutup dengan bersih. `Ctrl+Q`
juga menutup jendela. Di systemd gunakan `systemctl --user stop faceid-kiosk`. Menu admin
hanya mengunci menu, bukan menghentikan aplikasi.

Tidak ada layar pengaturan. Nilai efektif ditampilkan oleh `python main.py settings`;
ubah di `settings.json` (override sparse) atau `config.yaml` (default bawaan). Kamera,
detektor, dan jam kerja ada di sana.

## Lokasi file

| Path | Isi |
| --- | --- |
| `database/face_database.db` | Identitas, embedding, absensi, PIN, audit |
| `database/face_key.bin` | Kunci untuk membuka nilai terenkripsi |
| `models/buffalo_s/` | Model wajah |
| `settings.json` | Override konfigurasi Anda |
| `deploy/` | Unit systemd user |

Simpan salinan kunci di tempat lain, misalnya USB. Salinan database tanpa kunci tidak
bisa dibaca, dan tidak ada jalan kembali: semua wajah harus didaftarkan ulang.

## Batasan yang perlu diketahui

- **Pemeriksaan foto bukan sertifikasi.** Ia menangkap foto datar atau gambar diam di
  layar saat wajah bergerak. Ia tidak menangkap video replay, masker, atau orang yang
  tidak bergerak sama sekali.
- **Persentase kemiripan bukan probabilitas.** Angka itu membandingkan pengukuran di
  ruang embedding.
- **Absensi memercayai jam mesin.** Pi tanpa NTP atau RTC akan bergeser.
- **Satu baris per hari.** Check-out lewat tengah malam masuk ke hari berikutnya; shift
  malam memerlukan input manual admin.
- **PIN admin adalah kunci layar.** Ia menghalangi orang lewat, bukan orang yang punya
  kunci atau menjalankan kode sebagai user yang sama.
- **Kehilangan kunci berarti kehilangan data.**
- **Satu kamera per program.** Dua proses kiosk tidak bisa berbagi satu kamera.

## Pengembangan

Catatan arsitektur, skema, tuning, dan troubleshooting ada di
[TECHNICAL.md](TECHNICAL.md).

```bash
python -m unittest discover
uv tool run ruff check . --exclude .venv
uv tool run pyright
```

Tes memakai double untuk kamera dan model, jadi suite berjalan offline. Tes kiosk
berjalan di platform Qt offscreen.

## Privasi

Nama, data wajah, catatan absensi, dan hash PIN admin tersimpan di
`database/face_database.db`, terenkripsi dengan kunci di `database/face_key.bin`. File
CSV hasil ekspor adalah teks biasa berisi nama lengkap dan catatan; file dibuat hanya
untuk pemilik dan harus dipindahkan dengan sengaja.

Tidak ada telemetry, tidak ada upload, dan tidak ada akses jaringan setelah model ada
di disk.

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

- **Tekan mode, lalu pindai.** CHECK-IN atau CHECK-OUT mengaktifkan kamera. Satu wajah
  hidup yang terkonfirmasi disimpan otomatis, lalu tombol aktif lagi untuk orang
  berikutnya. Jika ada lebih dari satu wajah di frame, tidak ada yang disimpan.
- **Kompensasi keterlambatan.** Jam kerja bawaan 09:00 sampai 17:00 dengan toleransi 10
  menit, jadi batas check-in 09:10. Masuk 09:20 mencatat telat 10 menit dan kiosk
  menolak check-out sebelum 17:10.
- **Tanpa duplikat.** Check-in dan check-out masing-masing ditulis sekali per hari.
  Percobaan kedua menampilkan jam yang sudah tercatat.
- **Admin di balik PIN.** Menu admin mendaftarkan wajah, membuka daftar hadir, dan
  menulis absensi manual dengan alasan wajib. Check-out lebih awal memerlukan override
  admin eksplisit dan masuk audit log.
- **Penyimpanan lokal terenkripsi.** Nama, embedding wajah, catatan absensi, dan hash PIN
  admin dienkripsi dengan AES-GCM. Kunci database dan setiap salinannya hanya untuk
  pemilik.
- **Dirancang untuk perangkat lemah.** Board 4 GB memakai profil `sbc`: detektor 256
  piksel, satu thread inference, deteksi tiap frame keempat, kamera 20 FPS.

## Cara kerja

1. Admin membuka ADMIN, memasukkan PIN, lalu mendaftarkan orang dengan lima pose
   terpandu. Program menyimpan sidik jari numerik wajah, bukan foto.
2. Pegawai menekan CHECK-IN atau CHECK-OUT. Kamera mulai memindai dan kotak mengikuti
   setiap wajah di layar.
3. Saat tepat satu wajah terkonfirmasi, baris absensi ditulis otomatis dan tombol aktif
   lagi untuk orang berikutnya. Duplikat, check-out terlalu awal, atau foto menampilkan
   pesan yang jelas tanpa menulis data.
4. Hasil tampil enam detik saat kamera idle, lalu layar kembali ke keadaan awal.

Dashboard desktop yang dulu ada di proyek ini sudah dihapus. Kiosk adalah satu-satunya
GUI.

## Instalasi

Anda perlu Python 3.11 sampai 3.14, sekitar 1,2 GB ruang kosong, dan webcam. Linux,
Windows, dan macOS bisa dipakai, tetapi deployment yang didukung adalah Raspberry Pi OS
Trixie 64-bit dengan Python 3.13.

```bash
python install.py
```

Di Linux gunakan `python3 install.py`. Skrip membuat `.venv`, memasang dependency yang
dipin, menyiapkan folder, membuat kunci enkripsi, mengunduh model `buffalo_s` sekali,
dan menjalankan self-check. Aman dijalankan ulang.

Batas atas berasal dari ONNX Runtime: build yang dipin menyediakan wheel sampai CPython
3.14, belum 3.15. Jika `python3` lebih baru, arahkan installer ke interpreter yang
didukung:

```bash
python3.12 install.py
```

### Raspberry Pi 4

Gunakan **Raspberry Pi OS Trixie 64-bit** dan pasang paket venv lebih dulu:

```bash
sudo apt install python3-venv
python3 install.py
```

`install.py` menolak ARM 32-bit, Python ARM di bawah 3.12, dan glibc di bawah 2.39,
karena wheel yang dipin dan PySide6 6.12 membutuhkannya. Board otomatis memilih profil
`sbc`. Hapus `settings.json` saat memindahkan proyek dari mesin lain, karena ukuran
detektor di file itu menimpa profil board.

Pi tidak punya jam dengan baterai. Aktifkan network time atau pasang RTC sebelum memakai
aturan absensi; jika tidak, pemadaman listrik membuat jam salah. Gunakan power supply
yang baik dan pendingin aktif. SSD USB lebih aman untuk database daripada kartu microSD.

Untuk menjalankan kiosk saat login, salin `deploy/faceid-kiosk.service` ke
`~/.config/systemd/user/`, perbaiki dua path di dalamnya, lalu jalankan:

```bash
systemctl --user enable --now faceid-kiosk.service
```

## Menjalankan

```bash
python main.py
```

`python main.py kiosk` adalah perintah yang sama. Layar mulai dengan kedua tombol siap.
Tekan CHECK-IN, berdiri di depan kamera, dan tunggu penyimpanan otomatis. Layar
menampilkan langkah saat ini, jumlah wajah yang terlihat, progres pencocokan, dan alasan
tepat saat penyimpanan ditolak. Tekan BATAL untuk menghentikan pemindaian; mode yang
aktif batal sendiri setelah 30 detik agar tidak siap untuk orang yang salah.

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

Menu admin punya empat tindakan: daftar hadir hari ini, input manual, registrasi wajah,
dan keluar dari menu. Daftar dapat mengekspor bulan terpilih ke CSV dan menghapus baris
yang salah; keduanya masuk audit.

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

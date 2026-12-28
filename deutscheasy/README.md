# Deutscheasy: video Doni harian

Setiap hari sekitar 15:13 WIB, GitHub Actions (`.github/workflows/deutscheasy.yml`) membuat 1 video Doni 3D 1080x1920 (16 mesin, sekitar 20 menit) dan mengirimnya ke Telegram bersama caption dan 5 tagar siap salin. Tidak memakai kuota Claude dan tidak memakai kredit AI video.

- `bank.txt`: naskah siap pakai. Tambah atau ubah langsung di sini, formatnya dijelaskan di baris paling atas.
- Kalau bank habis, Gemini menulis naskah baru, memeriksanya sekali lagi, dan pesannya diberi tanda supaya tutor mengecek kalimat Jermannya.
- Doni 3D: model, pose, latar, dan gerak ada di repo `kit-3d-nusantara` (`doni.py`, `latar_de.py`, `doni_gerak.py`), dikunci ke satu nomor commit. Untuk memakai versi baru, ganti `KIT` di file workflow dengan nomor commit baru. `tiga_d.py` membuat garis waktu dan menempelkan kartu teks.
- Latar: seri "Sehari di Jerman" memakai kota Jerman, seri lain ruang kelas.
- Kalau render 3D gagal, video hari itu otomatis memakai versi 2D.
- `doni.py` (2D, cadangan): gambar dan gerakan Doni. `engine.py`: suara, lip-sync, kartu teks, efek bunyi. `daily.py`: pilih naskah dan kirim ke Telegram.
- Video berisi materi saja, tanpa promosi dan tanpa musik latar. Kalimat promosi (`PROMO` di `daily.py`) disisipkan di caption.
- `sosmed.py`: posting otomatis pukul 19:00 WIB ke YouTube (@deutscheasyid) dan Instagram (@deutscheasy_). Hanya naskah dari `bank.txt`. Membatalkan Reels: workflow "Deutscheasy Sosmed", aksi `batal`. Membatalkan YouTube: hapus di YouTube Studio sebelum jam tayang.
- `riwayat.json`: daftar yang sudah terkirim, supaya tidak berulang.
- Uji satu naskah: tab Actions → Deutscheasy Harian → Run workflow, mode `preview`, isi `episode` (misalnya `kopi`).

Suara: Supertonic 3 (bobot OpenRAIL-M, wajib diberi tahu bahwa suaranya AI). Font: Baloo 2 (OFL). Ikon: Fluent Emoji (MIT, Microsoft).

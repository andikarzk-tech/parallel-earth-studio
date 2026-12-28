# Deutscheasy: video Doni harian

Setiap hari sekitar 15:13 WIB, GitHub Actions (`.github/workflows/deutscheasy.yml`) membuat 1 video Doni 1080x1920 dan mengirimnya ke Telegram bersama caption dan 5 tagar siap salin. Tidak memakai kuota Claude dan tidak memakai kredit AI video.

- `bank.txt`: naskah siap pakai. Tambah atau ubah langsung di sini, formatnya dijelaskan di baris paling atas.
- Kalau bank habis, Gemini menulis naskah baru, memeriksanya sekali lagi, dan pesannya diberi tanda supaya tutor mengecek kalimat Jermannya.
- `doni.py`: gambar dan gerakan Doni. `engine.py`: suara, lip-sync, kartu teks, efek bunyi. `daily.py`: pilih naskah dan kirim ke Telegram.
- Video berisi materi saja, tanpa promosi dan tanpa musik latar. Kalimat promosi (`PROMO` di `daily.py`) disisipkan di caption.
- `riwayat.json`: daftar yang sudah terkirim, supaya tidak berulang.
- Uji satu naskah: tab Actions → Deutscheasy Harian → Run workflow, mode `preview`, isi `episode` (misalnya `kopi`).

Suara: Supertonic 3 (bobot OpenRAIL-M, wajib diberi tahu bahwa suaranya AI). Font: Baloo 2 (OFL). Ikon: Fluent Emoji (MIT, Microsoft).

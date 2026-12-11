# Janur Digital — mesin konten harian

Setiap hari ±16:45 WIB, GitHub Actions (`.github/workflows/janur.yml`):
1. memilih format video secara bergilir (tidak pernah sama 2 hari berturut-turut):
   demo scroll · cetak vs digital · POV tamu · fitur 5 detik · pilih tema · tips pernikahan · behind the scene,
2. meminta Gemini menulis hook, teks layar, dan caption (cadangan: Cloudflare AI, lalu naskah bawaan),
3. merekam halaman demo asli di janurdigital.github.io dan merakit video vertikal 1080x1920 ±17 detik,
   dengan musik latar yang dibuat sendiri oleh kode (bebas royalti),
4. mengirim video + caption siap salin ke Telegram. Andika mengecek, lalu memposting ke IG Reels, FB Reels & TikTok.

Harga di video dibaca langsung dari `tema/paket.js` di situs, jadi selalu sesuai (promo otomatis hilang setelah tanggalnya lewat).
Naskah yang memuat klaim palsu (laris, testimoni, jumlah pelanggan, angka karangan) otomatis ditolak.

- Secrets yang dipakai sama dengan Parallel Earth: `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, (opsional) `CF_ACCOUNT_ID`, `CF_API_TOKEN`.
- Jalankan manual / uji format tertentu: tab Actions → Janur Digital Daily → Run workflow (isi `format`, mode `preview`).
- Riwayat format & hook: `janur/history.json`. Video juga tersimpan 7 hari sebagai artifact.

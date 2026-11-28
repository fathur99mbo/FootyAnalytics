# Panduan Deploy Web Publik & Install di HP Android (PWA)
## FootyAnalytics Indonesia — BRI Super League 2026/27

Aplikasi ini sudah dilengkapi standar **Android Progressive Web App (PWA)** lengkap:
- **App Manifest**: `/manifest.webmanifest` (`display: standalone`, tema merah-gelap Indonesia)
- **Ikon Aplikasi HD & Maskable**: `/static/icons/icon-192.png`, `icon-512.png`, `icon-maskable-512.png`
- **Service Worker**: `/sw.js` (caching cepat & fallback saat sinyal seluler lemah)
- **Tombol Install Otomatis**: `📲 Install App` di header ketika dibuka di Chrome Android/Desktop

---

## Opsi 1 (GRATIS & TANPA GITHUB — Cukup Pakai Email Biasa): Hugging Face Spaces

Anda **tidak perlu akun GitHub** dan **tidak perlu kartu kredit**. Semua file bisa langsung di-upload lewat browser:

1. **Daftar Gratis Pakai Email**
   - Buka [huggingface.co/join](https://huggingface.co/join) lalu daftar menggunakan email biasa (Gmail, dll.).
2. **Buat Space Baru (Docker)**
   - Setelah login, klik [huggingface.co/new-space](https://huggingface.co/new-space).
   - **Space name**: isi misal `footyanalytics-indonesia`.
   - **Select the Space SDK**: pilih **Docker** → pilih template **Blank**.
   - **Hardware**: pilih **CPU basic (Free)**.
   - **Visibility**: boleh **Public** atau **Private** → klik **Create Space**.
3. **Upload File Langsung dari Browser (Drag & Drop)**
   - Ekstrak file `footyanalytics-indonesia-pwa.zip` di HP/laptop Anda (di dalamnya ada folder `footyanalytics-indonesia`).
   - Di halaman Space Anda, buka tab **Files** → klik **+ Contribute** / **Add file** → **Upload files**.
   - Pilih semua isi di dalam folder `footyanalytics-indonesia` (termasuk `README.md`, `Dockerfile`, `requirements.txt`, file `.py`, folder `data`, dan folder `static`) lalu klik **Commit changes to main**.
   - *(Tip: Jika browser HP tidak mendukung drag folder, upload file root dulu, lalu buat/upload isi folder `data` dan `static/icons` — atau lakukan upload dari browser laptop/PC yang langsung mendukung drag-and-drop folder sekaligus.)*
4. **Masukkan API Key Auto-Tracker (Opsional & Aman)**
   - Buka tab **Settings** di Space Anda → bagian **Variables and secrets** → klik **New secret**.
   - **Name**: `API_FOOTBALL_KEY`
   - **Value**: tempel API Key Anda dari `dashboard.api-football.com` → klik **Save**.
5. **Tunggu ±2–3 Menit sampai Status "Running"**
   - Setelah **Running**, alamat aplikasi langsung Anda adalah:
     `https://<username-anda>-footyanalytics-indonesia.hf.space`
   - *(Atau klik tombol titik tiga **⋮** di kanan atas Space → **Embed this Space** → salin **Direct URL** yang berakhiran `.hf.space`.)*

---

## Cara Install Jadi Aplikasi di HP Android

1. Buka **Direct URL** aplikasi Anda (contoh: `https://<username>-footyanalytics-indonesia.hf.space`) di **Google Chrome HP Android**.
   *(Penting: buka link `.hf.space` langsung, bukan halaman `huggingface.co/spaces/...`, agar Chrome mengenali PWA-nya.)*
2. Tunggu halaman selesai dimuat (±2 detik):
   - Ketuk tombol hijau **`📲 Install App`** di pojok kanan atas aplikasi, **ATAU**
   - Ketuk menu titik tiga (**⋮**) di kanan atas Chrome → pilih **Tambahkan ke layar utama / Install app** → pilih **Install**.
3. Selesai! Ikon **FootyIDN** muncul di layar utama HP Android Anda dan berjalan fullscreen layaknya aplikasi asli.

---

## Opsi 2 (Jika Suatu Saat Punya GitHub): Render.com / Railway
- Upload isi `footyanalytics-indonesia-pwa.zip` ke repo GitHub → deploy 1-klik di [render.com](https://render.com) (otomatis baca `render.yaml`) atau [railway.com](https://railway.com) (`railway.json`).
- Masukkan `API_FOOTBALL_KEY` di menu **Environment Variables**.

## Opsi 3 (Self-Host di Laptop/VPS Sendiri dengan Docker)
```bash
docker build -t footyanalytics-idn .
docker run -d --name footyidn -p 8000:8000 \
  -e API_FOOTBALL_KEY="MASUKKAN_API_KEY_ANDA" \
  footyanalytics-idn
```

## Opsional: Ubah Menjadi File `.apk` Android
Setelah link HTTPS Anda aktif (`.hf.space` atau `.onrender.com`), buka [pwabuilder.com](https://www.pwabuilder.com) → tempel URL HTTPS Anda → pilih **Package for Stores → Android (TWA)** untuk mengunduh file `.apk` / `.aab`.

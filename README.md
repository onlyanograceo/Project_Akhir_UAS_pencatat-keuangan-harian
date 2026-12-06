# ✨ Lumina — Pencatat Keuangan

**Lumina** adalah aplikasi pencatat keuangan berbasis web yang membantu pengguna mengelola pemasukan dan pengeluaran, memantau anggaran bulanan, serta memahami kondisi keuangan melalui ringkasan dan visualisasi.

## 🌟 Fitur

- Membuat akun dan masuk secara personal.
- Mencatat, mencari, mengurutkan, dan menghapus transaksi.
- Memantau total pemasukan, pengeluaran, saldo, dan batas pengeluaran bulanan.
- Mengelola transaksi dalam IDR, USD, dan EUR dengan konversi ke rupiah.
- Melihat analisis keuangan melalui grafik.
- Mengunduh data transaksi dalam format CSV, Excel, atau JSON.
- Mendapatkan rekomendasi keuangan berbantuan AI.

## 🧠 Penerapan Struktur Data

- **Doubly linked list** untuk mengelola transaksi.
- **Quick sort** untuk mengurutkan transaksi berdasarkan nominal.
- **Hash table** untuk merangkum pengeluaran berdasarkan kategori.
- **SQLite** untuk menyimpan akun, transaksi, dan pengaturan pengguna.

## 🛠️ Teknologi

Python · Streamlit · Pandas · Plotly · SQLite

## 🚀 Menjalankan Aplikasi

Pastikan Python sudah terpasang, lalu jalankan perintah berikut dari folder proyek:

```bash
python -m venv .venv
```

Aktifkan virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Pasang dependensi dan jalankan aplikasi:

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

## 🤖 Pengaturan AI (Opsional)

Fitur rekomendasi AI memerlukan Google API key. Atur key dengan aman melalui environment variable `GOOGLE_API_KEY` atau Streamlit Secrets. **Jangan unggah API key atau file `.streamlit/secrets.toml` ke GitHub.**

## 👥 Kelompok 3

1. Broueklen Matthew Hutagaol
2. Onlyano Palen Graceo
3. Wilibrordus Restu Panamkarana

---

Dibuat sebagai proyek **Praktikum Algoritma dan Struktur Data**.

import base64
import streamlit as st
import pandas as pd
import plotly.express as px
import datetime
import io
import json
import requests
import os
from izin_nyimpen import (
    ambil_pengaturan_pengguna,
    ambil_transaksi_pengguna,
    autentikasi_pengguna,
    buat_pengguna,
    hapus_transaksi_pengguna,
    inisialisasi_database,
    simpan_pengaturan_pengguna,
    simpan_transaksi_pengguna,
)

try:
    from google import genai
except ImportError:
    genai = None

st.set_page_config(
    page_title="Lumina",
    layout="wide"
)

with open(os.path.join(os.path.dirname(__file__), "styles.css"), encoding="utf-8") as file_css:
    st.html(f"<style>{file_css.read()}</style>")

def image_data_uri(file_name):
    image_path = os.path.join(os.path.dirname(__file__), file_name)
    with open(image_path, "rb") as image_file:
        image_base64 = base64.b64encode(image_file.read()).decode("ascii")
    return f"data:image/png;base64,{image_base64}"


LOGO_DATA_URI = image_data_uri("logo.png")
LOGO_PEMASUKAN_DATA_URI = image_data_uri("logo-pemasukan-transparent.png")
LOGO_PENGELUARAN_DATA_URI = image_data_uri("logo-pengeluaran-transparent.png")
LOGO_SALDO_DATA_URI = image_data_uri("logo-saldo-transparent.png")

class TransaksiNode:
    def __init__(self, id_trx, tanggal, tipe, kategori, nominal_idr, mata_uang_asal, nominal_asal, catatan):
        self.id_trx = id_trx
        self.tanggal = tanggal
        self.tipe = tipe
        self.kategori = kategori
        self.nominal_idr = nominal_idr
        self.mata_uang_asal = mata_uang_asal
        self.nominal_asal = nominal_asal
        self.catatan = catatan
        self.prev = None
        self.next = None

    def to_dict(self):
        return {
            "ID": self.id_trx,
            "Tanggal": str(self.tanggal),
            "Tipe": self.tipe,
            "Kategori": self.kategori,
            "Nominal (IDR)": self.nominal_idr,
            "Mata Uang Asal": self.mata_uang_asal,
            "Nominal Asal": self.nominal_asal,
            "Catatan": self.catatan
        }

class DoublyLinkedListTransaksi:
    def __init__(self):
        self.head = None
        self.tail = None
        self.size = 0

    def tambah(self, node):
        if not self.head:
            self.head = self.tail = node
        else:
            node.prev = self.tail
            self.tail.next = node
            self.tail = node
        self.size += 1

    def ke_list_dict(self):
        hasil = []
        curr = self.head
        while curr:
            hasil.append(curr.to_dict())
            curr = curr.next
        return hasil

    def quick_sort_nominal(self, data_list, descending=True):
        if len(data_list) <= 1:
            return data_list
        pivot = data_list[len(data_list) // 2]["Nominal (IDR)"]
        if descending:
            left = [x for x in data_list if x["Nominal (IDR)"] > pivot]
            middle = [x for x in data_list if x["Nominal (IDR)"] == pivot]
            right = [x for x in data_list if x["Nominal (IDR)"] < pivot]
        else:
            left = [x for x in data_list if x["Nominal (IDR)"] < pivot]
            middle = [x for x in data_list if x["Nominal (IDR)"] == pivot]
            right = [x for x in data_list if x["Nominal (IDR)"] > pivot]
        return self.quick_sort_nominal(left, descending) + middle + self.quick_sort_nominal(right, descending)

    def cari_transaksi(self, keyword):
        hasil = []
        curr = self.head
        kw = keyword.lower()
        while curr:
            if kw in curr.catatan.lower() or kw in curr.kategori.lower():
                hasil.append(curr.to_dict())
            curr = curr.next
        return hasil

class HashTableKategori:
    def __init__(self, kapasitas=15):
        self.kapasitas = kapasitas
        self.tabel = [[] for _ in range(self.kapasitas)]

    def _hash(self, key):
        return sum(ord(c) for c in key.lower()) % self.kapasitas

    def update(self, kategori, nominal):
        idx = self._hash(kategori)
        for item in self.tabel[idx]:
            if item[0].lower() == kategori.lower():
                item[1] += nominal
                if item[1] <= 0:
                    self.tabel[idx].remove(item)
                return
        if nominal > 0:
            self.tabel[idx].append([kategori.capitalize(), nominal])

    def get_semua_kategori(self):
        hasil = {}
        for bucket in self.tabel:
            for kat, total in bucket:
                hasil[kat] = total
        return hasil


def render_app_header(subtitle, centered=False, brand_title="Lumina"):
    class_name = "app-header auth-header" if centered else "app-header"
    st.html(
        f"""
        <div class="{class_name}">
          <div class="app-mark" aria-hidden="true">
            <img src="{LOGO_DATA_URI}" alt="">
          </div>
          <div>
            <h1 class="app-brand-title">{brand_title}</h1>
            <p class="app-brand-subtitle">{subtitle}</p>
          </div>
        </div>
        """
    )


def render_financial_cards(total_pemasukan, total_pengeluaran, saldo):
    kartu = [
        (
            "income",
            "Total Pemasukan",
            total_pemasukan,
            "Akumulasi pemasukan",
            '<img class="financial-icon-image directional-icon" '
            f'src="{LOGO_PEMASUKAN_DATA_URI}" alt="">',
        ),
        (
            "expense",
            "Total Pengeluaran",
            total_pengeluaran,
            "Akumulasi pengeluaran",
            '<img class="financial-icon-image directional-icon" '
            f'src="{LOGO_PENGELUARAN_DATA_URI}" alt="">',
        ),
        (
            "balance",
            "Saldo",
            saldo,
            "Pemasukan dikurangi pengeluaran",
            f'<img class="financial-icon-image" src="{LOGO_SALDO_DATA_URI}" alt="">',
        ),
    ]
    cards_html = "".join(
        (
            f'<article class="financial-card {warna}">'
            f'<span class="financial-icon" aria-hidden="true">'
            f'{ikon}'
            f'</span>'
            f'<span class="financial-copy">'
            f'<span class="financial-label">{label}</span>'
            f'<strong class="financial-value">Rp {nilai:,.0f}</strong>'
            f'<span class="financial-note">{catatan}</span>'
            f'</span></article>'
        )
        for warna, label, nilai, catatan, ikon in kartu
    )
    st.html(
        f'<div class="financial-grid">{cards_html}</div>',
    )


inisialisasi_database()

if not st.session_state.get("user_id"):
    render_app_header(
        "Pencatat uang harian yang menyoroti setiap detail pemasukan & pengeluaran agar keuanganmu tetap terkendali.",
        centered=True,
        brand_title="Lumina",
    )
    st.html(
        """
        <div class="auth-note">
          Akun disimpan di database lokal server aplikasi ini. Perangkat lain dapat
          mengakses akun yang sama jika terhubung ke server ini.
        </div>
        """
    )
    kolom_form = st.columns([1, 1.4, 1])[1]
    with kolom_form:
        tab_masuk, tab_daftar = st.tabs(["Masuk", "Daftar"])
        with tab_masuk:
            with st.form("form_masuk"):
                username_masuk = st.text_input("Username")
                password_masuk = st.text_input("Password", type="password")
                submit_masuk = st.form_submit_button(
                    "Masuk", type="primary", width="stretch"
                )
            if submit_masuk:
                akun = autentikasi_pengguna(username_masuk, password_masuk)
                if akun is None:
                    st.error("Username atau password salah.")
                else:
                    st.session_state.user_id, st.session_state.username = akun
                    st.rerun()

        with tab_daftar:
            with st.form("form_daftar"):
                username_daftar = st.text_input(
                    "Username baru",
                    help="3–32 karakter: huruf, angka, titik, garis bawah, atau tanda hubung.",
                )
                password_daftar = st.text_input(
                    "Password baru",
                    type="password",
                    help="Gunakan minimal 8 karakter.",
                )
                konfirmasi_password = st.text_input(
                    "Konfirmasi password", type="password"
                )
                submit_daftar = st.form_submit_button(
                    "Buat akun", type="primary", width="stretch"
                )
            if submit_daftar:
                if password_daftar != konfirmasi_password:
                    st.error("Konfirmasi password tidak cocok.")
                else:
                    try:
                        akun = buat_pengguna(username_daftar, password_daftar)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.session_state.user_id, st.session_state.username = akun
                        st.rerun()
    st.stop()

if st.session_state.get("loaded_user_id") != st.session_state.user_id:
    st.session_state.dll_transaksi = DoublyLinkedListTransaksi()
    st.session_state.hash_kategori = HashTableKategori()
    transaksi_tersimpan = ambil_transaksi_pengguna(st.session_state.user_id)
    for transaksi in transaksi_tersimpan:
        node = TransaksiNode(
            transaksi["ID"],
            datetime.date.fromisoformat(transaksi["Tanggal"]),
            transaksi["Tipe"],
            transaksi["Kategori"],
            transaksi["Nominal (IDR)"],
            transaksi["Mata Uang Asal"],
            transaksi["Nominal Asal"],
            transaksi["Catatan"],
        )
        st.session_state.dll_transaksi.tambah(node)
        if node.tipe == "Pengeluaran":
            st.session_state.hash_kategori.update(node.kategori, node.nominal_idr)
    st.session_state.counter_id = max(
        (transaksi["ID"] for transaksi in transaksi_tersimpan), default=0
    ) + 1
    (
        st.session_state.limit_pengeluaran_bulanan,
        st.session_state.mata_uang_limit,
    ) = ambil_pengaturan_pengguna(st.session_state.user_id)
    st.session_state.loaded_user_id = st.session_state.user_id

@st.cache_data(ttl=3600)
def ambil_kurs_ke_idr(mata_uang):
    if mata_uang == "IDR":
        return 1.0, "Kurs tidak diperlukan"
    try:
        response = requests.get(
            "https://api.frankfurter.app/latest",
            params={"from": mata_uang, "to": "IDR"},
            timeout=10,
        )
        response.raise_for_status()
        return float(response.json()["rates"]["IDR"]), "API Frankfurter"
    except (requests.RequestException, KeyError, ValueError, TypeError):
        fallback = {"USD": 16000.0, "EUR": 18500.0}
        return fallback.get(mata_uang, 1.0), "Kurs cadangan (offline)"

def format_mata_uang(nominal, mata_uang):
    if mata_uang == "IDR":
        return f"Rp {nominal:,.0f}"
    return f"{mata_uang} {nominal:,.2f}"

render_app_header("Kelola pemasukan dan pengeluaran harian dengan mudah.")

if st.session_state.pop("reset_transaksi_form", False):
    st.session_state["tanggal_transaksi_input"] = datetime.date.today()
    st.session_state["tipe_transaksi_input"] = "Pemasukan"
    st.session_state["kategori_transaksi_input"] = "Gaji"
    st.session_state["mata_uang_transaksi_input"] = "IDR"
    st.session_state["nominal_transaksi_input"] = 0.0
    st.session_state["catatan_transaksi_input"] = ""

with st.sidebar:
    st.caption(f"Masuk sebagai **{st.session_state.username}**")
    if st.button("Keluar"):
        st.session_state.clear()
        st.rerun()
    st.html(
        f"""
        <div class="sidebar-title">
          <span class="sidebar-chart" aria-hidden="true">
            <img src="{LOGO_DATA_URI}" alt="">
          </span>
          <span>Kontrol &amp; Input</span>
        </div>
        """
    )
    st.divider()
    st.subheader("Batas Pengeluaran Bulanan")
    mata_uang_limit = st.selectbox(
        "Mata uang limit",
        ["IDR", "USD", "EUR"],
        key="mata_uang_limit",
    )
    st.number_input(
        f"Limit bulanan ({mata_uang_limit})",
        min_value=0.0,
        step=100000.0 if mata_uang_limit == "IDR" else 10.0,
        key="limit_pengeluaran_bulanan",
        help="Masukkan 0 untuk menonaktifkan limit.",
    )
    simpan_pengaturan_pengguna(
        st.session_state.user_id,
        st.session_state.limit_pengeluaran_bulanan,
        mata_uang_limit,
    )
    st.caption("Limit hanya memberi pemantauan dan peringatan, bukan memblokir pencatatan.")
    st.divider()
    st.html(
        '<div class="sidebar-section-heading">Tambah Transaksi</div>',
    )

    with st.form("form_tambah_transaksi", clear_on_submit=False):
        tanggal = st.date_input(
            "Tanggal", datetime.date.today(), key="tanggal_transaksi_input"
        )
        tipe = st.selectbox(
            "Jenis", ["Pemasukan", "Pengeluaran"], key="tipe_transaksi_input"
        )
        kategori_default = (
            ["Gaji", "Uang Saku", "Usaha", "Investasi", "Lainnya"]
            if tipe == "Pemasukan"
            else ["Makanan & Minuman", "Transportasi", "Belanja", "Hiburan & Langganan", "Pendidikan", "Kesehatan", "Lainnya"]
        )
        if st.session_state.get("kategori_transaksi_input") not in kategori_default:
            st.session_state["kategori_transaksi_input"] = kategori_default[0]
        kategori = st.selectbox(
            "Kategori", kategori_default, key="kategori_transaksi_input"
        )
        mata_uang = st.selectbox(
            "Mata Uang", ["IDR", "USD", "EUR"], key="mata_uang_transaksi_input"
        )
        nominal_asal = st.number_input(
            f"Nominal ({mata_uang})",
            min_value=0.0,
            step=1000.0 if mata_uang == "IDR" else 1.0,
            key="nominal_transaksi_input",
        )
        catatan = st.text_input(
            "Catatan", key="catatan_transaksi_input"
        )
        submit = st.form_submit_button(
            "Simpan Transaksi",
            type="primary",
            icon=":material/send:",
            width="stretch",
        )

    if submit:
        if nominal_asal <= 0:
            st.sidebar.error("Nominal harus lebih besar dari 0.")
        elif not catatan.strip():
            st.sidebar.error("Catatan tidak boleh kosong.")
        else:
            kurs, sumber_kurs = ambil_kurs_ke_idr(mata_uang)
            nominal_idr = nominal_asal * kurs
            node_baru = TransaksiNode(
                st.session_state.counter_id,
                tanggal,
                tipe,
                kategori,
                nominal_idr,
                mata_uang,
                nominal_asal,
                catatan.strip()
            )
            simpan_transaksi_pengguna(
                st.session_state.user_id, node_baru.to_dict()
            )
            st.session_state.dll_transaksi.tambah(node_baru)
            st.session_state.counter_id += 1
            st.session_state.hash_kategori = HashTableKategori()
            curr = st.session_state.dll_transaksi.head
            while curr:
                if curr.tipe == "Pengeluaran":
                    st.session_state.hash_kategori.update(curr.kategori, curr.nominal_idr)
                curr = curr.next
            st.sidebar.success(
                f"Transaksi berhasil disimpan. Kurs: {kurs:,.2f} IDR/{mata_uang} "
                f"({sumber_kurs})."
            )
            st.session_state["reset_transaksi_form"] = True
            st.rerun()

def ambil_transaksi():
    return st.session_state.dll_transaksi.ke_list_dict()


def buat_ringkasan_ai(user_id):
    transaksi_terbaru = ambil_transaksi_pengguna(user_id)
    if not transaksi_terbaru:
        return None

    total_pemasukan_ai = sum(
        item["Nominal (IDR)"]
        for item in transaksi_terbaru
        if item["Tipe"] == "Pemasukan"
    )
    total_pengeluaran_ai = sum(
        item["Nominal (IDR)"]
        for item in transaksi_terbaru
        if item["Tipe"] == "Pengeluaran"
    )
    pengeluaran_per_kategori = {}
    for item in transaksi_terbaru:
        if item["Tipe"] == "Pengeluaran":
            kategori = item["Kategori"].capitalize()
            pengeluaran_per_kategori[kategori] = (
                pengeluaran_per_kategori.get(kategori, 0) + item["Nominal (IDR)"]
            )

    return {
        "total_pemasukan": total_pemasukan_ai,
        "total_pengeluaran": total_pengeluaran_ai,
        "saldo": total_pemasukan_ai - total_pengeluaran_ai,
        "pengeluaran_per_kategori": pengeluaran_per_kategori,
        "transaksi_terbaru": transaksi_terbaru[-5:],
    }


data_transaksi = ambil_transaksi()
df = pd.DataFrame(data_transaksi)

total_pemasukan = sum(
    item["Nominal (IDR)"]
    for item in data_transaksi
    if item["Tipe"] == "Pemasukan"
)
total_pengeluaran = sum(
    item["Nominal (IDR)"]
    for item in data_transaksi
    if item["Tipe"] == "Pengeluaran"
)
saldo = total_pemasukan - total_pengeluaran
bulan_ini = datetime.date.today().strftime("%Y-%m")
pengeluaran_bulan_ini = sum(
    item["Nominal (IDR)"]
    for item in data_transaksi
    if item["Tipe"] == "Pengeluaran" and item["Tanggal"].startswith(bulan_ini)
)

render_financial_cards(total_pemasukan, total_pengeluaran, saldo)

tab_ringkas, tab_transaksi, tab_analisis = st.tabs(
    [
        ":material/dashboard: Ringkasan",
        ":material/receipt_long: Transaksi",
        ":material/analytics: Analisis",
    ]
)

with tab_ringkas:
    st.subheader(f"Batas Pengeluaran Bulan Ini ({datetime.date.today().strftime('%m/%Y')})")
    limit_bulanan = st.session_state.limit_pengeluaran_bulanan
    mata_uang_limit = st.session_state.mata_uang_limit
    kurs_limit, _ = ambil_kurs_ke_idr(mata_uang_limit)
    pengeluaran_bulan_ini_limit = pengeluaran_bulan_ini / kurs_limit
    kolom_pengeluaran, kolom_limit = st.columns(2)
    kolom_pengeluaran.metric(
        "Pengeluaran bulan ini",
        format_mata_uang(pengeluaran_bulan_ini_limit, mata_uang_limit),
    )
    if limit_bulanan > 0:
        kolom_limit.metric("Limit bulanan", format_mata_uang(limit_bulanan, mata_uang_limit))
        st.progress(
            min(pengeluaran_bulan_ini_limit / limit_bulanan, 1.0),
            text=f"{pengeluaran_bulan_ini_limit / limit_bulanan:.0%} dari limit",
        )
        if pengeluaran_bulan_ini_limit > limit_bulanan:
            st.error(
                "Limit terlampaui sebesar "
                f"{format_mata_uang(pengeluaran_bulan_ini_limit - limit_bulanan, mata_uang_limit)}."
            )
        elif pengeluaran_bulan_ini_limit >= limit_bulanan * 0.8:
            st.warning(
                f"Pengeluaran sudah mencapai {pengeluaran_bulan_ini_limit / limit_bulanan:.0%} "
                f"dari limit. Sisa limit: "
                f"{format_mata_uang(limit_bulanan - pengeluaran_bulan_ini_limit, mata_uang_limit)}."
            )
        else:
            st.success(
                f"Sisa limit: "
                f"{format_mata_uang(limit_bulanan - pengeluaran_bulan_ini_limit, mata_uang_limit)}."
            )
    else:
        kolom_limit.metric("Limit bulanan", "Belum diatur")
        st.caption("Masukkan limit bulanan di panel Kontrol & Input untuk memantau pengeluaran.")
    st.caption(
        f"Total pengeluaran dikonversi ke {mata_uang_limit} untuk perbandingan limit."
    )

    st.html(
        """
        <div class="section-title">
          <span aria-hidden="true">▤</span>
          <span>Transaksi Terbaru</span>
        </div>
        """
    )
    with st.container(border=True):
        if data_transaksi:
            terbaru = sorted(data_transaksi, key=lambda x: x["Tanggal"], reverse=True)[:5]
            st.dataframe(pd.DataFrame(terbaru), width="stretch", hide_index=True)
        else:
            st.info("Belum ada transaksi.")

with tab_transaksi:
    st.subheader("Daftar Transaksi")

    kategori_options = ["Semua"] + sorted(
        {item["Kategori"] for item in data_transaksi}
    )
    kontrol_kategori, kontrol_tipe, kontrol_urutan = st.columns(3)
    with kontrol_kategori:
        kategori_pilihan = st.selectbox("Kategori", kategori_options)
    with kontrol_tipe:
        tipe_pilihan = st.selectbox(
            "Tipe", ["Semua", "Pemasukan", "Pengeluaran"]
        )
    with kontrol_urutan:
        urutan = st.selectbox("Urutan nominal", ["Terbesar", "Terkecil"])

    hasil = [
        item
        for item in data_transaksi
        if (kategori_pilihan == "Semua" or item["Kategori"] == kategori_pilihan)
        and (tipe_pilihan == "Semua" or item["Tipe"] == tipe_pilihan)
    ]

    hasil = st.session_state.dll_transaksi.quick_sort_nominal(
        hasil,
        descending=(urutan == "Terbesar")
    )

    if hasil:
        df_hasil = pd.DataFrame(hasil)
        st.dataframe(df_hasil, width="stretch", hide_index=True)

        csv_buffer = io.StringIO()
        df_hasil.to_csv(csv_buffer, index=False)
        excel_buffer = io.BytesIO()
        with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
            df_hasil.to_excel(writer, index=False, sheet_name="Transaksi")
        json_data = json.dumps(hasil, ensure_ascii=False, indent=2)

        col_csv, col_excel, col_json = st.columns(3)
        with col_csv:
            st.download_button(
                "Unduh CSV",
                data=csv_buffer.getvalue(),
                file_name="transaksi-keuangan.csv",
                mime="text/csv",
                width="stretch",
            )
        with col_excel:
            st.download_button(
                "Unduh Excel",
                data=excel_buffer.getvalue(),
                file_name="transaksi-keuangan.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
            )
        with col_json:
            st.download_button(
                "Unduh JSON",
                data=json_data,
                file_name="transaksi-keuangan.json",
                mime="application/json",
                width="stretch",
            )
    else:
        st.info("Tidak ada transaksi yang cocok.")

    st.divider()
    st.subheader("Hapus Transaksi")
    if data_transaksi:
        pilihan_hapus = st.selectbox(
            "Pilih ID transaksi",
            [item["ID"] for item in data_transaksi],
            format_func=lambda id_trx: f"{id_trx} - {next((item['Catatan'] for item in data_transaksi if item['ID'] == id_trx), '')}"
        )
        if st.button("Hapus", type="primary"):
            curr = st.session_state.dll_transaksi.head
            prev = None
            while curr:
                if curr.id_trx == pilihan_hapus:
                    if not hapus_transaksi_pengguna(
                        st.session_state.user_id, pilihan_hapus
                    ):
                        st.error("Transaksi tidak ditemukan di penyimpanan akun.")
                        break
                    if curr is st.session_state.dll_transaksi.head:
                        st.session_state.dll_transaksi.head = curr.next
                    else:
                        prev.next = curr.next

                    if curr is st.session_state.dll_transaksi.tail:
                        st.session_state.dll_transaksi.tail = prev
                    elif curr.next:
                        curr.next.prev = prev

                    st.session_state.dll_transaksi.size -= 1

                    st.session_state.hash_kategori = HashTableKategori()
                    node = st.session_state.dll_transaksi.head
                    while node:
                        if node.tipe == "Pengeluaran":
                            st.session_state.hash_kategori.update(node.kategori, node.nominal_idr)
                        node = node.next
                    st.success(f"Transaksi ID {pilihan_hapus} berhasil dihapus.")
                    st.rerun()
                prev = curr
                curr = curr.next
    else:
        st.info("Tidak ada transaksi untuk dihapus.")

with tab_analisis: 
    st.subheader("Visualisasi Keuangan")
    if data_transaksi:
        df_analisis = pd.DataFrame(data_transaksi)

        kategori_total = st.session_state.hash_kategori.get_semua_kategori()
        if kategori_total:
            df_kategori = pd.DataFrame(
                [{"Kategori": nama, "Nominal (IDR)": nilai} for nama, nilai in kategori_total.items()]
            )
            col_pie, col_bar = st.columns(2)
            with col_pie:
                fig_pie = px.pie(
                    df_kategori,
                    names="Kategori",
                    values="Nominal (IDR)", 
                    hole=0.45,
                    title="Distribusi Pengeluaran",
                    color_discrete_sequence=[
                        "#7665FF",
                        "#35C997",
                        "#56A4FF",
                        "#F5B84B",
                        "#EB6AA5",
                        "#43C6D9",
                    ],
                )
                st.plotly_chart(fig_pie, width="stretch")
            with col_bar:
                fig_bar = px.bar(
                    df_kategori.sort_values("Nominal (IDR)", ascending=True),
                    x="Nominal (IDR)",
                    y="Kategori",
                    orientation="h",
                    title="Pengeluaran per Kategori",
                    color_discrete_sequence=["#7665FF"],
                )
                st.plotly_chart(fig_bar, width="stretch")

        df_harian = (
            df_analisis.groupby(["Tanggal", "Tipe"], as_index=False)["Nominal (IDR)"].sum()
        )
        fig_line = px.line(
            df_harian,
            x="Tanggal",
            y="Nominal (IDR)",
            color="Tipe",
            markers=True,
            title="Pemasukan dan Pengeluaran Harian",
            color_discrete_map={
                "Pemasukan": "#35C997",
                "Pengeluaran": "#F06C8B",
            },
        )
        st.plotly_chart(fig_line, width="stretch")
    else:
        st.info("Belum ada transaksi untuk dianalisis.")

    st.divider()
    st.subheader("Rekomendasi AI")
    st.caption(
        "AI menganalisis ringkasan pemasukan, pengeluaran, saldo, dan kategori. "
        "Data dibaca ulang setiap permintaan. Anda dapat mengubah pertanyaan dan "
        "mengirimkannya lagi setelah setiap jawaban."
    )
    riwayat_pertanyaan_ai = st.session_state.setdefault(
        "riwayat_pertanyaan_ai", []
    )
    for interaksi in riwayat_pertanyaan_ai:
        st.markdown("**Pertanyaan:**")
        st.text(interaksi["pertanyaan"])
        st.markdown("**Jawaban AI:**")
        st.markdown(interaksi["jawaban"])

    api_key = None
    try:
        api_key = st.secrets["GOOGLE_API_KEY"]
    except (KeyError, FileNotFoundError):
        api_key = os.getenv("GOOGLE_API_KEY")

    if not api_key:
        st.warning(
            "API KEY belum dimasukan oleh pemilik program!"
        )

    pertanyaan = st.text_area(
        "Tanyakan sesuatu tentang keuangan",
        placeholder="Contoh: Bagaimana cara mengurangi pengeluaran bulan ini?",
        disabled=not api_key,
    )

    col_rekomendasi, col_pertanyaan = st.columns(2)
    dengan_rekomendasi = col_rekomendasi.button(
        "Buat Rekomendasi Keuangan",
        type="primary",
        disabled=not api_key,
    )
    dengan_pertanyaan = col_pertanyaan.button(
        "Kirim Pertanyaan",
        disabled=not api_key or not pertanyaan.strip(),
    )

    if dengan_rekomendasi or dengan_pertanyaan:
        if not api_key:
            st.error("Google Gemini API belum dikonfigurasi.")
        elif genai is None:
            st.error("Package google-genai belum terpasang.")
        else:
            ringkasan = buat_ringkasan_ai(st.session_state.user_id)
            if ringkasan is None:
                st.warning("Belum ada transaksi tersimpan untuk dianalisis.")
            else:
                if dengan_pertanyaan:
                    konteks_percakapan = "\n".join(
                        f"Pertanyaan sebelumnya: {interaksi['pertanyaan']}\n"
                        f"Jawaban sebelumnya: {interaksi['jawaban']}"
                        for interaksi in riwayat_pertanyaan_ai[-10:]
                    )
                    prompt = (
                        "Jawab pertanyaan berikut menggunakan data keuangan pengguna secara "
                        "konsisten, singkat, konkret, dan dalam bahasa Indonesia. Berikan tepat "
                        "satu jawaban langsung, tanpa alternatif atau jawaban tambahan. Data "
                        "keuangan terbaru adalah sumber utama; jika bertentangan dengan riwayat, "
                        "gunakan data terbaru.\n"
                        f"Riwayat percakapan sebelumnya:\n{konteks_percakapan or '(belum ada)'}\n"
                        f"Pertanyaan pengguna: {pertanyaan.strip()}\n"
                        "Data keuangan terbaru: "
                        + json.dumps(ringkasan, ensure_ascii=False)
                    )
                else:
                    prompt = (
                        "Buat rekomendasi keuangan pribadi yang singkat, konkret, dan mudah dipahami "
                        "berdasarkan data berikut dalam bahasa Indonesia. Berikan tepat 1 rekomendasi "
                        "paling prioritas saja, tanpa rekomendasi atau peringatan tambahan. Data: "
                        + json.dumps(ringkasan, ensure_ascii=False)
                    )
                try:
                    client = genai.Client(api_key=api_key)
                    response = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=prompt,
                    )
                    if not response.text:
                        st.error("AI tidak mengembalikan jawaban.")
                    else:
                        st.success(
                            "Jawaban AI berhasil dibuat."
                            if dengan_pertanyaan
                            else "Rekomendasi AI berhasil dibuat."
                        )
                        if dengan_pertanyaan:
                            riwayat_pertanyaan_ai.append(
                                {
                                    "pertanyaan": pertanyaan.strip(),
                                    "jawaban": response.text,
                                }
                            )
                            st.markdown("**Pertanyaan:**")
                            st.text(pertanyaan.strip())
                            st.markdown("**Jawaban AI:**")
                            st.markdown(response.text)
                        else:
                            st.markdown(response.text)
                except Exception as exc:
                    st.error(f"AI tidak dapat dipanggil: {exc}")
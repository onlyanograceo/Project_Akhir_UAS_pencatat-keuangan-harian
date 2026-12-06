import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path


PASSWORD_ITERATIONS = 600_000


def _database_path():
    configured_path = os.environ.get("APP_DATABASE_PATH")
    if configured_path:
        return Path(configured_path).expanduser()
    return Path(__file__).resolve().parent / "app.sqlite3"


def _connect():
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def inisialisasi_database():
    with closing(_connect()) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_salt BLOB NOT NULL,
                password_hash BLOB NOT NULL
            );
            CREATE TABLE IF NOT EXISTS transactions (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                transaction_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                type TEXT NOT NULL,
                category TEXT NOT NULL,
                amount_idr REAL NOT NULL,
                source_currency TEXT NOT NULL,
                source_amount REAL NOT NULL,
                note TEXT NOT NULL,
                PRIMARY KEY (user_id, transaction_id)
            );
            CREATE TABLE IF NOT EXISTS user_settings (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                monthly_limit REAL NOT NULL DEFAULT 0,
                limit_currency TEXT NOT NULL DEFAULT 'IDR'
            );
            """
        )
        with connection:
            connection.execute(
                "DELETE FROM transactions "
                "WHERE NOT EXISTS (SELECT 1 FROM users WHERE users.id = transactions.user_id)"
            )
            connection.execute(
                "DELETE FROM user_settings "
                "WHERE NOT EXISTS (SELECT 1 FROM users WHERE users.id = user_settings.user_id)"
            )


def buat_pengguna(username, password):
    username = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
        raise ValueError(
            "Username harus 3–32 karakter: huruf, angka, titik, garis bawah, "
            "atau tanda hubung."
        )
    if len(password) < 8:
        raise ValueError("Password harus minimal 8 karakter.")

    salt = secrets.token_bytes(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
    )
    try:
        with closing(_connect()) as connection:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO users (username, password_salt, password_hash) VALUES (?, ?, ?)",
                    (username, salt, password_hash),
                )
                user_id = cursor.lastrowid
                connection.execute(
                    "INSERT INTO user_settings (user_id) VALUES (?)", (user_id,)
                )
                return user_id, username
    except sqlite3.IntegrityError as exc:
        if "users.username" not in str(exc):
            raise
        raise ValueError("Username tersebut sudah digunakan.") from exc


def autentikasi_pengguna(username, password):
    with closing(_connect()) as connection:
        user = connection.execute(
            "SELECT id, username, password_salt, password_hash "
            "FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()

    if user is None:
        return None

    candidate_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        user["password_salt"],
        PASSWORD_ITERATIONS,
    )
    if not hmac.compare_digest(candidate_hash, user["password_hash"]):
        return None
    return user["id"], user["username"]


def ambil_transaksi_pengguna(user_id):
    with closing(_connect()) as connection:
        rows = connection.execute(
            """
            SELECT transaction_id, date, type, category, amount_idr,
                   source_currency, source_amount, note
            FROM transactions
            WHERE user_id = ?
            ORDER BY transaction_id
            """,
            (user_id,),
        ).fetchall()
    return [
        {
            "ID": row["transaction_id"],
            "Tanggal": row["date"],
            "Tipe": row["type"],
            "Kategori": row["category"],
            "Nominal (IDR)": row["amount_idr"],
            "Mata Uang Asal": row["source_currency"],
            "Nominal Asal": row["source_amount"],
            "Catatan": row["note"],
        }
        for row in rows
    ]


def simpan_transaksi_pengguna(user_id, transaksi):
    with closing(_connect()) as connection:
        with connection:
            connection.execute(
                """
                INSERT INTO transactions (
                    user_id, transaction_id, date, type, category, amount_idr,
                    source_currency, source_amount, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    transaksi["ID"],
                    transaksi["Tanggal"],
                    transaksi["Tipe"],
                    transaksi["Kategori"],
                    transaksi["Nominal (IDR)"],
                    transaksi["Mata Uang Asal"],
                    transaksi["Nominal Asal"],
                    transaksi["Catatan"],
                ),
            )


def hapus_transaksi_pengguna(user_id, transaction_id):
    with closing(_connect()) as connection:
        with connection:
            cursor = connection.execute(
                "DELETE FROM transactions WHERE user_id = ? AND transaction_id = ?",
                (user_id, transaction_id),
            )
            return cursor.rowcount == 1


def ambil_pengaturan_pengguna(user_id):
    with closing(_connect()) as connection:
        row = connection.execute(
            "SELECT monthly_limit, limit_currency FROM user_settings WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    if row is None:
        raise RuntimeError("Pengaturan akun tidak ditemukan.")
    return row["monthly_limit"], row["limit_currency"]


def simpan_pengaturan_pengguna(user_id, monthly_limit, limit_currency):
    if limit_currency not in ("IDR", "USD", "EUR"):
        raise ValueError("Mata uang limit tidak valid.")
    with closing(_connect()) as connection:
        with connection:
            cursor = connection.execute(
                """
                UPDATE user_settings
                SET monthly_limit = ?, limit_currency = ?
                WHERE user_id = ?
                """,
                (monthly_limit, limit_currency, user_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Pengaturan akun tidak ditemukan.")

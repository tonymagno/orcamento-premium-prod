import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "database.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password TEXT NOT NULL,
            premium INTEGER DEFAULT 0,
            plan_expires TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS quotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            client_name TEXT NOT NULL,
            total REAL NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (username) REFERENCES users(username)
        )
        """
    )

    cur.execute("PRAGMA table_info(users)")
    colunas = {row[1] for row in cur.fetchall()}

    if "premium" not in colunas:
        cur.execute("ALTER TABLE users ADD COLUMN premium INTEGER DEFAULT 0")

    if "plan_expires" not in colunas:
        cur.execute("ALTER TABLE users ADD COLUMN plan_expires TEXT")

    if "created_at" not in colunas:
        cur.execute("ALTER TABLE users ADD COLUMN created_at TEXT DEFAULT CURRENT_TIMESTAMP")

    conn.commit()
    conn.close()


def create_user(username: str, password: str) -> bool:
    username = (username or "").strip()
    password = (password or "").strip()

    if not username or not password:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            INSERT INTO users (username, password, premium, plan_expires, created_at)
            VALUES (?, ?, 0, NULL, ?)
            """,
            (username, password, datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def login_user(username: str, password: str):
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT username, password, premium, plan_expires, created_at
        FROM users
        WHERE username = ? AND password = ?
        """,
        ((username or "").strip(), (password or "").strip()),
    )

    user = cur.fetchone()
    conn.close()
    return user


def get_user(username: str):
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT username, password, premium, plan_expires, created_at
        FROM users
        WHERE username = ?
        """,
        ((username or "").strip(),),
    )

    user = cur.fetchone()
    conn.close()
    return user


def save_quote(username: str, client_name: str, total: float) -> int:
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    created_at = datetime.now().isoformat(timespec="seconds")

    cur.execute(
        """
        INSERT INTO quotes (username, client_name, total, created_at)
        VALUES (?, ?, ?, ?)
        """,
        ((username or "").strip(), (client_name or "").strip(), float(total), created_at),
    )

    conn.commit()
    quote_id = cur.lastrowid
    conn.close()
    return quote_id


def get_quotes(username: str, limit: int = 10) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT id, username, client_name, total, created_at
        FROM quotes
        WHERE username = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        ((username or "").strip(), int(limit)),
    )

    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]
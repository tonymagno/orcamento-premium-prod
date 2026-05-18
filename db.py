import os
from datetime import datetime
from typing import Optional

import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()


def get_connection():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL não encontrada nas variáveis de ambiente.")
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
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
            id BIGSERIAL PRIMARY KEY,
            username TEXT NOT NULL,
            client_name TEXT NOT NULL,
            total NUMERIC(12, 2) NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (username) REFERENCES users(username)
        )
        """
    )

    cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS premium INTEGER DEFAULT 0")
    cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS plan_expires TEXT")
    cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at TEXT DEFAULT CURRENT_TIMESTAMP")

    conn.commit()
    cur.close()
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
            VALUES (%s, %s, 0, NULL, %s)
            """,
            (username, password, datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()
        return True
    except psycopg2.IntegrityError:
        conn.rollback()
        return False
    finally:
        cur.close()
        conn.close()


def login_user(username: str, password: str):
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT username, password, premium, plan_expires, created_at
        FROM users
        WHERE username = %s AND password = %s
        """,
        ((username or "").strip(), (password or "").strip()),
    )

    user = cur.fetchone()
    cur.close()
    conn.close()
    return dict(user) if user else None


def get_user(username: str):
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT username, password, premium, plan_expires, created_at
        FROM users
        WHERE username = %s
        """,
        ((username or "").strip(),),
    )

    user = cur.fetchone()
    cur.close()
    conn.close()
    return dict(user) if user else None


def save_quote(username: str, client_name: str, total: float) -> int:
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    created_at = datetime.now().isoformat(timespec="seconds")

    cur.execute(
        """
        INSERT INTO quotes (username, client_name, total, created_at)
        VALUES (%s, %s, %s, %s)
        RETURNING id
        """,
        ((username or "").strip(), (client_name or "").strip(), float(total), created_at),
    )

    quote_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return int(quote_id)


def get_quotes(username: str, limit: int = 10) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT id, username, client_name, total, created_at
        FROM quotes
        WHERE username = %s
        ORDER BY id DESC
        LIMIT %s
        """,
        ((username or "").strip(), int(limit)),
    )

    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(row) for row in rows]
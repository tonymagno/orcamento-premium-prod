<<<<<<< HEAD
import json
import os
from datetime import datetime, timedelta
from typing import Optional

import psycopg2
from psycopg2 import IntegrityError
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "TonyMag").strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "446190").strip()
ADMIN_PLAN_NAME = "premium"
ADMIN_MONTHLY_LIMIT = 999999
ADMIN_EXPIRES_DAYS = 3650  # cerca de 10 anos

DEFAULT_TRIAL_LIMIT = 3
DEFAULT_MONTHLY_PLAN_LIMIT = int(os.getenv("MONTHLY_PLAN_LIMIT", "60"))


# =====================================================
# CONEXÃO
# =====================================================

def get_connection():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL não encontrada nas variáveis de ambiente.")
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    return conn


# =====================================================
# HELPERS
# =====================================================

def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _future_iso(days: int) -> str:
    return (datetime.now() + timedelta(days=days)).isoformat(timespec="seconds")


def _safe_json_dumps(value) -> str:
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return "[]"


def _ensure_admin_user(cur) -> None:
    if not ADMIN_USERNAME or not ADMIN_PASSWORD:
        return

    expires = _future_iso(ADMIN_EXPIRES_DAYS)

    cur.execute(
        """
        INSERT INTO users (
            username, password, role, premium, plan_name, plan_expires,
            monthly_limit, quotes_used_month, quotes_month_key,
            last_payment_id, created_at, updated_at, email,
            reset_token, reset_token_expires
        )
        VALUES (%s, %s, 'admin', 1, %s, %s, %s, 0, '', '', %s, %s, '', '', '')
        ON CONFLICT (username)
        DO UPDATE SET
            password = EXCLUDED.password,
            role = 'admin',
            premium = 1,
            plan_name = EXCLUDED.plan_name,
            plan_expires = EXCLUDED.plan_expires,
            monthly_limit = EXCLUDED.monthly_limit,
            updated_at = EXCLUDED.updated_at
        """,
        (
            ADMIN_USERNAME,
            ADMIN_PASSWORD,
            ADMIN_PLAN_NAME,
            expires,
            ADMIN_MONTHLY_LIMIT,
            _now_iso(),
            _now_iso(),
        ),
    )


def _ensure_column(cur, table_name: str, column_name: str, definition_sql: str) -> None:
    cur.execute(f"ALTER TABLE {table_name} ADD COLUMN IF NOT EXISTS {column_name} {definition_sql}")


def _ensure_index(cur, index_sql: str) -> None:
    cur.execute(index_sql)


def _user_select_columns() -> str:
    return """
        username, password, role, premium, plan_name, plan_expires,
        monthly_limit, quotes_used_month, quotes_month_key,
        last_payment_id, created_at, updated_at,
        email, reset_token, reset_token_expires
    """


# =====================================================
# BANCO / ESTRUTURA
# =====================================================

def init_db() -> None:
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            premium INTEGER NOT NULL DEFAULT 1,
            plan_name TEXT NOT NULL DEFAULT 'teste',
            plan_expires TEXT,
            monthly_limit INTEGER NOT NULL DEFAULT 3,
            quotes_used_month INTEGER NOT NULL DEFAULT 0,
            quotes_month_key TEXT NOT NULL DEFAULT '',
            last_payment_id TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT '',
            email TEXT NOT NULL DEFAULT '',
            reset_token TEXT NOT NULL DEFAULT '',
            reset_token_expires TEXT NOT NULL DEFAULT ''
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS quotes (
            id BIGSERIAL PRIMARY KEY,
            username TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
            client_name TEXT NOT NULL,
            total NUMERIC(12, 2) NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS payments (
            id BIGSERIAL PRIMARY KEY,
            username TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
            plan_name TEXT NOT NULL,
            payment_id TEXT UNIQUE,
            status TEXT NOT NULL,
            amount NUMERIC(12, 2) NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS admin_activities (
            id BIGSERIAL PRIMARY KEY,
            actor_username TEXT NOT NULL,
            action TEXT NOT NULL,
            target_username TEXT,
            details TEXT,
            created_at TEXT NOT NULL
        )
        """
    )

    # Estrutura do usuário
    _ensure_column(cur, "users", "role", "TEXT NOT NULL DEFAULT 'user'")
    _ensure_column(cur, "users", "premium", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "users", "plan_name", "TEXT NOT NULL DEFAULT 'teste'")
    _ensure_column(cur, "users", "plan_expires", "TEXT")
    _ensure_column(cur, "users", "monthly_limit", "INTEGER NOT NULL DEFAULT 3")
    _ensure_column(cur, "users", "quotes_used_month", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(cur, "users", "quotes_month_key", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "last_payment_id", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "created_at", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "updated_at", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "email", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "reset_token", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "reset_token_expires", "TEXT NOT NULL DEFAULT ''")

    # Estrutura de quotes mais completa, sem quebrar o uso atual
    _ensure_column(cur, "quotes", "business_name", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "quotes", "services_json", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "quotes", "subtotal", "NUMERIC(12, 2) NOT NULL DEFAULT 0")
    _ensure_column(cur, "quotes", "discount", "NUMERIC(12, 2) NOT NULL DEFAULT 0")
    _ensure_column(cur, "quotes", "extra_fee", "NUMERIC(12, 2) NOT NULL DEFAULT 0")
    _ensure_column(cur, "quotes", "notes", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "quotes", "valid_until", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "quotes", "approved", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(cur, "quotes", "approved_at", "TEXT NOT NULL DEFAULT ''")

    _ensure_index(
        cur,
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_payments_payment_id
        ON payments(payment_id)
        """,
    )

    _ensure_admin_user(cur)

    conn.commit()
    cur.close()
    conn.close()


# =====================================================
# USUÁRIOS
# =====================================================

def create_user(
    username: str,
    password: str,
    role: str = "user",
    plan_name: str = "teste",
    premium: int = 1,
    plan_expires: Optional[str] = None,
    monthly_limit: int = DEFAULT_TRIAL_LIMIT,
    email: str = "",
) -> bool:
    username = (username or "").strip()
    password = (password or "").strip()
    email = (email or "").strip().lower()

    if not username or not password:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    try:
        if plan_expires is None:
            plan_expires = _future_iso(7)

        cur.execute(
            """
            INSERT INTO users (
                username, password, role, premium, plan_name, plan_expires,
                monthly_limit, quotes_used_month, quotes_month_key,
                last_payment_id, created_at, updated_at, email,
                reset_token, reset_token_expires
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, 0, '', '', %s, %s, %s, '', '')
            """,
            (
                username,
                password,
                role or "user",
                int(premium or 1),
                plan_name or "teste",
                plan_expires,
                int(monthly_limit or 3),
                _now_iso(),
                _now_iso(),
                email,
            ),
        )
        conn.commit()
        return True
    except IntegrityError:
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
        f"""
        SELECT {_user_select_columns()}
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
        f"""
        SELECT {_user_select_columns()}
        FROM users
        WHERE username = %s
        """,
        ((username or "").strip(),),
    )

    user = cur.fetchone()
    cur.close()
    conn.close()
    return dict(user) if user else None


def get_user_by_reset_token(token: str):
    token = (token or "").strip()
    if not token:
        return None

    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        f"""
        SELECT {_user_select_columns()}
        FROM users
        WHERE reset_token = %s
        LIMIT 1
        """,
        (token,),
    )

    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else None


def is_admin(username: str) -> bool:
    user = get_user(username)
    if not user:
        return False
    return str(user.get("role") or "").lower() == "admin"


def set_user_role(username: str, role: str) -> bool:
    username = (username or "").strip()
    role = (role or "user").strip().lower()
    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET role = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (role, _now_iso(), username),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


def update_subscription(
    username: str,
    plan_name: str,
    premium: int,
    plan_expires: Optional[str],
    monthly_limit: int,
    payment_id: Optional[str] = None,
) -> bool:
    username = (username or "").strip()
    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET premium = %s,
            plan_name = %s,
            plan_expires = %s,
            monthly_limit = %s,
            last_payment_id = COALESCE(%s, last_payment_id),
            updated_at = %s
        WHERE username = %s
        """,
        (
            int(premium or 0),
            (plan_name or "teste").strip().lower(),
            plan_expires,
            int(monthly_limit or 0),
            payment_id,
            _now_iso(),
            username,
        ),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


def set_last_payment_id(username: str, payment_id: str) -> bool:
    username = (username or "").strip()
    payment_id = (payment_id or "").strip()
    if not username or not payment_id:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET last_payment_id = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (payment_id, _now_iso(), username),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


def activate_plan(
    username: str,
    plan_name: str = "mensal",
    days: int = 30,
    monthly_limit: int = DEFAULT_MONTHLY_PLAN_LIMIT,
    payment_id: Optional[str] = None,
) -> bool:
    expires = _future_iso(days)
    return update_subscription(
        username=username,
        plan_name=plan_name,
        premium=1,
        plan_expires=expires,
        monthly_limit=monthly_limit,
        payment_id=payment_id,
    )


def expire_plan(username: str) -> bool:
    username = (username or "").strip()
    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    expired = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")

    cur.execute(
        """
        UPDATE users
        SET premium = 0,
            updated_at = %s,
            plan_expires = %s
        WHERE username = %s
        """,
        (_now_iso(), expired, username),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


# =====================================================
# ACESSO / LIMITE DE ORÇAMENTOS
# =====================================================

def verify_plan_access(username: str) -> bool:
    user = get_user(username)
    if not user:
        return False

    if is_admin(username):
        return True

    premium = int(user.get("premium") or 0)
    plan_name = str(user.get("plan_name") or "").lower()
    plan_expires = user.get("plan_expires")

    if premium != 1:
        return False

    if plan_name == "premium":
        return True

    if not plan_expires:
        return False

    try:
        return datetime.fromisoformat(str(plan_expires)) > datetime.now()
    except Exception:
        return False


def can_create_quote(username: str) -> bool:
    user = get_user(username)
    if not user:
        return False

    if is_admin(username):
        return True

    if not verify_plan_access(username):
        return False

    plan_name = str(user.get("plan_name") or "teste").lower()
    if plan_name == "premium":
        return True

    monthly_limit = int(user.get("monthly_limit") or 0)
    if monthly_limit <= 0:
        return True

    current_key = datetime.now().strftime("%Y-%m")
    stored_key = str(user.get("quotes_month_key") or "")
    used = int(user.get("quotes_used_month") or 0)

    if stored_key != current_key:
        return True

    return used < monthly_limit


def reset_monthly_usage(username: str) -> bool:
    username = (username or "").strip()
    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET quotes_used_month = 0,
            quotes_month_key = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (datetime.now().strftime("%Y-%m"), _now_iso(), username),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


def increment_quote_usage(username: str) -> bool:
    username = (username or "").strip()
    if not username:
        return False

    if is_admin(username):
        return True

    user = get_user(username)
    if not user:
        return False

    current_key = datetime.now().strftime("%Y-%m")
    stored_key = str(user.get("quotes_month_key") or "")
    used = int(user.get("quotes_used_month") or 0)

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    if stored_key != current_key:
        cur.execute(
            """
            UPDATE users
            SET quotes_used_month = 1,
                quotes_month_key = %s,
                updated_at = %s
            WHERE username = %s
            """,
            (current_key, _now_iso(), username),
        )
    else:
        cur.execute(
            """
            UPDATE users
            SET quotes_used_month = %s,
                quotes_month_key = %s,
                updated_at = %s
            WHERE username = %s
            """,
            (used + 1, current_key, _now_iso(), username),
        )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


# =====================================================
# ORÇAMENTOS
# =====================================================

def save_quote(
    username: str,
    client_name: str,
    total: float,
    business_name: str = "",
    services_json: str = "",
    subtotal: float = 0.0,
    discount: float = 0.0,
    extra_fee: float = 0.0,
    notes: str = "",
    valid_until: str = "",
) -> int:
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    created_at = _now_iso()

    if not services_json:
        services_json = "[]"

    cur.execute(
        """
        INSERT INTO quotes (
            username, client_name, total, created_at,
            business_name, services_json, subtotal, discount,
            extra_fee, notes, valid_until, approved, approved_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, '')
        RETURNING id
        """,
        (
            (username or "").strip(),
            (client_name or "").strip(),
            float(total),
            created_at,
            (business_name or "").strip(),
            services_json,
            float(subtotal or 0.0),
            float(discount or 0.0),
            float(extra_fee or 0.0),
            (notes or "").strip(),
            (valid_until or "").strip(),
        ),
    )

    quote_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()

    increment_quote_usage(username)
    return int(quote_id)


def mark_quote_approved(quote_id: int, approved: bool = True) -> bool:
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE quotes
        SET approved = %s,
            approved_at = %s
        WHERE id = %s
        """,
        (1 if approved else 0, _now_iso() if approved else "", int(quote_id)),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


def get_quotes(username: str, limit: int = 10) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT
            id, username, client_name, total, created_at,
            business_name, subtotal, discount, extra_fee,
            notes, valid_until, approved, approved_at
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


def list_quotes(limit: int = 100) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT
            id, username, client_name, total, created_at,
            business_name, subtotal, discount, extra_fee,
            notes, valid_until, approved, approved_at
        FROM quotes
        ORDER BY id DESC
        LIMIT %s
        """,
        (int(limit),),
    )

    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(row) for row in rows]


def get_quote_by_id(quote_id: int):
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT
            id, username, client_name, total, created_at,
            business_name, subtotal, discount, extra_fee,
            notes, valid_until, approved, approved_at
        FROM quotes
        WHERE id = %s
        """,
        (int(quote_id),),
    )

    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else None


# =====================================================
# PAGAMENTOS
# =====================================================

def record_payment(
    username: str,
    plan_name: str,
    payment_id: str,
    status: str,
    amount: float,
) -> bool:
    username = (username or "").strip()
    plan_name = (plan_name or "").strip().lower()
    payment_id = (payment_id or "").strip()
    status = (status or "").strip().lower()

    if not username or not payment_id:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            INSERT INTO payments (username, plan_name, payment_id, status, amount, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (payment_id)
            DO UPDATE SET
                status = EXCLUDED.status,
                amount = EXCLUDED.amount,
                plan_name = EXCLUDED.plan_name,
                username = EXCLUDED.username
            """,
            (username, plan_name, payment_id, status, float(amount), _now_iso()),
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        cur.close()
        conn.close()


def list_payments(limit: int = 100) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT id, username, plan_name, payment_id, status, amount, created_at
        FROM payments
        ORDER BY id DESC
        LIMIT %s
        """,
        (int(limit),),
    )

    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(row) for row in rows]


# =====================================================
# HISTÓRICO ADMINISTRATIVO
# =====================================================

def log_admin_activity(
    actor_username: str,
    action: str,
    target_username: Optional[str] = None,
    details: Optional[str] = None,
) -> bool:
    actor_username = (actor_username or "").strip()
    action = (action or "").strip()
    target_username = (target_username or "").strip() if target_username else None
    details = (details or "").strip() if details else None

    if not actor_username or not action:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            INSERT INTO admin_activities (
                actor_username, action, target_username, details, created_at
            )
            VALUES (%s, %s, %s, %s, %s)
            """,
            (actor_username, action, target_username, details, _now_iso()),
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        cur.close()
        conn.close()


def list_admin_activities(limit: int = 200) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT id, actor_username, action, target_username, details, created_at
        FROM admin_activities
        ORDER BY id DESC
        LIMIT %s
        """,
        (int(limit),),
    )

    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(row) for row in rows]


# =====================================================
# ADMIN
# =====================================================

def list_users(limit: int = 200) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT
            username, role, premium, plan_name, plan_expires,
            monthly_limit, quotes_used_month, quotes_month_key,
            last_payment_id, created_at, updated_at,
            email, reset_token, reset_token_expires
        FROM users
        ORDER BY created_at DESC, username ASC
        LIMIT %s
        """,
        (int(limit),),
    )

    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(row) for row in rows]


def get_admin_summary() -> dict:
    users = list_users(10000)
    payments = list_payments(10000)
    quotes = list_quotes(10000)

    now = datetime.now()
    soon_limit = now + timedelta(days=7)

    total_users = len(users)
    admins = 0
    premium_users = 0
    active_users = 0
    plan_counter = {}
    expiring_soon = []

    for user in users:
        role = str(user.get("role") or "user").lower()
        premium = int(user.get("premium") or 0)
        plan_name = str(user.get("plan_name") or "teste").lower()
        expires = user.get("plan_expires")

        plan_counter[plan_name] = plan_counter.get(plan_name, 0) + 1

        if role == "admin":
            admins += 1

        if premium == 1:
            premium_users += 1

        if premium == 1 and expires:
            try:
                exp_dt = datetime.fromisoformat(str(expires))
                if exp_dt > now:
                    active_users += 1
                    if exp_dt <= soon_limit:
                        expiring_soon.append(
                            {
                                "username": user.get("username"),
                                "plan_name": plan_name,
                                "plan_expires": exp_dt.isoformat(timespec="seconds"),
                            }
                        )
            except Exception:
                pass

    approved_payments = sum(1 for p in payments if str(p.get("status") or "").lower() == "approved")

    return {
        "total_users": total_users,
        "admins": admins,
        "premium_users": premium_users,
        "active_users": active_users,
        "plan_counts": plan_counter,
        "total_quotes": len(quotes),
        "total_payments": len(payments),
        "approved_payments": approved_payments,
        "expiring_soon": expiring_soon[:20],
        "recent_payments": payments[:20],
        "recent_users": users[:20],
    }


# =====================================================
# ALIASES DE COMPATIBILIDADE
# =====================================================

def ativar_plano(username: str, dias: int = 30, monthly_limit: int = DEFAULT_MONTHLY_PLAN_LIMIT, plan_name: str = "mensal", payment_id: Optional[str] = None) -> bool:
    return activate_plan(
        username=username,
        plan_name=plan_name,
        days=dias,
        monthly_limit=monthly_limit,
        payment_id=payment_id,
    )


def expirar_plano(username: str) -> bool:
    return expire_plan(username)


def verificar_acesso(username: str) -> bool:
    return verify_plan_access(username)


def pode_criar_orcamento(username: str) -> bool:
    return can_create_quote(username)


def usuario_eh_admin(username: str) -> bool:
    return is_admin(username)


def resetar_uso_mensal(username: str) -> bool:
    return reset_monthly_usage(username)


def incrementar_uso_orcamento(username: str) -> bool:
    return increment_quote_usage(username)


# =====================================================
# SEGURANÇA / SENHA
# =====================================================

def update_user_password(
    username: str,
    new_password: str,
) -> bool:
    username = (username or "").strip()
    new_password = (new_password or "").strip()

    if not username or not new_password:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET password = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (
            new_password,
            _now_iso(),
            username,
        ),
    )

    conn.commit()

    affected = cur.rowcount

    cur.close()
    conn.close()

    return affected > 0


def update_user_email(
    username: str,
    email: str,
) -> bool:
    username = (username or "").strip()
    email = (email or "").strip().lower()

    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET email = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (
            email,
            _now_iso(),
            username,
        ),
    )

    conn.commit()

    affected = cur.rowcount

    cur.close()
    conn.close()

    return affected > 0


def create_reset_token(
    username: str,
    token: str,
    expires_at: str,
) -> bool:
    username = (username or "").strip()

    if not username or not token:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET reset_token = %s,
            reset_token_expires = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (
            token,
            expires_at,
            _now_iso(),
            username,
        ),
    )

    conn.commit()

    affected = cur.rowcount

    cur.close()
    conn.close()

    return affected > 0


def clear_reset_token(username: str) -> bool:
    username = (username or "").strip()

    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET reset_token = '',
            reset_token_expires = '',
            updated_at = %s
        WHERE username = %s
        """,
        (
            _now_iso(),
            username,
        ),
    )

    conn.commit()

    affected = cur.rowcount

    cur.close()
    conn.close()

=======
import json
import os
from datetime import datetime, timedelta
from typing import Optional

import psycopg2
from psycopg2 import IntegrityError
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "TonyMag").strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "446190").strip()
ADMIN_PLAN_NAME = "premium"
ADMIN_MONTHLY_LIMIT = 999999
ADMIN_EXPIRES_DAYS = 3650  # cerca de 10 anos

DEFAULT_TRIAL_LIMIT = 3
DEFAULT_MONTHLY_PLAN_LIMIT = int(os.getenv("MONTHLY_PLAN_LIMIT", "60"))


# =====================================================
# CONEXÃO
# =====================================================

def get_connection():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL não encontrada nas variáveis de ambiente.")
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    return conn


# =====================================================
# HELPERS
# =====================================================

def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _future_iso(days: int) -> str:
    return (datetime.now() + timedelta(days=days)).isoformat(timespec="seconds")


def _safe_json_dumps(value) -> str:
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return "[]"


def _ensure_admin_user(cur) -> None:
    if not ADMIN_USERNAME or not ADMIN_PASSWORD:
        return

    expires = _future_iso(ADMIN_EXPIRES_DAYS)

    cur.execute(
        """
        INSERT INTO users (
            username, password, role, premium, plan_name, plan_expires,
            monthly_limit, quotes_used_month, quotes_month_key,
            last_payment_id, created_at, updated_at, email,
            reset_token, reset_token_expires
        )
        VALUES (%s, %s, 'admin', 1, %s, %s, %s, 0, '', '', %s, %s, '', '', '')
        ON CONFLICT (username)
        DO UPDATE SET
            password = EXCLUDED.password,
            role = 'admin',
            premium = 1,
            plan_name = EXCLUDED.plan_name,
            plan_expires = EXCLUDED.plan_expires,
            monthly_limit = EXCLUDED.monthly_limit,
            updated_at = EXCLUDED.updated_at
        """,
        (
            ADMIN_USERNAME,
            ADMIN_PASSWORD,
            ADMIN_PLAN_NAME,
            expires,
            ADMIN_MONTHLY_LIMIT,
            _now_iso(),
            _now_iso(),
        ),
    )


def _ensure_column(cur, table_name: str, column_name: str, definition_sql: str) -> None:
    cur.execute(f"ALTER TABLE {table_name} ADD COLUMN IF NOT EXISTS {column_name} {definition_sql}")


def _ensure_index(cur, index_sql: str) -> None:
    cur.execute(index_sql)


def _user_select_columns() -> str:
    return """
        username, password, role, premium, plan_name, plan_expires,
        monthly_limit, quotes_used_month, quotes_month_key,
        last_payment_id, created_at, updated_at,
        email, reset_token, reset_token_expires
    """


# =====================================================
# BANCO / ESTRUTURA
# =====================================================

def init_db() -> None:
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            premium INTEGER NOT NULL DEFAULT 1,
            plan_name TEXT NOT NULL DEFAULT 'teste',
            plan_expires TEXT,
            monthly_limit INTEGER NOT NULL DEFAULT 3,
            quotes_used_month INTEGER NOT NULL DEFAULT 0,
            quotes_month_key TEXT NOT NULL DEFAULT '',
            last_payment_id TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT '',
            email TEXT NOT NULL DEFAULT '',
            reset_token TEXT NOT NULL DEFAULT '',
            reset_token_expires TEXT NOT NULL DEFAULT ''
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS quotes (
            id BIGSERIAL PRIMARY KEY,
            username TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
            client_name TEXT NOT NULL,
            total NUMERIC(12, 2) NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS payments (
            id BIGSERIAL PRIMARY KEY,
            username TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
            plan_name TEXT NOT NULL,
            payment_id TEXT UNIQUE,
            status TEXT NOT NULL,
            amount NUMERIC(12, 2) NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS admin_activities (
            id BIGSERIAL PRIMARY KEY,
            actor_username TEXT NOT NULL,
            action TEXT NOT NULL,
            target_username TEXT,
            details TEXT,
            created_at TEXT NOT NULL
        )
        """
    )

    # Estrutura do usuário
    _ensure_column(cur, "users", "role", "TEXT NOT NULL DEFAULT 'user'")
    _ensure_column(cur, "users", "premium", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "users", "plan_name", "TEXT NOT NULL DEFAULT 'teste'")
    _ensure_column(cur, "users", "plan_expires", "TEXT")
    _ensure_column(cur, "users", "monthly_limit", "INTEGER NOT NULL DEFAULT 3")
    _ensure_column(cur, "users", "quotes_used_month", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(cur, "users", "quotes_month_key", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "last_payment_id", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "created_at", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "updated_at", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "email", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "reset_token", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "reset_token_expires", "TEXT NOT NULL DEFAULT ''")

    # Estrutura de quotes mais completa, sem quebrar o uso atual
    _ensure_column(cur, "quotes", "business_name", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "quotes", "services_json", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "quotes", "subtotal", "NUMERIC(12, 2) NOT NULL DEFAULT 0")
    _ensure_column(cur, "quotes", "discount", "NUMERIC(12, 2) NOT NULL DEFAULT 0")
    _ensure_column(cur, "quotes", "extra_fee", "NUMERIC(12, 2) NOT NULL DEFAULT 0")
    _ensure_column(cur, "quotes", "notes", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "quotes", "valid_until", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "quotes", "approved", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(cur, "quotes", "approved_at", "TEXT NOT NULL DEFAULT ''")

    _ensure_index(
        cur,
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_payments_payment_id
        ON payments(payment_id)
        """,
    )

    _ensure_admin_user(cur)

    conn.commit()
    cur.close()
    conn.close()


# =====================================================
# USUÁRIOS
# =====================================================

def create_user(
    username: str,
    password: str,
    role: str = "user",
    plan_name: str = "teste",
    premium: int = 1,
    plan_expires: Optional[str] = None,
    monthly_limit: int = DEFAULT_TRIAL_LIMIT,
    email: str = "",
) -> bool:
    username = (username or "").strip()
    password = (password or "").strip()
    email = (email or "").strip().lower()

    if not username or not password:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    try:
        if plan_expires is None:
            plan_expires = _future_iso(7)

        cur.execute(
            """
            INSERT INTO users (
                username, password, role, premium, plan_name, plan_expires,
                monthly_limit, quotes_used_month, quotes_month_key,
                last_payment_id, created_at, updated_at, email,
                reset_token, reset_token_expires
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, 0, '', '', %s, %s, %s, '', '')
            """,
            (
                username,
                password,
                role or "user",
                int(premium or 1),
                plan_name or "teste",
                plan_expires,
                int(monthly_limit or 3),
                _now_iso(),
                _now_iso(),
                email,
            ),
        )
        conn.commit()
        return True
    except IntegrityError:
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
        f"""
        SELECT {_user_select_columns()}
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
        f"""
        SELECT {_user_select_columns()}
        FROM users
        WHERE username = %s
        """,
        ((username or "").strip(),),
    )

    user = cur.fetchone()
    cur.close()
    conn.close()
    return dict(user) if user else None


def get_user_by_reset_token(token: str):
    token = (token or "").strip()
    if not token:
        return None

    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        f"""
        SELECT {_user_select_columns()}
        FROM users
        WHERE reset_token = %s
        LIMIT 1
        """,
        (token,),
    )

    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else None


def is_admin(username: str) -> bool:
    user = get_user(username)
    if not user:
        return False
    return str(user.get("role") or "").lower() == "admin"


def set_user_role(username: str, role: str) -> bool:
    username = (username or "").strip()
    role = (role or "user").strip().lower()
    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET role = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (role, _now_iso(), username),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


def update_subscription(
    username: str,
    plan_name: str,
    premium: int,
    plan_expires: Optional[str],
    monthly_limit: int,
    payment_id: Optional[str] = None,
) -> bool:
    username = (username or "").strip()
    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET premium = %s,
            plan_name = %s,
            plan_expires = %s,
            monthly_limit = %s,
            last_payment_id = COALESCE(%s, last_payment_id),
            updated_at = %s
        WHERE username = %s
        """,
        (
            int(premium or 0),
            (plan_name or "teste").strip().lower(),
            plan_expires,
            int(monthly_limit or 0),
            payment_id,
            _now_iso(),
            username,
        ),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


def set_last_payment_id(username: str, payment_id: str) -> bool:
    username = (username or "").strip()
    payment_id = (payment_id or "").strip()
    if not username or not payment_id:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET last_payment_id = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (payment_id, _now_iso(), username),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


def activate_plan(
    username: str,
    plan_name: str = "mensal",
    days: int = 30,
    monthly_limit: int = DEFAULT_MONTHLY_PLAN_LIMIT,
    payment_id: Optional[str] = None,
) -> bool:
    expires = _future_iso(days)
    return update_subscription(
        username=username,
        plan_name=plan_name,
        premium=1,
        plan_expires=expires,
        monthly_limit=monthly_limit,
        payment_id=payment_id,
    )


def expire_plan(username: str) -> bool:
    username = (username or "").strip()
    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    expired = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")

    cur.execute(
        """
        UPDATE users
        SET premium = 0,
            updated_at = %s,
            plan_expires = %s
        WHERE username = %s
        """,
        (_now_iso(), expired, username),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


# =====================================================
# ACESSO / LIMITE DE ORÇAMENTOS
# =====================================================

def verify_plan_access(username: str) -> bool:
    user = get_user(username)
    if not user:
        return False

    if is_admin(username):
        return True

    premium = int(user.get("premium") or 0)
    plan_name = str(user.get("plan_name") or "").lower()
    plan_expires = user.get("plan_expires")

    if premium != 1:
        return False

    if plan_name == "premium":
        return True

    if not plan_expires:
        return False

    try:
        return datetime.fromisoformat(str(plan_expires)) > datetime.now()
    except Exception:
        return False


def can_create_quote(username: str) -> bool:
    user = get_user(username)
    if not user:
        return False

    if is_admin(username):
        return True

    if not verify_plan_access(username):
        return False

    plan_name = str(user.get("plan_name") or "teste").lower()
    if plan_name == "premium":
        return True

    monthly_limit = int(user.get("monthly_limit") or 0)
    if monthly_limit <= 0:
        return True

    current_key = datetime.now().strftime("%Y-%m")
    stored_key = str(user.get("quotes_month_key") or "")
    used = int(user.get("quotes_used_month") or 0)

    if stored_key != current_key:
        return True

    return used < monthly_limit


def reset_monthly_usage(username: str) -> bool:
    username = (username or "").strip()
    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET quotes_used_month = 0,
            quotes_month_key = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (datetime.now().strftime("%Y-%m"), _now_iso(), username),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


def increment_quote_usage(username: str) -> bool:
    username = (username or "").strip()
    if not username:
        return False

    if is_admin(username):
        return True

    user = get_user(username)
    if not user:
        return False

    current_key = datetime.now().strftime("%Y-%m")
    stored_key = str(user.get("quotes_month_key") or "")
    used = int(user.get("quotes_used_month") or 0)

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    if stored_key != current_key:
        cur.execute(
            """
            UPDATE users
            SET quotes_used_month = 1,
                quotes_month_key = %s,
                updated_at = %s
            WHERE username = %s
            """,
            (current_key, _now_iso(), username),
        )
    else:
        cur.execute(
            """
            UPDATE users
            SET quotes_used_month = %s,
                quotes_month_key = %s,
                updated_at = %s
            WHERE username = %s
            """,
            (used + 1, current_key, _now_iso(), username),
        )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


# =====================================================
# ORÇAMENTOS
# =====================================================

def save_quote(
    username: str,
    client_name: str,
    total: float,
    business_name: str = "",
    services_json: str = "",
    subtotal: float = 0.0,
    discount: float = 0.0,
    extra_fee: float = 0.0,
    notes: str = "",
    valid_until: str = "",
) -> int:
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    created_at = _now_iso()

    if not services_json:
        services_json = "[]"

    cur.execute(
        """
        INSERT INTO quotes (
            username, client_name, total, created_at,
            business_name, services_json, subtotal, discount,
            extra_fee, notes, valid_until, approved, approved_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, '')
        RETURNING id
        """,
        (
            (username or "").strip(),
            (client_name or "").strip(),
            float(total),
            created_at,
            (business_name or "").strip(),
            services_json,
            float(subtotal or 0.0),
            float(discount or 0.0),
            float(extra_fee or 0.0),
            (notes or "").strip(),
            (valid_until or "").strip(),
        ),
    )

    quote_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()

    increment_quote_usage(username)
    return int(quote_id)


def mark_quote_approved(quote_id: int, approved: bool = True) -> bool:
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE quotes
        SET approved = %s,
            approved_at = %s
        WHERE id = %s
        """,
        (1 if approved else 0, _now_iso() if approved else "", int(quote_id)),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


def get_quotes(username: str, limit: int = 10) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT
            id, username, client_name, total, created_at,
            business_name, subtotal, discount, extra_fee,
            notes, valid_until, approved, approved_at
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


def list_quotes(limit: int = 100) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT
            id, username, client_name, total, created_at,
            business_name, subtotal, discount, extra_fee,
            notes, valid_until, approved, approved_at
        FROM quotes
        ORDER BY id DESC
        LIMIT %s
        """,
        (int(limit),),
    )

    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(row) for row in rows]


def get_quote_by_id(quote_id: int):
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT
            id, username, client_name, total, created_at,
            business_name, subtotal, discount, extra_fee,
            notes, valid_until, approved, approved_at
        FROM quotes
        WHERE id = %s
        """,
        (int(quote_id),),
    )

    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else None


# =====================================================
# PAGAMENTOS
# =====================================================

def record_payment(
    username: str,
    plan_name: str,
    payment_id: str,
    status: str,
    amount: float,
) -> bool:
    username = (username or "").strip()
    plan_name = (plan_name or "").strip().lower()
    payment_id = (payment_id or "").strip()
    status = (status or "").strip().lower()

    if not username or not payment_id:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            INSERT INTO payments (username, plan_name, payment_id, status, amount, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (payment_id)
            DO UPDATE SET
                status = EXCLUDED.status,
                amount = EXCLUDED.amount,
                plan_name = EXCLUDED.plan_name,
                username = EXCLUDED.username
            """,
            (username, plan_name, payment_id, status, float(amount), _now_iso()),
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        cur.close()
        conn.close()


def list_payments(limit: int = 100) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT id, username, plan_name, payment_id, status, amount, created_at
        FROM payments
        ORDER BY id DESC
        LIMIT %s
        """,
        (int(limit),),
    )

    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(row) for row in rows]


# =====================================================
# HISTÓRICO ADMINISTRATIVO
# =====================================================

def log_admin_activity(
    actor_username: str,
    action: str,
    target_username: Optional[str] = None,
    details: Optional[str] = None,
) -> bool:
    actor_username = (actor_username or "").strip()
    action = (action or "").strip()
    target_username = (target_username or "").strip() if target_username else None
    details = (details or "").strip() if details else None

    if not actor_username or not action:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            INSERT INTO admin_activities (
                actor_username, action, target_username, details, created_at
            )
            VALUES (%s, %s, %s, %s, %s)
            """,
            (actor_username, action, target_username, details, _now_iso()),
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        cur.close()
        conn.close()


def list_admin_activities(limit: int = 200) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT id, actor_username, action, target_username, details, created_at
        FROM admin_activities
        ORDER BY id DESC
        LIMIT %s
        """,
        (int(limit),),
    )

    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(row) for row in rows]


# =====================================================
# ADMIN
# =====================================================

def list_users(limit: int = 200) -> list[dict]:
    init_db()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT
            username, role, premium, plan_name, plan_expires,
            monthly_limit, quotes_used_month, quotes_month_key,
            last_payment_id, created_at, updated_at,
            email, reset_token, reset_token_expires
        FROM users
        ORDER BY created_at DESC, username ASC
        LIMIT %s
        """,
        (int(limit),),
    )

    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(row) for row in rows]


def get_admin_summary() -> dict:
    users = list_users(10000)
    payments = list_payments(10000)
    quotes = list_quotes(10000)

    now = datetime.now()
    soon_limit = now + timedelta(days=7)

    total_users = len(users)
    admins = 0
    premium_users = 0
    active_users = 0
    plan_counter = {}
    expiring_soon = []

    for user in users:
        role = str(user.get("role") or "user").lower()
        premium = int(user.get("premium") or 0)
        plan_name = str(user.get("plan_name") or "teste").lower()
        expires = user.get("plan_expires")

        plan_counter[plan_name] = plan_counter.get(plan_name, 0) + 1

        if role == "admin":
            admins += 1

        if premium == 1:
            premium_users += 1

        if premium == 1 and expires:
            try:
                exp_dt = datetime.fromisoformat(str(expires))
                if exp_dt > now:
                    active_users += 1
                    if exp_dt <= soon_limit:
                        expiring_soon.append(
                            {
                                "username": user.get("username"),
                                "plan_name": plan_name,
                                "plan_expires": exp_dt.isoformat(timespec="seconds"),
                            }
                        )
            except Exception:
                pass

    approved_payments = sum(1 for p in payments if str(p.get("status") or "").lower() == "approved")

    return {
        "total_users": total_users,
        "admins": admins,
        "premium_users": premium_users,
        "active_users": active_users,
        "plan_counts": plan_counter,
        "total_quotes": len(quotes),
        "total_payments": len(payments),
        "approved_payments": approved_payments,
        "expiring_soon": expiring_soon[:20],
        "recent_payments": payments[:20],
        "recent_users": users[:20],
    }


# =====================================================
# ALIASES DE COMPATIBILIDADE
# =====================================================

def ativar_plano(username: str, dias: int = 30, monthly_limit: int = DEFAULT_MONTHLY_PLAN_LIMIT, plan_name: str = "mensal", payment_id: Optional[str] = None) -> bool:
    return activate_plan(
        username=username,
        plan_name=plan_name,
        days=dias,
        monthly_limit=monthly_limit,
        payment_id=payment_id,
    )


def expirar_plano(username: str) -> bool:
    return expire_plan(username)


def verificar_acesso(username: str) -> bool:
    return verify_plan_access(username)


def pode_criar_orcamento(username: str) -> bool:
    return can_create_quote(username)


def usuario_eh_admin(username: str) -> bool:
    return is_admin(username)


def resetar_uso_mensal(username: str) -> bool:
    return reset_monthly_usage(username)


def incrementar_uso_orcamento(username: str) -> bool:
    return increment_quote_usage(username)


# =====================================================
# SEGURANÇA / SENHA
# =====================================================

def update_user_password(
    username: str,
    new_password: str,
) -> bool:
    username = (username or "").strip()
    new_password = (new_password or "").strip()

    if not username or not new_password:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET password = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (
            new_password,
            _now_iso(),
            username,
        ),
    )

    conn.commit()

    affected = cur.rowcount

    cur.close()
    conn.close()

    return affected > 0


def update_user_email(
    username: str,
    email: str,
) -> bool:
    username = (username or "").strip()
    email = (email or "").strip().lower()

    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET email = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (
            email,
            _now_iso(),
            username,
        ),
    )

    conn.commit()

    affected = cur.rowcount

    cur.close()
    conn.close()

    return affected > 0


def create_reset_token(
    username: str,
    token: str,
    expires_at: str,
) -> bool:
    username = (username or "").strip()

    if not username or not token:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET reset_token = %s,
            reset_token_expires = %s,
            updated_at = %s
        WHERE username = %s
        """,
        (
            token,
            expires_at,
            _now_iso(),
            username,
        ),
    )

    conn.commit()

    affected = cur.rowcount

    cur.close()
    conn.close()

    return affected > 0


def clear_reset_token(username: str) -> bool:
    username = (username or "").strip()

    if not username:
        return False

    init_db()
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET reset_token = '',
            reset_token_expires = '',
            updated_at = %s
        WHERE username = %s
        """,
        (
            _now_iso(),
            username,
        ),
    )

    conn.commit()

    affected = cur.rowcount

    cur.close()
    conn.close()

>>>>>>> 5fe7d92c583b7d119e422e0dbdddb65a990edbe4
    return affected > 0
from datetime import datetime, timedelta

from db import get_connection, init_db, get_user


def garantir_colunas_assinatura() -> None:
    init_db()

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("PRAGMA table_info(users)")
    colunas = {row[1] for row in cur.fetchall()}

    if "premium" not in colunas:
        cur.execute("ALTER TABLE users ADD COLUMN premium INTEGER DEFAULT 0")

    if "plan_expires" not in colunas:
        cur.execute("ALTER TABLE users ADD COLUMN plan_expires TEXT")

    conn.commit()
    conn.close()


def ativar_plano(username: str, dias: int = 30) -> bool:
    username = (username or "").strip()
    if not username:
        return False

    garantir_colunas_assinatura()

    expira_em = (datetime.now() + timedelta(days=dias)).isoformat(timespec="seconds")

    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET premium = 1,
            plan_expires = ?
        WHERE username = ?
        """,
        (expira_em, username),
    )

    conn.commit()
    affected = cur.rowcount
    conn.close()
    return affected > 0


def expirar_plano(username: str) -> bool:
    username = (username or "").strip()
    if not username:
        return False

    garantir_colunas_assinatura()

    passado = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")

    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET premium = 0,
            plan_expires = ?
        WHERE username = ?
        """,
        (passado, username),
    )

    conn.commit()
    affected = cur.rowcount
    conn.close()
    return affected > 0


def verificar_acesso(username: str) -> bool:
    username = (username or "").strip()
    if not username:
        return False

    garantir_colunas_assinatura()

    user = get_user(username)
    if not user:
        return False

    plan_expires = user["plan_expires"]
    premium = int(user["premium"] or 0)

    if premium != 1 or not plan_expires:
        return False

    try:
        return datetime.fromisoformat(plan_expires) > datetime.now()
    except Exception:
        return False
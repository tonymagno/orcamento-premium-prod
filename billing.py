from datetime import datetime, timedelta

from db import get_connection, get_user, init_db


def garantir_colunas_assinatura() -> None:
    init_db()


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
            plan_expires = %s
        WHERE username = %s
        """,
        (expira_em, username),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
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
            plan_expires = %s
        WHERE username = %s
        """,
        (passado, username),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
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

    premium = int(user.get("premium") or 0)
    plan_expires = user.get("plan_expires")

    if premium != 1 or not plan_expires:
        return False

    try:
        return datetime.fromisoformat(str(plan_expires)) > datetime.now()
    except Exception:
        return False
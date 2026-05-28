<<<<<<< HEAD
from db import (
    activate_plan,
    can_create_quote,
    expire_plan,
    get_admin_summary,
    get_user,
    increment_quote_usage,
    init_db,
    is_admin,
    record_payment,
    set_last_payment_id,
    set_user_role,
    update_subscription,
    verify_plan_access,
)

# =====================================================
# CONFIG PADRÃO
# =====================================================

DEFAULT_MONTHLY_LIMIT = 60
DEFAULT_MONTHLY_DAYS = 30

# =====================================================
# HELPERS
# =====================================================

def garantir_colunas_assinatura() -> None:
    init_db()

# =====================================================
# PLANOS
# =====================================================

def ativar_plano(
    username: str,
    dias: int = DEFAULT_MONTHLY_DAYS,
    monthly_limit: int = DEFAULT_MONTHLY_LIMIT,
    plan_name: str = "mensal",
    payment_id: str | None = None,
) -> bool:

    garantir_colunas_assinatura()

    return activate_plan(
        username=username,
        plan_name=plan_name,
        days=dias,
        monthly_limit=monthly_limit,
        payment_id=payment_id,
    )


def expirar_plano(username: str) -> bool:
    garantir_colunas_assinatura()
    return expire_plan(username)


def verificar_acesso(username: str) -> bool:
    garantir_colunas_assinatura()
    return verify_plan_access(username)


def usuario_eh_admin(username: str) -> bool:
    garantir_colunas_assinatura()
    return is_admin(username)


def pode_criar_orcamento(username: str) -> bool:
    garantir_colunas_assinatura()
    return can_create_quote(username)


def registrar_orcamento_usado(username: str) -> bool:
    garantir_colunas_assinatura()
    return increment_quote_usage(username)

# =====================================================
# PAGAMENTOS
# =====================================================

def registrar_pagamento(
    username: str,
    plan_name: str,
    payment_id: str,
    status: str,
    amount: float,
) -> bool:

    garantir_colunas_assinatura()

    return record_payment(
        username=username,
        plan_name=plan_name,
        payment_id=payment_id,
        status=status,
        amount=amount,
    )


def registrar_ultimo_pagamento(
    username: str,
    payment_id: str,
) -> bool:

    garantir_colunas_assinatura()

    return set_last_payment_id(
        username,
        payment_id,
    )

# =====================================================
# ADMIN
# =====================================================

def tornar_admin(username: str) -> bool:
    garantir_colunas_assinatura()
    return set_user_role(username, "admin")


def tornar_usuario_comum(username: str) -> bool:
    garantir_colunas_assinatura()
    return set_user_role(username, "user")


def definir_assinatura(
    username: str,
    plan_name: str,
    premium: int,
    plan_expires: str | None,
    monthly_limit: int,
    payment_id: str | None = None,
) -> bool:

    garantir_colunas_assinatura()

    return update_subscription(
        username=username,
        plan_name=plan_name,
        premium=premium,
        plan_expires=plan_expires,
        monthly_limit=monthly_limit,
        payment_id=payment_id,
    )


def painel_admin() -> dict:
    garantir_colunas_assinatura()
=======
from db import (
    activate_plan,
    can_create_quote,
    expire_plan,
    get_admin_summary,
    get_user,
    increment_quote_usage,
    init_db,
    is_admin,
    record_payment,
    set_last_payment_id,
    set_user_role,
    update_subscription,
    verify_plan_access,
)

# =====================================================
# CONFIG PADRÃO
# =====================================================

DEFAULT_MONTHLY_LIMIT = 60
DEFAULT_MONTHLY_DAYS = 30

# =====================================================
# HELPERS
# =====================================================

def garantir_colunas_assinatura() -> None:
    init_db()

# =====================================================
# PLANOS
# =====================================================

def ativar_plano(
    username: str,
    dias: int = DEFAULT_MONTHLY_DAYS,
    monthly_limit: int = DEFAULT_MONTHLY_LIMIT,
    plan_name: str = "mensal",
    payment_id: str | None = None,
) -> bool:

    garantir_colunas_assinatura()

    return activate_plan(
        username=username,
        plan_name=plan_name,
        days=dias,
        monthly_limit=monthly_limit,
        payment_id=payment_id,
    )


def expirar_plano(username: str) -> bool:
    garantir_colunas_assinatura()
    return expire_plan(username)


def verificar_acesso(username: str) -> bool:
    garantir_colunas_assinatura()
    return verify_plan_access(username)


def usuario_eh_admin(username: str) -> bool:
    garantir_colunas_assinatura()
    return is_admin(username)


def pode_criar_orcamento(username: str) -> bool:
    garantir_colunas_assinatura()
    return can_create_quote(username)


def registrar_orcamento_usado(username: str) -> bool:
    garantir_colunas_assinatura()
    return increment_quote_usage(username)

# =====================================================
# PAGAMENTOS
# =====================================================

def registrar_pagamento(
    username: str,
    plan_name: str,
    payment_id: str,
    status: str,
    amount: float,
) -> bool:

    garantir_colunas_assinatura()

    return record_payment(
        username=username,
        plan_name=plan_name,
        payment_id=payment_id,
        status=status,
        amount=amount,
    )


def registrar_ultimo_pagamento(
    username: str,
    payment_id: str,
) -> bool:

    garantir_colunas_assinatura()

    return set_last_payment_id(
        username,
        payment_id,
    )

# =====================================================
# ADMIN
# =====================================================

def tornar_admin(username: str) -> bool:
    garantir_colunas_assinatura()
    return set_user_role(username, "admin")


def tornar_usuario_comum(username: str) -> bool:
    garantir_colunas_assinatura()
    return set_user_role(username, "user")


def definir_assinatura(
    username: str,
    plan_name: str,
    premium: int,
    plan_expires: str | None,
    monthly_limit: int,
    payment_id: str | None = None,
) -> bool:

    garantir_colunas_assinatura()

    return update_subscription(
        username=username,
        plan_name=plan_name,
        premium=premium,
        plan_expires=plan_expires,
        monthly_limit=monthly_limit,
        payment_id=payment_id,
    )


def painel_admin() -> dict:
    garantir_colunas_assinatura()
>>>>>>> 5fe7d92c583b7d119e422e0dbdddb65a990edbe4
    return get_admin_summary()
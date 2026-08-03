import os


DEFAULT_APP_URL = "https://orcamento-premium-prod.vercel.app"


def get_app_url() -> str:
    """Return the public app URL used in links, redirects and payment callbacks."""
    return os.getenv("APP_URL", DEFAULT_APP_URL).strip().rstrip("/")


def get_webhook_url() -> str:
    """Return the public Mercado Pago webhook URL."""
    return (os.getenv("WEBHOOK_URL", "").strip() or f"{get_app_url()}/webhook").strip()

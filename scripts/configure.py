"""Generate local Docker credentials once, without printing them."""
import secrets
from pathlib import Path

path = Path(__file__).resolve().parents[1] / ".env"
if not path.exists():
    with path.open("x", encoding="ascii") as output:
        for name in ("DB_PASSWORD", "APP_PASSWORD"):
            output.write(f"{name}={secrets.token_urlsafe(32)}\n")

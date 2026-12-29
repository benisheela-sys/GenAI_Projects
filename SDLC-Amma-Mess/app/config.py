"""Settings from the environment or the .env file. The environment wins."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load():
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip())


_load()


def secret_key():
    key = os.environ.get("SECRET_KEY", "")
    if len(key) < 32:
        raise SystemExit("Set SECRET_KEY (32 or more characters) in .env. See .env.example.")
    return key


def database_url():
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    password = os.environ.get("POSTGRES_PASSWORD")
    if not password:
        raise SystemExit("Set POSTGRES_PASSWORD in .env. See .env.example.")
    return f"postgresql+psycopg://amma:{password}@127.0.0.1:5433/amma"


def backup_dir():
    """Where the nightly backups are, or empty if this computer has none."""
    return os.environ.get("BACKUP_DIR", "")

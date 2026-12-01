import os
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent


def _load_env_file():
    path = SERVER_DIR / ".env"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _flag(name, default="0"):
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


def get_settings():
    _load_env_file()
    try:
        timeout = float(os.environ.get("ARK_TIMEOUT_SECONDS", "120"))
    except ValueError:
        timeout = 120.0
    return {
        "db_path": os.environ.get("FOOD_DB_PATH", str(SERVER_DIR / "data" / "food.db")),
        "upload_dir": os.environ.get("FOOD_UPLOAD_DIR", str(SERVER_DIR / "uploads")),
        "ark_api_base": os.environ.get(
            "ARK_API_BASE", "https://ark.cn-beijing.volces.com/api/v3"
        ).rstrip("/"),
        "ark_api_key": os.environ.get("ARK_API_KEY", "").strip(),
        "ark_model": os.environ.get("ARK_MODEL", "").strip(),
        "ark_system_prompt": os.environ.get("ARK_SYSTEM_PROMPT", "").strip(),
        "ark_timeout": timeout,
        "ark_mock": _flag("ARK_MOCK"),
    }

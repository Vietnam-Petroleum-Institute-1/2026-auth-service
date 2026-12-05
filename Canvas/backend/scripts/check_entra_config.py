"""Check local Microsoft sign-in configuration without starting the app or printing secrets."""

import sys
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.config import BACKEND_ROOT, get_settings  # noqa: E402


def main() -> int:
    print(f"Configuration file: {BACKEND_ROOT / '.env'}")
    try:
        settings = get_settings()
    except ValueError:
        print("NOT READY: Check tenant ID, client ID, client secret and JWT signing key.")
        print("No configuration values have been printed.")
        return 1
    if settings.auth_mode != "entra":
        print("NOT READY: Create backend/.env and set AUTH_MODE=entra.")
        return 1
    admin_ids = [
        value.strip() for value in settings.platform_admin_oids.split(",") if value.strip()
    ]
    try:
        if not admin_ids:
            raise ValueError("missing administrator")
        for value in admin_ids:
            UUID(value)
    except ValueError:
        print("NOT READY: PLATFORM_ADMIN_OIDS must contain the administrator's user Object ID.")
        return 1
    callback = urlsplit(settings.entra_redirect_uri)
    if not callback.path.endswith("/callback") or callback.query or callback.fragment:
        print("NOT READY: ENTRA_REDIRECT_URI must be a callback URL without query or fragment.")
        return 1
    if callback.path != "/api/v1/auth/callback":
        print(f"NOTE: The proxy must forward {callback.path} to /api/v1/auth/callback.")
    if settings.frontend_origin not in settings.cors_origin_list:
        print("NOT READY: Include the origin of FRONTEND_URL in CORS_ORIGINS.")
        return 1
    print("READY: Local configuration passed. No server was started and no secrets were printed.")
    print("Next: start the app and sign in with Microsoft to verify tenant, consent and MFA.")
    print("This check cannot verify the client secret or organization policies with Microsoft.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""
Power BI authentication via MSAL device code flow with token caching.

The token cache is persisted to ~/.powerbi-dax/token_cache.bin so subsequent runs
reuse the cached token (and refresh it silently when it expires) instead of
prompting for device code login every time.

Set PBI_TOKEN_CACHE_PATH to override the cache location.
"""

from __future__ import annotations

import atexit
import os
import sys
from pathlib import Path

import msal
from dotenv import load_dotenv

# Load .env from the skill root (parent of scripts/)
_SKILL_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_SKILL_ROOT / ".env")

# Power BI REST API scope. "/.default" means "all delegated permissions
# already consented for this app", which is what we want.
SCOPES = ["https://analysis.windows.net/powerbi/api/.default"]

AUTHORITY_TEMPLATE = "https://login.microsoftonline.com/{tenant_id}"


def _cache_path() -> Path:
    override = os.getenv("PBI_TOKEN_CACHE_PATH")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".powerbi-dax" / "token_cache.bin"


def _load_cache() -> msal.SerializableTokenCache:
    cache = msal.SerializableTokenCache()
    path = _cache_path()
    if path.exists():
        try:
            cache.deserialize(path.read_text())
        except Exception as e:
            print(f"warning: token cache unreadable, ignoring ({e})", file=sys.stderr)
    # Persist on exit if anything changed
    atexit.register(_save_cache, cache)
    return cache


def _save_cache(cache: msal.SerializableTokenCache) -> None:
    if not cache.has_state_changed:
        return
    path = _cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(cache.serialize())
    # Lock down perms on POSIX so other users can't read the token
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def get_access_token() -> str:
    """
    Return a valid Power BI access token, prompting for device code login only
    if no cached account exists or the cached token can't be silently refreshed.
    """
    tenant_id = os.getenv("PBI_TENANT_ID")
    client_id = os.getenv("PBI_CLIENT_ID")

    if not tenant_id or not client_id:
        print(
            "error: PBI_TENANT_ID and PBI_CLIENT_ID must be set in .env.\n"
            "see README.md for one-time setup.",
            file=sys.stderr,
        )
        sys.exit(1)

    cache = _load_cache()
    app = msal.PublicClientApplication(
        client_id=client_id,
        authority=AUTHORITY_TEMPLATE.format(tenant_id=tenant_id),
        token_cache=cache,
    )

    # Try silent token first — uses cached refresh token if available
    accounts = app.get_accounts()
    if accounts:
        result = app.acquire_token_silent(SCOPES, account=accounts[0])
        if result and "access_token" in result:
            return result["access_token"]

    # Fall back to device code flow
    flow = app.initiate_device_flow(scopes=SCOPES)
    if "user_code" not in flow:
        raise RuntimeError(
            f"failed to start device code flow: {flow.get('error_description', flow)}"
        )

    print(flow["message"], file=sys.stderr, flush=True)
    result = app.acquire_token_by_device_flow(flow)  # blocks until user signs in

    if "access_token" not in result:
        raise RuntimeError(
            f"authentication failed: {result.get('error_description', result)}"
        )

    return result["access_token"]


if __name__ == "__main__":
    # Quick test — print "ok" if auth works (don't print the actual token)
    token = get_access_token()
    print("ok" if token else "no token", file=sys.stderr)

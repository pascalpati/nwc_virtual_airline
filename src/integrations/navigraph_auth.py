"""
navigraph_auth.py — Navigraph OAuth2 Device Flow token manager.

Endpoints (Navigraph identity server):
  Device auth : POST https://identity.api.navigraph.com/connect/deviceauthorization
  Token       : POST https://identity.api.navigraph.com/connect/token

Scopes used  : openid simbrief offline_access

Typical usage
─────────────
First-time setup (interactive, run once):
    python scripts/_navigraph_device_auth.py
    → opens browser URL, polls until approved, writes NAVIGRAPH_REFRESH_TOKEN to .env

Runtime (agents / tools):
    from src.integrations.navigraph_auth import NavigraphAuth
    auth = NavigraphAuth.from_secrets()
    token = auth.get_access_token()   # auto-refreshes when expired

The cloud dispatch board signs in from the page instead (start_device_flow,
then poll_device_flow) and keeps its own refresh token in Secret Manager
(src/integrations/navigraph_store.py), passed in as `on_rotate`.
"""

import base64
import hashlib
import os
import re
import time
from datetime import datetime, timedelta
from typing import Optional

import requests

DEVICE_AUTH_URL = "https://identity.api.navigraph.com/connect/deviceauthorization"
TOKEN_URL = "https://identity.api.navigraph.com/connect/token"
SCOPES = "openid simbrief ofp offline_access"


def _persist_refresh_token(new_token: str) -> None:
    """Write the rotated refresh token back to .env so restarts stay authenticated.

    Only runs in development (APP_ENV != production/staging) to avoid touching
    file-based config in production environments that use Secrets Manager/SSM.
    Silently skips if .env does not exist or the key is absent.
    """
    env = os.environ.get("APP_ENV", "development")
    if env in ("production", "staging"):
        return
    env_path = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
    env_path = os.path.normpath(env_path)
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as fh:
        content = fh.read()
    if "NAVIGRAPH_REFRESH_TOKEN" not in content:
        return
    content = re.sub(
        r"(?m)^NAVIGRAPH_REFRESH_TOKEN=.*$",
        f"NAVIGRAPH_REFRESH_TOKEN={new_token}",
        content,
    )
    with open(env_path, "w", encoding="utf-8") as fh:
        fh.write(content)


class NavigraphAuth:
    """Holds client credentials and manages short-lived access tokens."""

    def __init__(self, client_id: str, client_secret: str, refresh_token: str = "",
                 on_rotate=None):
        """on_rotate(new_refresh_token) stores each rotated token; by default
        it is written back to .env (local development)."""
        self.client_id = client_id
        self.client_secret = client_secret
        self._refresh_token = refresh_token
        self._on_rotate = on_rotate or _persist_refresh_token
        self._access_token: Optional[str] = None
        self._expires_at: Optional[datetime] = None

    @classmethod
    def from_secrets(cls) -> "NavigraphAuth":
        """Construct from the project's centralised secrets singleton."""
        from src.config.secrets import secrets
        return cls(
            client_id=secrets.NAVIGRAPH_CLIENT_ID,
            client_secret=secrets.NAVIGRAPH_CLIENT_SECRET,
            refresh_token=secrets.NAVIGRAPH_REFRESH_TOKEN,
        )

    def get_access_token(self) -> str:
        """Return a valid Bearer token, refreshing automatically if < 60 s left."""
        if (
            self._access_token
            and self._expires_at
            and datetime.utcnow() < self._expires_at - timedelta(seconds=60)
        ):
            return self._access_token

        if not self._refresh_token:
            raise RuntimeError(
                "NAVIGRAPH_REFRESH_TOKEN is empty.\n"
                "Run:  python scripts/_navigraph_device_auth.py\n"
                "to complete the one-time device authorisation."
            )
        return self._do_refresh()

    def _do_refresh(self) -> str:
        resp = requests.post(
            TOKEN_URL,
            data={
                "grant_type":    "refresh_token",
                "client_id":     self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self._refresh_token,
                "scope":         SCOPES,   # must match (or be subset of) original grant scopes
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        self._access_token = data["access_token"]
        self._expires_at = datetime.utcnow() + timedelta(seconds=data.get("expires_in", 3600))
        # Navigraph rotates the refresh token on every use.
        # Persist the new token to .env immediately so a gunicorn restart never
        # picks up a stale (already-consumed) token and gets a 400.
        if "refresh_token" in data:
            self._refresh_token = data["refresh_token"]
            self._on_rotate(self._refresh_token)
        return self._access_token

    @property
    def refresh_token(self) -> str:
        """Expose the current (possibly rotated) refresh token."""
        return self._refresh_token


# ---------------------------------------------------------------------------
# PKCE helpers (Navigraph requires code_challenge even on Device Flow)
# ---------------------------------------------------------------------------

def _pkce_pair() -> tuple[str, str]:
    """Return (code_verifier, code_challenge) using S256 method."""
    code_verifier = base64.urlsafe_b64encode(os.urandom(40)).rstrip(b"=").decode()
    digest = hashlib.sha256(code_verifier.encode()).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return code_verifier, code_challenge


# ---------------------------------------------------------------------------
# Device Flow helper (used by scripts/_navigraph_device_auth.py)
# ---------------------------------------------------------------------------

def start_device_flow(client_id: str, client_secret: str) -> dict:
    """First half of the device flow, for a web page: ask Navigraph for a
    device code. Returns the state to keep on the server (device_code and
    code_verifier never go to the browser) plus the link and code to show."""
    code_verifier, code_challenge = _pkce_pair()
    resp = requests.post(
        DEVICE_AUTH_URL,
        data={"client_id": client_id, "client_secret": client_secret, "scope": SCOPES,
              "code_challenge": code_challenge, "code_challenge_method": "S256"},
        timeout=15,
    )
    if not resp.ok:
        raise RuntimeError(f"Device auth request failed {resp.status_code}: {resp.text}")
    auth = resp.json()
    return {
        "device_code": auth["device_code"], "code_verifier": code_verifier,
        "url": auth.get("verification_uri_complete") or auth["verification_uri"],
        "user_code": auth.get("user_code", ""),
        "interval": auth.get("interval", 5),
        "expires_at": time.time() + auth.get("expires_in", 300),
    }


def poll_device_flow(client_id: str, client_secret: str, state: dict) -> Optional[dict]:
    """Second half: one poll. Returns the token response once approved, None
    while still pending; raises when the code expired or was refused."""
    if time.time() > state["expires_at"]:
        raise RuntimeError("the sign-in code expired: start again")
    tok = requests.post(
        TOKEN_URL,
        data={"grant_type": "urn:ietf:params:oauth:grant-type:device_code",
              "device_code": state["device_code"], "client_id": client_id,
              "client_secret": client_secret, "code_verifier": state["code_verifier"],
              "scope": SCOPES},
        timeout=15,
    )
    if tok.status_code == 200:
        return tok.json()
    error = tok.json().get("error", "")
    if error in ("authorization_pending", "slow_down"):
        return None
    raise RuntimeError(f"Navigraph sign-in failed: {error or tok.status_code}")


def run_device_flow(client_id: str, client_secret: str) -> dict:
    """
    Execute the RFC 8628 Device Authorization Grant interactively.
    Navigraph requires PKCE (code_challenge) even for the device flow.
    Prints the verification URL, polls until the user approves, and returns
    the full token response dict (includes access_token and refresh_token).
    """
    code_verifier, code_challenge = _pkce_pair()

    # Step 1 — request device + user codes
    resp = requests.post(
        DEVICE_AUTH_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": SCOPES,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        },
        timeout=15,
    )
    if not resp.ok:
        raise RuntimeError(f"Device auth request failed {resp.status_code}: {resp.text}")
    auth = resp.json()

    url = auth.get("verification_uri_complete") or auth["verification_uri"]
    user_code = auth.get("user_code", "")
    expires_in = auth.get("expires_in", 300)

    print(f"\n{'='*60}")
    print("  NAVIGRAPH DEVICE AUTHORIZATION")
    print(f"{'='*60}")
    print(f"  Open this URL in your browser:\n\n    {url}\n")
    if user_code and "verification_uri_complete" not in auth:
        print(f"  Enter code: {user_code}\n")
    print(f"  Log in with your Navigraph account and approve access.")
    print(f"  Then come back here and press Enter to continue polling...")
    print(f"{'='*60}\n")
    input("  Press Enter after approving in the browser: ")

    # Step 2 — poll the token endpoint
    interval = auth.get("interval", 5)
    deadline = time.time() + expires_in

    while time.time() < deadline:
        time.sleep(interval)
        tok = requests.post(
            TOKEN_URL,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "device_code": auth["device_code"],
                "client_id": client_id,
                "client_secret": client_secret,
                "code_verifier": code_verifier,
                "scope": SCOPES,
            },
            timeout=15,
        )
        if tok.status_code == 200:
            print("✅ Authorisation successful!")
            return tok.json()

        error = tok.json().get("error", "")
        if error == "authorization_pending":
            print("  ⏳ Pending...", end="\r", flush=True)
        elif error == "slow_down":
            interval += 5
        else:
            raise RuntimeError(f"Device flow error: {tok.json()}")

    raise RuntimeError("Device flow timed out — please try again.")

"""navigraph_store.py — where the cloud dispatch board keeps its Navigraph login.

Navigraph rotates the refresh token on every use, and Cloud Run keeps nothing
on disk between starts, so the board stores the token in Secret Manager:

  nwc-navigraph-client  {"client_id": "...", "client_secret": "..."}
                        added by the owner with gcloud (never in Terraform,
                        chat or the image)
  nwc-navigraph-token   the board's own refresh token, written by the board:
                        after the sign-in on the page, and on every rotation.
                        Older versions are destroyed so the secret holds one
                        active version (Secret Manager: 6 active versions free).

The board's service account may read the client secret, and read, add and
destroy versions of the token secret: nothing else (infra/gcp/terraform).
Calls go to the Secret Manager REST API with the service account's token from
the metadata server, so the image needs no extra library.

The local board doesn't use this: it reads .env (scripts/_navigraph_device_auth.py).
"""
from __future__ import annotations

import base64
import json
import os
import time
from typing import Optional

import requests

API = "https://secretmanager.googleapis.com/v1"
METADATA = "http://metadata.google.internal/computeMetadata/v1"
CLIENT_SECRET_ID = "nwc-navigraph-client"
TOKEN_SECRET_ID = "nwc-navigraph-token"


class SecretManagerStore:
    """Navigraph client credentials and refresh token in Secret Manager."""

    def __init__(self, project: str, client_secret_id: str = CLIENT_SECRET_ID,
                 token_secret_id: str = TOKEN_SECRET_ID):
        self.project = project
        self.client_secret_id = client_secret_id
        self.token_secret_id = token_secret_id
        self._bearer: Optional[str] = None
        self._bearer_until = 0.0

    @classmethod
    def from_env(cls) -> Optional["SecretManagerStore"]:
        """The store when the board runs on Google Cloud (NWC_NAVIGRAPH_STORE=secretmanager)."""
        if os.environ.get("NWC_NAVIGRAPH_STORE") != "secretmanager":
            return None
        return cls(os.environ["NWC_GCP_PROJECT"])

    # -- plumbing --------------------------------------------------------------
    def _headers(self) -> dict:
        if not self._bearer or time.time() > self._bearer_until - 60:
            r = requests.get(f"{METADATA}/instance/service-accounts/default/token",
                             headers={"Metadata-Flavor": "Google"}, timeout=5)
            r.raise_for_status()
            d = r.json()
            self._bearer, self._bearer_until = d["access_token"], time.time() + d.get("expires_in", 300)
        return {"Authorization": f"Bearer {self._bearer}"}

    def _secret(self, sid: str) -> str:
        return f"{API}/projects/{self.project}/secrets/{sid}"

    def _latest(self, sid: str) -> Optional[str]:
        r = requests.get(f"{self._secret(sid)}/versions/latest:access", headers=self._headers(), timeout=10)
        if r.status_code in (404, 400):        # no version yet (or none enabled)
            return None
        r.raise_for_status()
        return base64.b64decode(r.json()["payload"]["data"]).decode("utf-8")

    # -- what the board uses ---------------------------------------------------
    def client(self) -> Optional[tuple[str, str]]:
        """(client_id, client_secret), or None until the owner has added them."""
        raw = self._latest(self.client_secret_id)
        if not raw:
            return None
        try:
            d = json.loads(raw.lstrip("\ufeff"))
            ok = bool(d.get("client_id") and d.get("client_secret"))
        except (ValueError, AttributeError):
            ok = False
        if not ok:                             # never quote the value: it is a secret
            raise ValueError(f'{self.client_secret_id} must be JSON like '
                             '{"client_id": "...", "client_secret": "..."}')
        return d["client_id"], d["client_secret"]

    def token(self) -> Optional[str]:
        return self._latest(self.token_secret_id) or None

    def save_token(self, token: str) -> None:
        """Add the token as the new version, then destroy the older ones (best
        effort: the token is already safe, and the next save tries again)."""
        r = requests.post(f"{self._secret(self.token_secret_id)}:addVersion", headers=self._headers(), timeout=10,
                          json={"payload": {"data": base64.b64encode(token.encode("utf-8")).decode("ascii")}})
        r.raise_for_status()
        keep = r.json()["name"]
        try:
            r = requests.get(f"{self._secret(self.token_secret_id)}/versions", headers=self._headers(), timeout=10,
                             params={"filter": "state:ENABLED"})
            r.raise_for_status()
            for v in r.json().get("versions", []):
                if v["name"] != keep:
                    requests.post(f"{API}/{v['name']}:destroy", headers=self._headers(), timeout=10,
                                  json={}).raise_for_status()
        except requests.RequestException as ex:
            print(f"Navigraph: old token versions not destroyed ({ex})")

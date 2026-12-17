"""
_navigraph_device_auth.py — One-time Navigraph Device Flow authorisation.

Run this script ONCE after adding NAVIGRAPH_CLIENT_ID and
NAVIGRAPH_CLIENT_SECRET to your .env file. It will:

  1. Start an OAuth2 Device Flow with the Navigraph identity server.
  2. Print a browser URL for you to approve the request.
  3. Poll until you complete the approval.
  4. Write NAVIGRAPH_REFRESH_TOKEN to .env automatically.

After this, the app uses the refresh token to obtain short-lived access
tokens transparently — no further manual steps are needed.

Usage:
    .venv\\Scripts\\python scripts/_navigraph_device_auth.py
"""

import os
import re
import sys

sys.path.insert(0, ".")

from dotenv import load_dotenv

load_dotenv()

# Fail early with a clear message if the client credentials are missing
client_id = os.environ.get("NAVIGRAPH_CLIENT_ID", "")
client_secret = os.environ.get("NAVIGRAPH_CLIENT_SECRET", "")

if not client_id or not client_secret:
    print(
        "\n❌  NAVIGRAPH_CLIENT_ID or NAVIGRAPH_CLIENT_SECRET is not set in .env.\n"
        "    Add them before running this script.\n"
    )
    sys.exit(1)

from src.integrations.navigraph_auth import run_device_flow

# Run the interactive device flow
tokens = run_device_flow(client_id, client_secret)

refresh_token = tokens.get("refresh_token", "")
access_token = tokens.get("access_token", "")

if not refresh_token:
    print(
        "\n⚠️  No refresh_token in response. "
        "Ensure the 'offline_access' scope is approved.\n"
        f"    Full response: {tokens}\n"
    )
    sys.exit(1)

print(f"\n  Access token (valid ~1h)  : {access_token[:50]}...")
print(f"  Refresh token (persisted) : {refresh_token[:50]}...")

# Write / update NAVIGRAPH_REFRESH_TOKEN in .env
env_path = ".env"
if os.path.exists(env_path):
    with open(env_path, "r", encoding="utf-8") as fh:
        content = fh.read()

    if "NAVIGRAPH_REFRESH_TOKEN" in content:
        content = re.sub(
            r"NAVIGRAPH_REFRESH_TOKEN=.*",
            f"NAVIGRAPH_REFRESH_TOKEN={refresh_token}",
            content,
        )
    else:
        content += f"\nNAVIGRAPH_REFRESH_TOKEN={refresh_token}\n"

    with open(env_path, "w", encoding="utf-8") as fh:
        fh.write(content)

    print(f"\n✅  NAVIGRAPH_REFRESH_TOKEN written to {env_path}")
    print("    The app will now refresh tokens automatically on each run.\n")
else:
    print(f"\n⚠️  No .env file found. Add this line manually:\n")
    print(f"    NAVIGRAPH_REFRESH_TOKEN={refresh_token}\n")

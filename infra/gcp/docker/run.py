"""
run.py — entry point of the NWC cloud image. NWC_ROLE picks the program:

    board          dispatch board web app (Cloud Run service)
    cargo-cycle    one cargo generation cycle            (Cloud Run job)
    expiry         expire and purge stale cargo jobs     (Cloud Run job)
    cargo-agent    LLM cargo agent    + in-process MCP   (Cloud Run job)
    flight-agent   LLM flight planner + in-process MCP   (Cloud Run job)

The jobs reuse the AWS Lambda handlers in src/lambda unchanged. The agent
jobs start the MCP tool server inside the same container on 127.0.0.1, so
no separate, internet-facing MCP service is needed.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
# /app inside the image; the repository root when run from infra/gcp/docker
APP = next(p for p in (_HERE, *_HERE.parents) if (p / "src").is_dir())
sys.path.insert(0, str(APP))
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
log = logging.getLogger("nwc.run")

HANDLERS = {
    "cargo-cycle":  "cargo_cycle_handler.py",
    "expiry":       "expiry_handler.py",
    "cargo-agent":  "cargo_agent_handler.py",
    "flight-agent": "flight_agent_handler.py",
}
AGENTS = {"cargo-agent", "flight-agent"}
MCP_PORT = 8000


def run_board() -> None:
    save = os.environ.get("NWC_SAVE_FILE", "/mnt/company/nwc_company.json")
    port = os.environ.get("PORT", "8080")
    os.execvp(sys.executable, [sys.executable, str(APP / "visualisation" / "dispatch_board.py"),
                               "--host", "0.0.0.0", "--port", port, "--save", save])


def start_local_mcp() -> str:
    import uvicorn
    from src.mcp.server import app
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=MCP_PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(60):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", MCP_PORT)) == 0:
                return f"http://127.0.0.1:{MCP_PORT}/mcp"
        time.sleep(0.5)
    raise RuntimeError("MCP server did not start")


def run_job(role: str) -> int:
    if role in AGENTS:
        os.environ["MCP_URL"] = start_local_mcp()
    path = APP / "src" / "lambda" / HANDLERS[role]      # 'lambda' is a keyword: load by path
    spec = importlib.util.spec_from_file_location(f"nwc_{role.replace('-', '_')}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    event = json.loads(os.environ.get("NWC_EVENT", "{}"))
    result = module.handler(event, None)
    log.info("%s finished: %s", role, json.dumps(result, default=str)[:2000])
    status = (result or {}).get("statusCode", 200)
    return 0 if status == 200 else 1


def main() -> int:
    role = os.environ.get("NWC_ROLE", "board")
    if role == "board":
        run_board()
        return 0
    if role not in HANDLERS:
        log.error("Unknown NWC_ROLE %r (board, %s)", role, ", ".join(HANDLERS))
        return 2
    return run_job(role)


if __name__ == "__main__":
    sys.exit(main())

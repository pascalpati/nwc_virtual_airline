"""
06_deploy_mcp_to_ec2.py — Deploy the NWC MCP server to EC2.

Copies src/ + .env to the instance, installs dependencies,
and installs a systemd service so the MCP server auto-starts on reboot.

Requires:
  - scripts/deploy/ec2_config.json  (created by 05_launch_ec2.py)
  - scripts/deploy/nwc-ec2.pem      (SSH key)
  - OpenSSH (ssh + scp) available on PATH  — built into Windows 10/11

Run:
    python scripts/deploy/06_deploy_mcp_to_ec2.py
"""
import json, os, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

HERE    = Path(__file__).parent
ROOT    = HERE.parents[1]
CFG     = json.loads((HERE / "ec2_config.json").read_text())
KEY     = str(HERE / "nwc-ec2.pem")
HOST    = f"ec2-user@{CFG['public_ip']}"
SSH_OPT = ["-i", KEY, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15"]

SYSTEMD_UNIT = """\
[Unit]
Description=NWC MCP Server
After=network.target

[Service]
User=ec2-user
WorkingDirectory=/opt/nwc
EnvironmentFile=/opt/nwc/.env
ExecStart=/usr/bin/python3.11 -m uvicorn src.mcp.server:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
"""


def ssh(cmd: str, check: bool = True) -> subprocess.CompletedProcess:
    full = ["ssh", *SSH_OPT, HOST, cmd]
    print(f"  $ {cmd}")
    return subprocess.run(full, check=check, capture_output=False)


def scp(local: str, remote: str):
    full = ["scp", *SSH_OPT, "-r", local, f"{HOST}:{remote}"]
    print(f"  scp {local} → {remote}")
    subprocess.run(full, check=True)


def write_env_file() -> Path:
    """Write a temporary .env for the EC2 instance — transferred via scp, never echoed."""
    keys = ["NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD", "NEO4J_DATABASE",
            "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "BEDROCK_REGION",
            "BEDROCK_MODEL_ID"]
    lines = []
    for k in keys:
        v = os.getenv(k, "")
        if v:
            lines.append(f"{k}={v}")
    tmp = HERE / ".env.ec2.tmp"
    tmp.write_text("\n".join(lines))
    return tmp


def wait_for_ssh(retries: int = 12, delay: int = 10):
    print("Waiting for SSH to become available...")
    for i in range(retries):
        result = subprocess.run(
            ["ssh", *SSH_OPT, HOST, "echo ok"],
            capture_output=True, timeout=15
        )
        if result.returncode == 0:
            print("✅ SSH ready")
            return
        print(f"  Attempt {i+1}/{retries} — retrying in {delay}s...")
        time.sleep(delay)
    raise RuntimeError("Could not SSH into EC2 instance.")


def main():
    print(f"\nDeploying MCP server to {CFG['public_ip']}\n")

    wait_for_ssh()

    # 1. Copy source code
    print("\n── Copying source code ──")
    ssh("mkdir -p /opt/nwc/src")
    scp(str(ROOT / "src"), "/opt/nwc/")

    # 2. Write .env on EC2 via scp (never echoed to terminal)
    print("\n── Writing .env ──")
    tmp_env = write_env_file()
    try:
        scp(str(tmp_env), "/opt/nwc/.env")
        ssh("chmod 600 /opt/nwc/.env")
    finally:
        tmp_env.unlink(missing_ok=True)

    # 3. Ensure Python 3.11 is installed (AL2023 default is 3.9)
    print("\n── Installing Python 3.11 ──")
    ssh("sudo dnf install -y python3.11 python3.11-pip 2>&1 | tail -3")

    # 4. Install Python deps
    print("\n── Installing dependencies ──")
    ssh("python3.11 -m pip install --quiet --upgrade pip")
    ssh("python3.11 -m pip install --quiet neo4j python-dotenv fastmcp uvicorn mcp")

    # 4. Install systemd service
    print("\n── Installing systemd service ──")
    unit_escaped = SYSTEMD_UNIT.replace("'", "'\\''")
    ssh(f"echo '{unit_escaped}' | sudo tee /etc/systemd/system/nwc-mcp.service > /dev/null")
    ssh("sudo systemctl daemon-reload")
    ssh("sudo systemctl enable nwc-mcp")
    ssh("sudo systemctl restart nwc-mcp")
    time.sleep(3)
    ssh("sudo systemctl status nwc-mcp --no-pager", check=False)

    mcp_url = f"http://{CFG['public_ip']}:8000/mcp"
    print(f"\n✅ MCP server deployed")
    print(f"   URL : {mcp_url}")
    print(f"\nNext: python scripts/deploy/07_deploy_agent_lambda.py")
    print(f"      (or set MCP_URL={mcp_url} in .env first)")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Manually deploy Flask app to new EC2 instance via SCP
"""

import subprocess
import os
from pathlib import Path

new_ip = "18.175.59.15"
ssh_key = "nwc-ec2-new-key.pem"
remote_user = "ec2-user"

print("=" * 70)
print("Manual Deployment to New EC2 Instance")
print("=" * 70)
print()

# Create /app directory on remote
print("Creating /app directory on remote...")
result = subprocess.run([
    "ssh", "-i", ssh_key, "-o", "StrictHostKeyChecking=no",
    f"{remote_user}@{new_ip}",
    "sudo mkdir -p /app && sudo chown ec2-user:ec2-user /app"
], capture_output=True, text=True)

if result.returncode == 0:
    print("✅ Directory created")
else:
    print(f"❌ Error: {result.stderr}")
    exit(1)

print()

# Copy web folder
print("Copying web folder...")
result = subprocess.run([
    "scp", "-r", "-i", ssh_key, "-o", "StrictHostKeyChecking=no",
    "web/", f"{remote_user}@{new_ip}:/app/web/"
], capture_output=True, text=True)

if result.returncode == 0:
    print("✅ Web folder copied")
else:
    print(f"❌ Error: {result.stderr}")

print()

# Copy src folder (for MCP)
print("Copying src folder...")
result = subprocess.run([
    "scp", "-r", "-i", ssh_key, "-o", "StrictHostKeyChecking=no",
    "src/", f"{remote_user}@{new_ip}:/app/src/"
], capture_output=True, text=True)

if result.returncode == 0:
    print("✅ Src folder copied")
else:
    print(f"⚠️  Warning: {result.stderr}")

print()

# Copy requirements
print("Copying requirements.txt...")
result = subprocess.run([
    "scp", "-i", ssh_key, "-o", "StrictHostKeyChecking=no",
    "web/requirements.txt", f"{remote_user}@{new_ip}:/app/requirements.txt"
], capture_output=True, text=True)

if result.returncode == 0:
    print("✅ Requirements copied")
else:
    print(f"❌ Error: {result.stderr}")

print()
print("=" * 70)
print("Deployment Commands to Run on Remote")
print("=" * 70)
print()

deployment_commands = """
cd /app
pip install --upgrade pip
pip install -r requirements.txt
pkill -f gunicorn 2>/dev/null || true
sleep 2
nohup gunicorn -w 4 -b 0.0.0.0:80 web.app:app > /tmp/flask.log 2>&1 &
sleep 3
curl http://localhost/api/health
"""

print("Running deployment commands on remote...")
result = subprocess.run([
    "ssh", "-i", ssh_key, "-o", "StrictHostKeyChecking=no",
    f"{remote_user}@{new_ip}",
    deployment_commands
], capture_output=True, text=True)

print(result.stdout)
if result.stderr:
    print("Errors:", result.stderr)

print()
print("=" * 70)
print("✅ DEPLOYMENT COMPLETE")
print("=" * 70)
print()
print(f"Flask should now be running at: http://{new_ip}/")
print()
print("Verify with:")
print(f"  curl http://{new_ip}/api/health")
print(f"  curl http://{new_ip}/api/routes")
print()

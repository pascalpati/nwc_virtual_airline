#!/usr/bin/env python3
"""
Upload Cloudflare Origin CA certificates to EC2
"""

import subprocess
import tempfile
import os
from pathlib import Path

ec2_ip = "18.175.59.15"
ssh_key = "nwc-ec2-new-key.pem"
ec2_user = "ec2-user"

# Cloudflare Origin CA certificate and private key live outside the code,
# in scripts/deploy/certs/ (gitignored). Download them again from the
# Cloudflare dashboard (SSL/TLS > Origin Server) if they are missing.
CERT_DIR = Path(__file__).resolve().parent / "certs"
cert = (CERT_DIR / "cloudflare-origin.crt").read_text()
key = (CERT_DIR / "cloudflare-origin.key").read_text()


print("=" * 70)
print("Uploading Cloudflare Origin CA Certificates to EC2")
print("=" * 70)
print()

# Write temp files
with tempfile.TemporaryDirectory() as tmpdir:
    cert_file = os.path.join(tmpdir, "server.crt")
    key_file = os.path.join(tmpdir, "server.key")
    
    with open(cert_file, "w") as f:
        f.write(cert)
    with open(key_file, "w") as f:
        f.write(key)
    
    # SCP the files
    print("Uploading certificate...")
    subprocess.run([
        "scp", "-i", ssh_key, "-o", "StrictHostKeyChecking=no",
        cert_file, f"{ec2_user}@{ec2_ip}:/home/ec2-user/server.crt"
    ], check=True)
    
    print("✅ Certificate uploaded")
    print()
    
    print("Uploading private key...")
    subprocess.run([
        "scp", "-i", ssh_key, "-o", "StrictHostKeyChecking=no",
        key_file, f"{ec2_user}@{ec2_ip}:/home/ec2-user/server.key"
    ], check=True)
    
    print("✅ Private key uploaded")
    print()

# Set proper permissions and restart gunicorn
print("Setting permissions and restarting Gunicorn...")
cmd = f"""
    cd /home/ec2-user
    sudo chown root:root server.crt server.key
    sudo chmod 600 server.key
    sudo chmod 644 server.crt
    sudo pkill gunicorn
    sleep 2
    cd /home/ec2-user && nohup sudo /home/ec2-user/venv/bin/gunicorn -w 2 -b 0.0.0.0:443 --certfile=server.crt --keyfile=server.key wsgi:app > /tmp/flask.log 2>&1 &
    sleep 3
    ss -tlnp 2>/dev/null | grep 443 || netstat -tlnp 2>/dev/null | grep 443
"""

result = subprocess.run([
    "ssh", "-i", ssh_key, "-o", "StrictHostKeyChecking=no",
    f"{ec2_user}@{ec2_ip}",
    cmd
], capture_output=True, text=True)

print(result.stdout)
if result.returncode != 0:
    print(f"Error: {result.stderr}")

print()
print("=" * 70)
print("✅ Cloudflare Origin CA Certificates Installed!")
print("=" * 70)
print()
print("Next step:")
print("1. Go to Cloudflare dashboard")
print("2. SSL/TLS → Overview → Change to 'Full (Strict)'")
print("3. Save and wait 30 seconds")
print("4. Open https://routes.nwc.newwave-va.uk/")

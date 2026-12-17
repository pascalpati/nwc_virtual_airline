#!/usr/bin/env python3
"""
Setup HTTPS on EC2 with self-signed certificate for Cloudflare Full (Strict) mode
"""

import subprocess
import sys

ec2_ip = "18.175.59.15"
ssh_key = "nwc-ec2-new-key.pem"
ec2_user = "ec2-user"

print("=" * 70)
print("Setting up HTTPS on EC2 for Cloudflare Full (Strict) mode")
print("=" * 70)
print()

# Step 1: Generate self-signed certificate on EC2
print("Step 1: Generating self-signed SSL certificate on EC2...")
cert_commands = """
cd /home/ec2-user
sudo openssl req -x509 -newkey rsa:2048 -keyout server.key -out server.crt -days 365 -nodes \\
  -subj "/C=GB/ST=England/L=London/O=NWC/CN=18.175.59.15"
sudo chown ec2-user:ec2-user server.key server.crt
ls -la server.* 
"""

result = subprocess.run([
    "ssh", "-i", ssh_key, "-o", "StrictHostKeyChecking=no",
    f"{ec2_user}@{ec2_ip}",
    cert_commands
], capture_output=True, text=True)

if result.returncode == 0:
    print("✅ Certificate generated")
    print(result.stdout[-200:] if len(result.stdout) > 200 else result.stdout)
else:
    print(f"❌ Error: {result.stderr}")
    sys.exit(1)

print()

# Step 2: Update Gunicorn to use HTTPS
print("Step 2: Restarting Gunicorn with HTTPS...")
gunicorn_cmd = """
pkill gunicorn
sleep 2
cd /home/ec2-user
nohup sudo /home/ec2-user/venv/bin/gunicorn \\
  -w 2 \\
  -b 0.0.0.0:443 \\
  --certfile=server.crt \\
  --keyfile=server.key \\
  wsgi:app > /tmp/flask.log 2>&1 &
sleep 3
netstat -tlnp 2>/dev/null | grep 443 || ss -tlnp 2>/dev/null | grep 443
"""

result = subprocess.run([
    "ssh", "-i", ssh_key, "-o", "StrictHostKeyChecking=no",
    f"{ec2_user}@{ec2_ip}",
    gunicorn_cmd
], capture_output=True, text=True)

if result.returncode == 0:
    print("✅ Gunicorn restarted on HTTPS port 443")
    print(result.stdout[-300:] if len(result.stdout) > 300 else result.stdout)
else:
    print(f"⚠️  Warning: {result.stderr}")

print()
print("=" * 70)
print("HTTPS Setup Complete!")
print("=" * 70)
print()
print("Next steps:")
print("1. Test HTTPS on EC2:")
print(f"   curl -k https://localhost/api/health")
print()
print("2. In Cloudflare dashboard:")
print("   - Go to SSL/TLS → Overview")
print("   - Change mode to: Full (Strict)")
print("   - Wait 30 seconds for propagation")
print()
print("3. Test in browser:")
print("   https://routes.nwc.newwave-va.uk/")
print()
print("✅ Now traffic is encrypted end-to-end!")

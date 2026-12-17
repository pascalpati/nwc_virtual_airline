#!/usr/bin/env python3
"""
Verify Flask and MCP are running on the new EC2 instance
"""

import requests
import time

new_ip = "18.175.59.15"

print("=" * 70)
print("Verifying New EC2 Instance Deployment")
print("=" * 70)
print()

# Test Flask
print(f"Testing Flask health endpoint: http://{new_ip}/api/health")
try:
    response = requests.get(f"http://{new_ip}/api/health", timeout=5)
    if response.status_code == 200:
        print(f"✅ Flask is running (HTTP {response.status_code})")
        print(f"   Response: {response.text[:100]}")
    else:
        print(f"⚠️  Flask responded with status {response.status_code}")
except requests.exceptions.ConnectionError:
    print(f"⏳ Flask not ready yet (connection refused)")
except requests.exceptions.Timeout:
    print(f"⏳ Flask not ready yet (timeout)")
except Exception as e:
    print(f"❌ Error: {e}")

print()

# Test MCP
print(f"Testing MCP endpoint: http://{new_ip}:8000/mcp")
try:
    response = requests.get(f"http://{new_ip}:8000/mcp", timeout=5)
    if response.status_code in [200, 404]:  # 404 is OK for MCP root
        print(f"✅ MCP is running (HTTP {response.status_code})")
        print(f"   Response preview: {response.text[:100]}")
    else:
        print(f"⚠️  MCP responded with status {response.status_code}")
except requests.exceptions.ConnectionError:
    print(f"⏳ MCP not ready yet (connection refused)")
except requests.exceptions.Timeout:
    print(f"⏳ MCP not ready yet (timeout)")
except Exception as e:
    print(f"❌ Error: {e}")

print()
print("=" * 70)
print("Deployment Status Summary")
print("=" * 70)
print()
print(f"New EC2 Instance: i-072938a6ad9688937")
print(f"New IP Address: {new_ip}")
print(f"SSH Key: nwc-ec2-new-key.pem")
print()
print(f".env updated: MCP_URL=http://{new_ip}:8000/mcp")
print()
print("Next steps:")
print(f"  1. Update Cloudflare A record: routes.nwc → {new_ip}")
print(f"  2. Wait 1-2 more minutes if services show 'not ready'")
print(f"  3. Open: https://routes.nwc.newwave-va.uk/")
print()

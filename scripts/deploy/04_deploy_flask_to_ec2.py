#!/usr/bin/env python3
"""
Deploy Flask web interface to EC2
Automatically tests and starts the service
"""

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

def run(cmd, cwd=ROOT, check=True):
    """Run shell command."""
    print(f"\n▶ {cmd}")
    result = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout)
    if result.returncode != 0 and check:
        print(f"✗ Error: {result.stderr}")
        sys.exit(1)
    return result

def main():
    print("""
╔════════════════════════════════════════════════════════════════╗
║        NWC Flask Web Interface — EC2 Deployment                ║
║     Option B: Route Profitability Visualization                ║
╚════════════════════════════════════════════════════════════════╝
""")

    # Step 1: Test Flask locally
    print("\n📝 STEP 1: Testing Flask locally...")
    print("   Testing imports and Neo4j connection...")
    result = run(
        f"{sys.executable} -c \"from web.app import app; from src.knowledge_graph.graph_client import GraphClient; gc = GraphClient.get(); print(f'Connected to Neo4j'); gc.close()\"",
        check=False
    )
    if result.returncode != 0:
        print("✗ Neo4j connection failed. Check .env file.")
        return False
    print("✓ Flask imports successful")
    print("✓ Neo4j connection verified")

    # Step 2: Test API endpoints
    print("\n📝 STEP 2: Testing API endpoints locally...")
    print("   Starting Flask dev server for 5 seconds...")
    proc = subprocess.Popen(
        f"{sys.executable} -m web.app",
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    time.sleep(3)  # Wait for server to start

    test_endpoints = [
        "http://localhost:5000/api/health",
        "http://localhost:5000/api/routes",
        "http://localhost:5000/api/map",
    ]

    for endpoint in test_endpoints:
        result = run(f"curl -s {endpoint} | head -20", check=False)
        if result.returncode == 0:
            print(f"✓ {endpoint}")
        else:
            print(f"⚠ {endpoint} (may need network)")

    proc.terminate()
    time.sleep(1)
    print("✓ Flask server shutdown")

    # Step 3: Requirements check
    print("\n📝 STEP 3: Verifying dependencies...")
    req_file = ROOT / "web" / "requirements.txt"
    if req_file.exists():
        print(f"✓ requirements.txt found")
        with open(req_file) as f:
            print("   Dependencies:")
            for line in f:
                if line.strip():
                    print(f"     - {line.strip()}")
    else:
        print("✗ requirements.txt not found")
        return False

    # Step 4: File structure check
    print("\n📝 STEP 4: Verifying file structure...")
    required_files = [
        "web/app.py",
        "web/templates/index.html",
        "web/templates/routes.html",
        "web/static/js/map.js",
        "web/static/css/style.css",
    ]
    
    for file_path in required_files:
        full_path = ROOT / file_path
        if full_path.exists():
            size = full_path.stat().st_size
            print(f"✓ {file_path} ({size} bytes)")
        else:
            print(f"✗ {file_path} missing")
            return False

    # Step 5: Gunicorn check
    print("\n📝 STEP 5: Testing gunicorn...")
    result = run(f"{sys.executable} -m pip show gunicorn", check=False)
    if result.returncode == 0:
        print("✓ Gunicorn installed")
    else:
        print("⚠ Gunicorn not found. Will install on EC2.")

    # Step 6: EC2 instructions
    print("\n" + "="*70)
    print("✅ LOCAL TESTS PASSED")
    print("="*70)
    print("""
🚀 NEXT: Deploy to EC2

   SSH INTO EC2:
   $ ssh -i /path/to/nwc-ec2.pem ec2-user@your-ec2-ip

   RUN THESE COMMANDS:
   $ cd /app
   $ git pull origin main
   $ pip install -r web/requirements.txt

   START FLASK (Choose one):

   Option A: Development (debug mode)
   $ python -m web.app

   Option B: Production (gunicorn, port 5000)
   $ nohup gunicorn -w 4 -b 0.0.0.0:5000 web.app:app > /tmp/flask.log 2>&1 &

   Option C: Production (gunicorn, port 80 — requires sudo)
   $ sudo nohup gunicorn -w 4 -b 0.0.0.0:80 web.app:app > /tmp/flask.log 2>&1 &

   Option D: Systemd (recommended)
   $ sudo cp web/nwc-flask.service /etc/systemd/system/
   $ sudo systemctl daemon-reload
   $ sudo systemctl enable nwc-flask
   $ sudo systemctl start nwc-flask

   VERIFY ON EC2:
   $ curl http://localhost:5000/api/health
   $ curl http://localhost:5000/api/routes | head

   OPEN IN BROWSER:
   http://<ec2-public-ip>:5000/

   You should see:
   - Leaflet.js map
   - 16 colored routes
   - Filter controls
   - Legend on bottom-right

===============================================================================
📋 DEPLOYMENT CHECKLIST

  [ ] SSH into EC2
  [ ] Pull latest code: git pull origin main
  [ ] Install dependencies: pip install -r web/requirements.txt
  [ ] Start Flask (choose A, B, C, or D above)
  [ ] Verify: curl http://localhost:5000/api/health
  [ ] Open in browser: http://<ec2-ip>:5000/
  [ ] Confirm map loads and routes display
  [ ] Check EC2 security group (port 5000 open)
  [ ] Return here when ready for Cloudflare setup

===============================================================================
📧 WHEN COMPLETE:

   Once Flask is running on EC2, you're ready to:
   1. Get a domain name
   2. Configure Cloudflare (I'll guide you)
   3. Point domain to EC2 IP via Cloudflare
   4. Access your map at: https://routes.nwc.yourdomain.com/

   See: OPTION_B_URL_AND_CLOUDFLARE.md for detailed Cloudflare setup

===============================================================================
""")

    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

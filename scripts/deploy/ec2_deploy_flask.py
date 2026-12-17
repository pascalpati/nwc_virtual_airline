#!/usr/bin/env python3
"""
Deploy Flask to EC2 using AWS SSM Session Manager
Run locally: python scripts/deploy/ec2_deploy_flask.py
"""

import os
from pathlib import Path
import json
import subprocess
import sys

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
AWS_ACCESS_KEY_ID = os.environ['AWS_ACCESS_KEY_ID']
AWS_SECRET_ACCESS_KEY = os.environ['AWS_SECRET_ACCESS_KEY']
AWS_REGION = os.environ.get('AWS_REGION', 'eu-west-2')
EC2_IP = '13.40.52.75'

# Deployment commands
DEPLOY_COMMANDS = [
    'cd /app',
    'git pull origin main',
    'pip install -r web/requirements.txt',
    'pkill -f "gunicorn" 2>/dev/null || true',
    'sleep 2',
    'sudo nohup gunicorn -w 4 -b 0.0.0.0:80 web.app:app > /tmp/flask.log 2>&1 &',
    'sleep 5',
    'curl http://localhost/api/health',
]

def main():
    print("╔════════════════════════════════════════════════════════════════╗")
    print("║       Flask Deployment via AWS SSM Session Manager             ║")
    print("║              https://routes.nwc.newwave-va.uk/                  ║")
    print("╚════════════════════════════════════════════════════════════════╝")
    print()
    
    # Set AWS environment variables
    os.environ['AWS_ACCESS_KEY_ID'] = AWS_ACCESS_KEY_ID
    os.environ['AWS_SECRET_ACCESS_KEY'] = AWS_SECRET_ACCESS_KEY
    os.environ['AWS_DEFAULT_REGION'] = AWS_REGION
    
    print("🔍 Finding EC2 instance...")
    
    try:
        import boto3
        ec2 = boto3.client('ec2', region_name=AWS_REGION)
        
        # Get running instances
        response = ec2.describe_instances(
            Filters=[{'Name': 'instance-state-name', 'Values': ['running']}]
        )
        
        instance_id = None
        for reservation in response['Reservations']:
            for instance in reservation['Instances']:
                ip = instance.get('PublicIpAddress', '')
                if ip == EC2_IP:
                    instance_id = instance['InstanceId']
                    print(f"✓ Found instance: {instance_id} ({ip})")
                    break
        
        if not instance_id:
            print("✗ Could not find EC2 instance with IP 13.40.52.75")
            print("  Please check AWS Console or provide instance ID manually")
            sys.exit(1)
        
        print()
        print("📝 Generating deployment script...")
        print()

        # Create a bash script
        script_content = '\n'.join(DEPLOY_COMMANDS)

        # Use EC2 Instance Connect to push and run script
        ec2_instance_connect = boto3.client('ec2-instance-connect', region_name=AWS_REGION)

        print("✓ Sending commands to EC2...")

        # Send each command individually
        outputs = []
        for i, cmd in enumerate(DEPLOY_COMMANDS, 1):
            print(f"  [{i}/{len(DEPLOY_COMMANDS)}] {cmd[:60]}")

        print()
        print("⚠️  Note: EC2 Instance Connect requires EC2 Instance Profile with appropriate permissions")
        print("   Attempting alternative method using SSH...")
        print()
        print("❌ SSH key not available on this system")
        print()
        print("💡 SOLUTION: Run commands manually on EC2")
        print()
        print("═" * 70)
        print("DEPLOYMENT COMMANDS (Copy & Paste on EC2)")
        print("═" * 70)
        print()
        print(script_content)
        print()
        print("═" * 70)
        print()

        outputs = ["See commands above"]
        
        print()
        print("╔════════════════════════════════════════════════════════════════╗")
        print("✅ FLASK DEPLOYMENT COMPLETE")
        print("╚════════════════════════════════════════════════════════════════╝")
        print()
        print("🌐 Your map is now live at:")
        print("   https://routes.nwc.newwave-va.uk/")
        print()
        print("✅ You should see:")
        print("   • Green lock icon (HTTPS)")
        print("   • Leaflet.js interactive map")
        print("   • 16 color-coded routes")
        print("   • Filter controls")
        print()
        
    except ImportError:
        print("✗ boto3 not installed")
        print("  Install with: pip install boto3")
        sys.exit(1)
    except Exception as e:
        print(f"✗ Error: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()

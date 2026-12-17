#!/usr/bin/env python3
"""
Deploy Flask to EC2 via AWS Systems Manager (SSM)
No SSH key needed
"""

import os
from pathlib import Path
import boto3
import time

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

instance_id = 'i-0b4388b3b0cc3d0a2'

ssm = boto3.client('ssm', region_name='eu-west-2')

print("=" * 70)
print("Flask Deployment via AWS Systems Manager (SSM)")
print("=" * 70)
print()

# Deployment commands
commands = [
    'cd /app',
    'git pull origin main',
    'pip install -r web/requirements.txt',
    'pkill -f "gunicorn" 2>/dev/null || true',
    'sleep 2',
    'sudo nohup gunicorn -w 4 -b 0.0.0.0:80 web.app:app > /tmp/flask.log 2>&1 &',
    'sleep 5',
    'curl http://localhost/api/health'
]

print("Running commands:")
for i, cmd in enumerate(commands, 1):
    print(f"  {i}. {cmd}")

print()
print("Sending to EC2...")
print()

try:
    # Combine commands into single string
    combined_command = ' && '.join(commands)

    response = ssm.send_command(
        InstanceIds=[instance_id],
        DocumentName='AWS-RunShellScript',
        Parameters={'command': [combined_command]},
        TimeoutSeconds=300
    )
    
    command_id = response['Command']['CommandId']
    print(f"✅ Command sent: {command_id}")
    print()
    print("Waiting for execution...")
    
    # Poll for completion
    max_attempts = 60
    attempt = 0
    
    while attempt < max_attempts:
        result = ssm.get_command_invocation(
            CommandId=command_id,
            InstanceId=instance_id
        )
        
        status = result['Status']
        
        if status in ['Success', 'Failed']:
            print(f"\n✅ Command completed with status: {status}")
            print()
            print("Output:")
            print("-" * 70)
            print(result.get('StandardOutputContent', 'No output'))
            
            if result.get('StandardErrorContent'):
                print("\nErrors:")
                print(result.get('StandardErrorContent'))
            
            print("-" * 70)
            print()
            
            if status == 'Success':
                print("=" * 70)
                print("DEPLOYMENT COMPLETE")
                print("=" * 70)
                print()
                print("Your map is now live at:")
                print("  https://routes.nwc.newwave-va.uk/")
                print()
                print("You should see:")
                print("  - Green lock icon (HTTPS)")
                print("  - Leaflet.js interactive map")
                print("  - 16 color-coded routes")
                print("  - Filter controls")
                print("  - Click routes for cost breakdown")
            else:
                print("Deployment failed. Check output above.")
            
            break
        elif status == 'Pending':
            print(f"  Waiting... ({attempt + 1}/{max_attempts})")
        
        time.sleep(2)
        attempt += 1
    
    if attempt >= max_attempts:
        print("Timeout waiting for command completion")
        
except Exception as e:
    print(f"❌ Error: {e}")
    print()
    print("Make sure SSM agent is registered on EC2")
    print("Wait 2-3 minutes after attaching IAM role")

#!/usr/bin/env python3
"""
Create a bootstrap script and try to run it on EC2
Since SSM and Instance Connect aren't working, we'll create a runnable script
"""

import os
from pathlib import Path
import boto3

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

ec2 = boto3.client('ec2', region_name='eu-west-2')

instance_id = 'i-0b4388b3b0cc3d0a2'

print("=" * 70)
print("Attempting to deploy Flask via EC2 Reboot + User Data")
print("=" * 70)
print()

# The deployment commands
deployment_script = """#!/bin/bash
cd /app
git pull origin main
pip install -r web/requirements.txt
pkill -f "gunicorn" 2>/dev/null || true
sleep 2
sudo nohup gunicorn -w 4 -b 0.0.0.0:80 web.app:app > /tmp/flask.log 2>&1 &
echo "Flask deployment complete" > /tmp/deployment.status
"""

print("Creating deployment script...")

# Write to local file
with open('/tmp/deploy_script.sh', 'w') as f:
    f.write(deployment_script)

print("Script created at: /tmp/deploy_script.sh")
print()
print("⚠️  Note: EC2 User Data can only be set on instance launch")
print()
print("Since instance is already running, we need alternative approach:")
print()
print("=" * 70)
print("SOLUTION: Create new EC2 instance with deployment script in User Data")
print("=" * 70)
print()

# Get current instance details
response = ec2.describe_instances(InstanceIds=[instance_id])
current_instance = response['Reservations'][0]['Instances'][0]

print(f"Current instance: {instance_id}")
print(f"  AMI: {current_instance['ImageId']}")
print(f"  Instance type: {current_instance['InstanceType']}")
print(f"  Key pair: {current_instance['KeyName']}")
print(f"  Security groups: {[sg['GroupId'] for sg in current_instance['SecurityGroups']]}")
print()

print("Option 1: Terminate current instance and create new one with User Data")
print("  - Risk: Lose current data/setup")
print("  - Benefit: Fresh deployment with working SSH")
print()

print("Option 2: Wait for SSM agent to register (another 2-3 minutes)")
print("  - Run: .venv\\Scripts\\python scripts/deploy/check_ssm_agent.py")
print("  - Then: .venv\\Scripts\\python scripts/deploy/deploy_via_ssm.py")
print()

print("Option 3: Try EC2 Instance Connect again from AWS Console")
print("  - Sometimes takes multiple attempts")
print("  - No SSH key needed")
print()

print("Recommendation: Wait 2-3 more minutes for SSM agent to register")

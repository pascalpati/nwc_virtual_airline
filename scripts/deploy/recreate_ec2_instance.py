#!/usr/bin/env python3
"""
Recreate EC2 instance with Flask + MCP auto-deployment
"""

import os
import boto3
import time
from pathlib import Path

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

ec2 = boto3.client('ec2', region_name='eu-west-2')

print("=" * 70)
print("EC2 Instance Recreation with Auto-Deployment")
print("=" * 70)
print()

# Get current instance details
old_instance_id = 'i-0b4388b3b0cc3d0a2'
old_ip = '13.40.52.75'

print(f"Old Instance: {old_instance_id} ({old_ip})")
print()

# Get current instance config
response = ec2.describe_instances(InstanceIds=[old_instance_id])
old_instance = response['Reservations'][0]['Instances'][0]

print("Retrieving current instance configuration...")
ami_id = old_instance['ImageId']
instance_type = old_instance['InstanceType']
security_groups = [sg['GroupId'] for sg in old_instance['SecurityGroups']]
subnet_id = old_instance.get('SubnetId')
vpc_id = old_instance.get('VpcId')

print(f"  AMI: {ami_id}")
print(f"  Instance Type: {instance_type}")
print(f"  Security Groups: {security_groups}")
print(f"  VPC: {vpc_id}")
print()

# Create new SSH key pair
new_key_name = 'nwc-ec2-new-key'
print(f"Creating new SSH key pair: {new_key_name}...")

try:
    # Delete old key if exists
    try:
        ec2.delete_key_pair(KeyName=new_key_name)
        print(f"  Deleted old key pair")
    except:
        pass
    
    # Create new key
    key_response = ec2.create_key_pair(KeyName=new_key_name)
    private_key = key_response['KeyMaterial']
    
    # Save to project directory
    key_path = Path('nwc-ec2-new-key.pem')
    with open(key_path, 'w') as f:
        f.write(private_key)
    
    print(f"✅ SSH key saved: {key_path}")
    print()
    
except Exception as e:
    print(f"❌ Error creating key: {e}")
    exit(1)

# Deployment script for new instance (User Data)
deployment_script = '''#!/bin/bash
set -e
cd /app
git pull origin main
pip install -q -r web/requirements.txt
sudo systemctl stop nwc-mcp 2>/dev/null || true
sudo systemctl stop nwc-flask 2>/dev/null || true
sleep 2
# Start MCP on port 8000
cd /app && sudo nohup python -m src.mcp.server > /tmp/mcp.log 2>&1 &
sleep 3
# Start Flask on port 80
sudo nohup gunicorn -w 4 -b 0.0.0.0:80 web.app:app > /tmp/flask.log 2>&1 &
echo "Deployment complete" > /tmp/deployment.status
'''

print("Creating new EC2 instance with auto-deployment...")
print(f"  AMI: {ami_id}")
print(f"  Instance Type: {instance_type}")
print(f"  Key Pair: {new_key_name}")
print()

try:
    # Launch new instance
    response = ec2.run_instances(
        ImageId=ami_id,
        MinCount=1,
        MaxCount=1,
        InstanceType=instance_type,
        KeyName=new_key_name,
        SecurityGroupIds=security_groups,
        UserData=deployment_script,
        TagSpecifications=[
            {
                'ResourceType': 'instance',
                'Tags': [
                    {'Key': 'Name', 'Value': 'nwc-ec2-flask-mcp'},
                    {'Key': 'Purpose', 'Value': 'Virtual Airline MCP + Flask'},
                ]
            }
        ]
    )
    
    new_instance_id = response['Instances'][0]['InstanceId']
    print(f"✅ New instance created: {new_instance_id}")
    print()
    print("Waiting for instance to start (30 seconds)...")
    time.sleep(30)
    
    # Get new instance IP
    response = ec2.describe_instances(InstanceIds=[new_instance_id])
    new_instance = response['Reservations'][0]['Instances'][0]
    new_ip = new_instance.get('PublicIpAddress', 'Pending...')
    
    print(f"✅ New Instance IP: {new_ip}")
    print()
    
    # Terminate old instance
    print("Terminating old instance...")
    ec2.terminate_instances(InstanceIds=[old_instance_id])
    print(f"✅ Old instance {old_instance_id} terminated")
    print()
    
    # Save summary
    print("=" * 70)
    print("INSTANCE RECREATION COMPLETE")
    print("=" * 70)
    print()
    print(f"Old Instance: {old_instance_id} (TERMINATED)")
    print(f"New Instance: {new_instance_id}")
    print(f"New IP Address: {new_ip}")
    print(f"SSH Key: nwc-ec2-new-key.pem")
    print()
    print("Next steps:")
    print(f"  1. Update .env file:")
    print(f"     MCP_URL=http://{new_ip}:8000/mcp")
    print()
    print(f"  2. Update Cloudflare A record:")
    print(f"     routes.nwc → {new_ip}")
    print()
    print("  3. Wait 2-3 minutes for deployment to complete")
    print()
    print(f"  4. Verify Flask:")
    print(f"     curl http://{new_ip}/api/health")
    print()
    print(f"  5. Verify MCP:")
    print(f"     curl http://{new_ip}:8000/mcp")
    print()
    
    # Save to file
    with open('NEW_INSTANCE_INFO.txt', 'w') as f:
        f.write(f"Old Instance: {old_instance_id}\n")
        f.write(f"New Instance: {new_instance_id}\n")
        f.write(f"New IP: {new_ip}\n")
        f.write(f"SSH Key: nwc-ec2-new-key.pem\n")
        f.write(f"\nUpdate .env:\n")
        f.write(f"MCP_URL=http://{new_ip}:8000/mcp\n")
    
    print(f"Saved to: NEW_INSTANCE_INFO.txt")
    
except Exception as e:
    print(f"❌ Error: {e}")
    exit(1)

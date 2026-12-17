#!/usr/bin/env python3
"""Check EC2 instance health and connectivity"""

import os
from pathlib import Path
import boto3
import socket

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

ec2 = boto3.client('ec2', region_name='eu-west-2')

print("🔍 Checking EC2 Instance Health...")
print()

# Get instance
response = ec2.describe_instances(InstanceIds=['i-0b4388b3b0cc3d0a2'])
instance = response['Reservations'][0]['Instances'][0]

print(f"Instance ID:    {instance['InstanceId']}")
print(f"State:          {instance['State']['Name']}")
print(f"Public IP:      {instance.get('PublicIpAddress')}")
print()

# Check security group
sg_ids = [sg['GroupId'] for sg in instance['SecurityGroups']]
print(f"Security Groups: {', '.join(sg_ids)}")

# Get security group details
ec2_sg = boto3.client('ec2', region_name='eu-west-2')
for sg_id in sg_ids:
    sg_response = ec2_sg.describe_security_groups(GroupIds=[sg_id])
    sg = sg_response['SecurityGroups'][0]
    print(f"\n  {sg['GroupName']} ({sg_id}):")
    print(f"    Inbound Rules:")
    for rule in sg['IpPermissions']:
        proto = rule.get('IpProtocol', 'all')
        from_port = rule.get('FromPort', 'all')
        to_port = rule.get('ToPort', 'all')
        cidr = rule.get('IpRanges', [{}])[0].get('CidrIp', 'N/A')
        print(f"      {proto} {from_port}:{to_port} {cidr}")

# Test connectivity to ports
print()
print("🌐 Testing Network Connectivity:")
ip = instance.get('PublicIpAddress')

ports = [22, 80, 5000, 8000]
for port in ports:
    try:
        socket.create_connection((ip, port), timeout=2)
        print(f"  Port {port}: ✅ Open")
    except (socket.timeout, ConnectionRefusedError, OSError):
        print(f"  Port {port}: ❌ Closed/Timeout")

print()
print("ℹ️  EC2 Instance Connect Issue:")
print("  - Instance is running")
print("  - Port 22 (SSH) may be closed or restricted")
print()
print("✅ Workaround: Deploy via AWS SSM or manually via SSH if you have the key")

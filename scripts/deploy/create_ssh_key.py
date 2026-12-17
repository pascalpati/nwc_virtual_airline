#!/usr/bin/env python3
"""Create new SSH key pair for EC2 access"""

import os
import boto3
import json
from pathlib import Path

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

ec2 = boto3.client('ec2', region_name='eu-west-2')

key_name = 'nwc-ec2-deploy-key'
key_path = Path.home() / '.ssh' / f'{key_name}.pem'

print("🔑 Creating SSH Key Pair for EC2...")
print()

# Create .ssh directory if it doesn't exist
key_path.parent.mkdir(parents=True, exist_ok=True)

try:
    # Create key pair
    response = ec2.create_key_pair(KeyName=key_name)
    
    # Save private key
    with open(key_path, 'w') as f:
        f.write(response['KeyMaterial'])
    
    # Set permissions (Windows doesn't support chmod, but this is good practice on Unix)
    os.chmod(key_path, 0o400)
    
    print(f"✅ SSH key created!")
    print(f"   Key name:  {key_name}")
    print(f"   Saved to:  {key_path}")
    print()
    print(f"Fingerprint: {response.get('KeyFingerprint', 'N/A')}")
    print()
    print("Now you can SSH into EC2:")
    print(f"   ssh -i \"{key_path}\" ec2-user@13.40.52.75")
    print()
    
except ec2.exceptions.ClientError as e:
    if 'InvalidKeyPair.Duplicate' in str(e):
        print(f"⚠️  Key pair '{key_name}' already exists in AWS")
        print(f"   Downloading existing key from AWS...")
        
        # If key already exists, we need to download it or create a different one
        print(f"   Run this command to use existing key:")
        print(f"   ssh -i ~/.ssh/{key_name}.pem ec2-user@13.40.52.75")
        print()
        print("   If you don't have the existing key file, create a new one with a different name")
    else:
        print(f"❌ Error: {e}")
except Exception as e:
    print(f"❌ Error: {e}")

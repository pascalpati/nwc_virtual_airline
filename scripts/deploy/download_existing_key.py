#!/usr/bin/env python3
"""
The 'nwc-ec2-key' already exists in AWS but we need to retrieve it.
Unfortunately, AWS EC2 key pairs cannot be retrieved after creation.

Options:
1. Use the original .pem file if you still have it
2. Create a new AMI image from the current instance 
3. Use AWS Systems Manager Session Manager
4. Use EC2 Instance Connect
"""

print("=" * 70)
print("SSH Key Issue - Solutions")
print("=" * 70)
print()

print("Existing Key Pair: nwc-ec2-key")
print("Problem: The original .pem file was not saved/retrieved")
print("AWS does NOT allow retrieving existing key pair private keys")
print()

print("Solutions:")
print()
print("OPTION 1: Use AWS Systems Manager Session Manager")
print("  - No SSH key needed")
print("  - Requires IAM role on EC2 (currently not attached)")
print()

print("OPTION 2: Use EC2 Instance Connect")
print("  - No SSH key needed")
print("  - Browser-based terminal")
print("  - Easiest option")
print("  - Failed earlier but may work on retry")
print()

print("OPTION 3: Create new key pair and authorize it")
print("  - Delete existing key pair from AWS")
print("  - Create new one with retrieval")
print("  - Manually add to EC2 authorized_keys via Systems Manager")
print()

print("OPTION 4: Terminate instance and create new one with key")
print("  - Most reliable")
print("  - Recreates EC2 instance with new key pair")
print("  - Takes ~5-10 minutes")
print()

print("=" * 70)
print()
print("RECOMMENDED: Use EC2 Instance Connect in AWS Console")
print()
print("Steps:")
print("  1. Go to AWS Console")
print("  2. EC2 > Instances > Select 13.40.52.75")
print("  3. Click 'Connect' button")
print("  4. Select 'EC2 Instance Connect' tab")
print("  5. Click 'Connect'")
print("  6. Run deployment commands in browser terminal")
print()

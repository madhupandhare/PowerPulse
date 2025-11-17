#!/usr/bin/env python3
"""
PowerPulse - AWS Cognito Setup Script
-------------------------------------
This script creates a Cognito User Pool and App Client for PowerPulse.
It is designed to run inside AWS Cloud9 or EC2 environments
that already have an attached IAM role with Cognito permissions.

It will automatically:
- Create a new Cognito User Pool (if not already existing)
- Create an App Client for authentication
- Update .env file with Cognito IDs
"""

import os
import sys
import boto3
from botocore.exceptions import ClientError

# ----------------------------------------------
# Global Config
# ----------------------------------------------
AWS_REGION = os.getenv('AWS_REGION', 'us-east-1')
USER_POOL_NAME = 'PowerPulseUserPool'
APP_CLIENT_NAME = 'PowerPulseAppClient'
ENV_FILE_PATH = '.env'


def setup_cognito():
    """Create Cognito User Pool and App Client using IAM Role credentials"""
    print("=" * 60)
    print("PowerPulse - Cognito Setup Script")
    print("=" * 60)

    try:
        # ✅ Automatically use IAM Role credentials from Cloud9
        cognito = boto3.client('cognito-idp', region_name=AWS_REGION)

        # ----------------------------------------------------------
        # Step 1: Check if a user pool already exists
        # ----------------------------------------------------------
        existing_pools = cognito.list_user_pools(MaxResults=10).get('UserPools', [])
        for pool in existing_pools:
            if pool['Name'] == USER_POOL_NAME:
                print(f"⚠️ User Pool '{USER_POOL_NAME}' already exists.")
                user_pool_id = pool['Id']
                break
        else:
            # ----------------------------------------------------------
            # Step 2: Create a new User Pool
            # ----------------------------------------------------------
            print("Creating new Cognito User Pool...")
            pool_response = cognito.create_user_pool(
                PoolName=USER_POOL_NAME,
                Policies={
                    'PasswordPolicy': {
                        'MinimumLength': 8,
                        'RequireUppercase': True,
                        'RequireLowercase': True,
                        'RequireNumbers': True,
                        'RequireSymbols': False
                    }
                },
                AutoVerifiedAttributes=['email'],
                UsernameAttributes=['email'],
                UsernameConfiguration={'CaseSensitive': False},
                Schema=[
                    {
                        'Name': 'email',
                        'AttributeDataType': 'String',
                        'Required': True,
                        'Mutable': True
                    }
                ],
                AccountRecoverySetting={
                    'RecoveryMechanisms': [
                        {'Priority': 1, 'Name': 'verified_email'}
                    ]
                }
            )
            user_pool_id = pool_response['UserPool']['Id']
            print(f"✅ User Pool created: {user_pool_id}")

        # ----------------------------------------------------------
        # Step 3: Check or Create App Client
        # ----------------------------------------------------------
        clients = cognito.list_user_pool_clients(UserPoolId=user_pool_id, MaxResults=10)
        app_client_id = None
        for client in clients.get('UserPoolClients', []):
            if client['ClientName'] == APP_CLIENT_NAME:
                print(f"⚠️ App Client '{APP_CLIENT_NAME}' already exists.")
                app_client_id = client['ClientId']
                break

        if not app_client_id:
            print("\nCreating App Client...")
            client_response = cognito.create_user_pool_client(
                UserPoolId=user_pool_id,
                ClientName=APP_CLIENT_NAME,
                GenerateSecret=False,  # public web client
                RefreshTokenValidity=30,
                AccessTokenValidity=60,
                IdTokenValidity=60,
                TokenValidityUnits={
                    'AccessToken': 'minutes',
                    'IdToken': 'minutes',
                    'RefreshToken': 'days'
                },
                ExplicitAuthFlows=[
                    'ALLOW_USER_PASSWORD_AUTH',
                    'ALLOW_REFRESH_TOKEN_AUTH',
                    'ALLOW_USER_SRP_AUTH'
                ],
                PreventUserExistenceErrors='ENABLED'
            )
            app_client_id = client_response['UserPoolClient']['ClientId']
            print(f"✅ App Client created: {app_client_id}")

        # ----------------------------------------------------------
        # Step 4: Update .env file with new values
        # ----------------------------------------------------------
        update_env_file(user_pool_id, app_client_id)

        print("\n" + "=" * 60)
        print("🎉 SUCCESS! Cognito setup complete.")
        print("=" * 60)
        print(f"User Pool ID: {user_pool_id}")
        print(f"App Client ID: {app_client_id}")
        print("\nThese values have been saved to your .env file.")
        print("You can now integrate Cognito authentication in Django.")
        print("=" * 60)

    except ClientError as e:
        print(f"\n❌ AWS Error: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Unexpected Error: {e}")
        sys.exit(1)


def update_env_file(user_pool_id, app_client_id):
    """Create or update .env file with Cognito IDs"""
    lines = []
    if os.path.exists(ENV_FILE_PATH):
        with open(ENV_FILE_PATH, 'r') as f:
            lines = f.readlines()

    new_lines = []
    found_pool, found_client = False, False
    for line in lines:
        if line.startswith('COGNITO_USER_POOL_ID='):
            new_lines.append(f'COGNITO_USER_POOL_ID={user_pool_id}\n')
            found_pool = True
        elif line.startswith('COGNITO_APP_CLIENT_ID='):
            new_lines.append(f'COGNITO_APP_CLIENT_ID={app_client_id}\n')
            found_client = True
        else:
            new_lines.append(line)

    if not found_pool:
        new_lines.append(f'COGNITO_USER_POOL_ID={user_pool_id}\n')
    if not found_client:
        new_lines.append(f'COGNITO_APP_CLIENT_ID={app_client_id}\n')

    with open(ENV_FILE_PATH, 'w') as f:
        f.writelines(new_lines)

    print("✅ .env file updated with Cognito details.")
    
def admin_confirm_sign_up(username, user_pool_id, cognito_client):
    try:
        cognito_client.admin_confirm_sign_up(
            UserPoolId=user_pool_id,
            Username=username
        )
        print(f"User {username} confirmed successfully.")
        return {"success": True, "message": f"User {username} confirmed successfully."}
    except ClientError as e:
        print(f"Error confirming user {username}: {e}")
        return {"success": False, "error": e.response['Error']['Message']}


if __name__ == '__main__':
    setup_cognito()

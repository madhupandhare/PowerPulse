"""
Fix DynamoDB tables - Automatically delete and recreate with proper indexes
Run in Cloud9: python fix_dynamodb_tables.py
"""

import os
import django
import boto3
from botocore.exceptions import ClientError, NoCredentialsError, EndpointConnectionError

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'powerpulse.settings')
django.setup()

from powerpulse_core.aws_config import get_dynamodb_resource


def check_aws_credentials():
    """Verify AWS credentials before proceeding."""
    print("Checking AWS credentials...")
    sts = boto3.client("sts")

    try:
        identity = sts.get_caller_identity()
        print(f"✅ AWS credentials valid - using account: {identity['Account']}, ARN: {identity['Arn']}")
        return True
    except NoCredentialsError:
        print("❌ No AWS credentials found. Please configure them using `aws configure` or assign an IAM role.")
        return False
    except ClientError as e:
        print(f"❌ AWS credentials invalid or expired: {e}")
        return False
    except EndpointConnectionError as e:
        print(f"❌ Network/region issue: {e}")
        return False


def fix_tables():
    print("=" * 60)
    print("FIXING DYNAMODB TABLES")
    print("=" * 60)

    if not check_aws_credentials():
        print("Exiting - please fix AWS credentials first.")
        return

    dynamodb = get_dynamodb_resource()

    # Table definitions
    tables_config = {
        'PowerPulseReadings': {
            'KeySchema': [
                {'AttributeName': 'reading_id', 'KeyType': 'HASH'},
                {'AttributeName': 'timestamp', 'KeyType': 'RANGE'},
            ],
            'AttributeDefinitions': [
                {'AttributeName': 'reading_id', 'AttributeType': 'S'},
                {'AttributeName': 'timestamp', 'AttributeType': 'N'},
                {'AttributeName': 'device_id', 'AttributeType': 'S'},
                {'AttributeName': 'user_id', 'AttributeType': 'S'},
            ],
            'GlobalSecondaryIndexes': [
                {
                    'IndexName': 'device_id-timestamp-index',
                    'KeySchema': [
                        {'AttributeName': 'device_id', 'KeyType': 'HASH'},
                        {'AttributeName': 'timestamp', 'KeyType': 'RANGE'},
                    ],
                    'Projection': {'ProjectionType': 'ALL'},
                    'ProvisionedThroughput': {
                        'ReadCapacityUnits': 10,
                        'WriteCapacityUnits': 10
                    }
                },
                {
                    'IndexName': 'user_id-timestamp-index',
                    'KeySchema': [
                        {'AttributeName': 'user_id', 'KeyType': 'HASH'},
                        {'AttributeName': 'timestamp', 'KeyType': 'RANGE'},
                    ],
                    'Projection': {'ProjectionType': 'ALL'},
                    'ProvisionedThroughput': {
                        'ReadCapacityUnits': 10,
                        'WriteCapacityUnits': 10
                    }
                }
            ]
        },
        'PowerPulseAlerts': {
            'KeySchema': [
                {'AttributeName': 'alert_id', 'KeyType': 'HASH'},
            ],
            'AttributeDefinitions': [
                {'AttributeName': 'alert_id', 'AttributeType': 'S'},
                {'AttributeName': 'user_id', 'AttributeType': 'S'},
                {'AttributeName': 'created_at', 'AttributeType': 'N'},
            ],
            'GlobalSecondaryIndexes': [
                {
                    'IndexName': 'user_id-created_at-index',
                    'KeySchema': [
                        {'AttributeName': 'user_id', 'KeyType': 'HASH'},
                        {'AttributeName': 'created_at', 'KeyType': 'RANGE'},
                    ],
                    'Projection': {'ProjectionType': 'ALL'},
                    'ProvisionedThroughput': {
                        'ReadCapacityUnits': 5,
                        'WriteCapacityUnits': 5
                    }
                }
            ]
        }
    }

    # Iterate over tables
    for table_name, config in tables_config.items():
        print(f"\n{'=' * 60}")
        print(f"Processing: {table_name}")
        print(f"{'=' * 60}")

        try:
            table = dynamodb.Table(table_name)
            table.load()
            print(f"✅ Table exists. Status: {table.table_status}")

            existing_indexes = {idx["IndexName"] for idx in table.global_secondary_indexes or []}
            expected_indexes = {idx["IndexName"] for idx in config.get("GlobalSecondaryIndexes", [])}

            if expected_indexes.issubset(existing_indexes):
                print(f"✅ All expected indexes exist: {', '.join(existing_indexes)}")
                continue
            else:
                print(f"⚠ Missing or incorrect indexes on {table_name}. Recreating table...")

        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceNotFoundException':
                print(f"⚠ Table {table_name} does not exist. Creating new one...")
            else:
                print(f"❌ Error loading {table_name}: {e}")
                continue

        # Recreate table
        recreate_table(dynamodb, table_name, config)

    print(f"\n{'=' * 60}")
    print("✅ DONE - DynamoDB tables verified and fixed.")
    print(f"{'=' * 60}")


def recreate_table(dynamodb, table_name, config):
    """Deletes and recreates a DynamoDB table with the given config."""
    client = dynamodb.meta.client

    # Delete if exists
    try:
        print(f"🗑️  Deleting {table_name}...")
        client.delete_table(TableName=table_name)
        waiter = client.get_waiter('table_not_exists')
        waiter.wait(TableName=table_name)
        print(f"✅ Deleted {table_name}")
    except ClientError as e:
        if e.response['Error']['Code'] != 'ResourceNotFoundException':
            print(f"⚠ Could not delete table {table_name}: {e}")

    # Create new table
    print(f"🚀 Creating {table_name} with indexes...")
    table_params = {
        'TableName': table_name,
        'KeySchema': config['KeySchema'],
        'AttributeDefinitions': config['AttributeDefinitions'],
        'ProvisionedThroughput': {
            'ReadCapacityUnits': 5,
            'WriteCapacityUnits': 5
        }
    }

    if 'GlobalSecondaryIndexes' in config:
        table_params['GlobalSecondaryIndexes'] = config['GlobalSecondaryIndexes']

    new_table = dynamodb.create_table(**table_params)
    new_table.wait_until_exists()
    print(f"✅ {table_name} created successfully with indexes: "
          f"{', '.join([idx['IndexName'] for idx in config.get('GlobalSecondaryIndexes', [])])}")


if __name__ == '__main__':
    fix_tables()

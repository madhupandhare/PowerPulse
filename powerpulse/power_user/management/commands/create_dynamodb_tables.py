from django.core.management.base import BaseCommand
from django.conf import settings
from botocore.exceptions import ClientError
from powerpulse_core.aws_config import get_dynamodb_resource

class Command(BaseCommand):
    help = 'Create all DynamoDB tables for PowerPulse'

    def handle(self, *args, **options):
        # Use automatic credential detection (works with Cloud9)
        dynamodb = get_dynamodb_resource()
        
        tables_config = [
            {
                'name': 'PowerPulseUsers',
                'key_schema': [
                    {'AttributeName': 'user_id', 'KeyType': 'HASH'},
                ],
                'attribute_definitions': [
                    {'AttributeName': 'user_id', 'AttributeType': 'S'},
                    {'AttributeName': 'email', 'AttributeType': 'S'},
                ],
                'global_secondary_indexes': [
                    {
                        'IndexName': 'email-index',
                        'KeySchema': [
                            {'AttributeName': 'email', 'KeyType': 'HASH'},
                        ],
                        'Projection': {'ProjectionType': 'ALL'},
                        'ProvisionedThroughput': {
                            'ReadCapacityUnits': 5,
                            'WriteCapacityUnits': 5
                        }
                    }
                ]
            },
            {
                'name': 'PowerPulseSessions',
                'key_schema': [
                    {'AttributeName': 'session_id', 'KeyType': 'HASH'},
                ],
                'attribute_definitions': [
                    {'AttributeName': 'session_id', 'AttributeType': 'S'},
                    {'AttributeName': 'user_id', 'AttributeType': 'S'},
                ],
                'global_secondary_indexes': [
                    {
                        'IndexName': 'user_id-index',
                        'KeySchema': [
                            {'AttributeName': 'user_id', 'KeyType': 'HASH'},
                        ],
                        'Projection': {'ProjectionType': 'ALL'},
                        'ProvisionedThroughput': {
                            'ReadCapacityUnits': 5,
                            'WriteCapacityUnits': 5
                        }
                    }
                ]
            },
            {
                'name': 'PowerPulseReadings',
                'key_schema': [
                    {'AttributeName': 'reading_id', 'KeyType': 'HASH'},
                    {'AttributeName': 'timestamp', 'KeyType': 'RANGE'},
                ],
                'attribute_definitions': [
                    {'AttributeName': 'reading_id', 'AttributeType': 'S'},
                    {'AttributeName': 'timestamp', 'AttributeType': 'N'},
                    {'AttributeName': 'device_id', 'AttributeType': 'S'},
                ],
                'global_secondary_indexes': [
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
                    }
                ]
            },
            {
                'name': 'PowerPulseBackups',
                'key_schema': [
                    {'AttributeName': 'backup_id', 'KeyType': 'HASH'},
                ],
                'attribute_definitions': [
                    {'AttributeName': 'backup_id', 'AttributeType': 'S'},
                    {'AttributeName': 'created_at', 'AttributeType': 'N'},
                ],
                'global_secondary_indexes': [
                    {
                        'IndexName': 'created_at-index',
                        'KeySchema': [
                            {'AttributeName': 'created_at', 'KeyType': 'HASH'},
                        ],
                        'Projection': {'ProjectionType': 'ALL'},
                        'ProvisionedThroughput': {
                            'ReadCapacityUnits': 5,
                            'WriteCapacityUnits': 5
                        }
                    }
                ]
            },
            {
                'name': 'PowerPulseAlerts',
                'key_schema': [
                    {'AttributeName': 'alert_id', 'KeyType': 'HASH'},
                ],
                'attribute_definitions': [
                    {'AttributeName': 'alert_id', 'AttributeType': 'S'},
                    {'AttributeName': 'user_id', 'AttributeType': 'S'},
                    {'AttributeName': 'created_at', 'AttributeType': 'N'},
                ],
                'global_secondary_indexes': [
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
            },
        ]
        
        for table_config in tables_config:
            table_name = table_config['name']
            
            try:
                existing_table = dynamodb.Table(table_name)
                existing_table.load()
                self.stdout.write(self.style.WARNING(f'Table {table_name} already exists'))
            except ClientError as e:
                if e.response['Error']['Code'] == 'ResourceNotFoundException':
                    self.stdout.write(f'Creating table {table_name}...')
                    
                    table_params = {
                        'TableName': table_name,
                        'KeySchema': table_config['key_schema'],
                        'AttributeDefinitions': table_config['attribute_definitions'],
                        'ProvisionedThroughput': {
                            'ReadCapacityUnits': 5,
                            'WriteCapacityUnits': 5
                        }
                    }
                    
                    if 'global_secondary_indexes' in table_config:
                        table_params['GlobalSecondaryIndexes'] = table_config['global_secondary_indexes']
                    
                    table = dynamodb.create_table(**table_params)
                    table.wait_until_exists()
                    self.stdout.write(self.style.SUCCESS(f'Table {table_name} created successfully'))
                else:
                    self.stdout.write(self.style.ERROR(f'Error checking table {table_name}: {str(e)}'))
        
        self.stdout.write(self.style.SUCCESS('All tables processed'))

from django.core.management.base import BaseCommand
from django.conf import settings
from power_backup.services import S3BackupService, BackupDynamoDBService
from datetime import datetime
import json


class Command(BaseCommand):
    help = 'Create a backup of PowerPulse data to S3'

    def add_arguments(self, parser):
        parser.add_argument(
            '--type',
            type=str,
            default='all',
            choices=['readings', 'alerts', 'devices', 'all'],
            help='Type of backup to create'
        )
        parser.add_argument(
            '--description',
            type=str,
            default='',
            help='Optional description for the backup'
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=1000,
            help='Maximum number of items to backup per table'
        )

    def handle(self, *args, **options):
        backup_type = options['type']
        description = options['description'] or f'Automated backup - {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'
        limit = options['limit']

        self.stdout.write(self.style.SUCCESS(f'Starting backup: {backup_type}'))

        try:
            # Fetch data from DynamoDB
            db_service = BackupDynamoDBService()
            
            table_map = {
                'readings': settings.DYNAMODB_TABLES.get('readings', 'PowerPulseReadings'),
                'alerts': settings.DYNAMODB_TABLES.get('alerts', 'PowerPulseAlerts'),
                'devices': settings.DYNAMODB_TABLES.get('users', 'PowerPulseUsers'),
            }

            if backup_type == 'all':
                # Backup all tables
                self.stdout.write('Backing up all tables...')
                all_items = {}
                total_items = 0
                
                for table_type, table_name in table_map.items():
                    self.stdout.write(f'  Fetching {table_type} from {table_name}...')
                    result = db_service.fetch_table_data(table_name, limit)
                    if result['success']:
                        all_items[table_type] = result['items']
                        count = len(result['items'])
                        total_items += count
                        self.stdout.write(self.style.SUCCESS(f'    ✓ Fetched {count} items'))
                    else:
                        self.stdout.write(self.style.ERROR(f'    ✗ Failed: {result.get("error")}'))
                
                data = {
                    'backup_type': 'all',
                    'description': description,
                    'timestamp': datetime.now().isoformat(),
                    'source': 'automated_command',
                    'tables': all_items,
                    'total_items': total_items
                }
            else:
                # Backup specific table
                table_name = table_map.get(backup_type)
                if not table_name:
                    self.stdout.write(self.style.ERROR(f'Invalid backup type: {backup_type}'))
                    return

                self.stdout.write(f'Fetching data from {table_name}...')
                result = db_service.fetch_table_data(table_name, limit)
                
                if not result['success']:
                    self.stdout.write(self.style.ERROR(f'Failed to fetch data: {result.get("error")}'))
                    return
                
                data = {
                    'backup_type': backup_type,
                    'description': description,
                    'timestamp': datetime.now().isoformat(),
                    'source': 'automated_command',
                    'items': result['items'],
                    'count': result['count']
                }
                self.stdout.write(self.style.SUCCESS(f'✓ Fetched {result["count"]} items'))

            # Add metadata
            data['metadata'] = {
                'created_by': 'system',
                'description': description,
                'created_at': datetime.now().isoformat(),
                'command': 'create_backup'
            }

            # Upload to S3
            self.stdout.write('Uploading to S3...')
            s3_service = S3BackupService()
            result = s3_service.upload_backup(data, backup_type)

            if result['success']:
                self.stdout.write(self.style.SUCCESS(f'✓ Uploaded to S3'))
                self.stdout.write(f'  Backup ID: {result["backup_id"]}')
                self.stdout.write(f'  S3 Key: {result["s3_key"]}')

                # Log to DynamoDB
                self.stdout.write('Logging to DynamoDB...')
                data_size = len(json.dumps(data))
                log_result = db_service.log_backup(
                    backup_id=result['backup_id'],
                    backup_type=backup_type,
                    s3_key=result['s3_key'],
                    size=data_size,
                    status='success'
                )

                if log_result['success']:
                    self.stdout.write(self.style.SUCCESS(f'✓ Logged to DynamoDB'))
                else:
                    self.stdout.write(self.style.WARNING(f'⚠ Failed to log: {log_result.get("error")}'))

                self.stdout.write(self.style.SUCCESS(f'\n✓ Backup completed successfully!'))
                self.stdout.write(f'Total size: {data_size} bytes')
            else:
                self.stdout.write(self.style.ERROR(f'✗ Failed to upload: {result.get("error")}'))

        except Exception as e:
            self.stdout.write(self.style.ERROR(f'✗ Error creating backup: {str(e)}'))

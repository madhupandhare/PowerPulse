from django.core.management.base import BaseCommand
from power_backup.services import S3BackupService
import json


class Command(BaseCommand):
    help = 'Restore a backup from S3'

    def add_arguments(self, parser):
        parser.add_argument(
            '--s3-key',
            type=str,
            required=True,
            help='S3 key of the backup to restore'
        )
        parser.add_argument(
            '--output',
            type=str,
            default='',
            help='Output file path to save the backup data (optional)'
        )
        parser.add_argument(
            '--print',
            action='store_true',
            help='Print backup contents to stdout'
        )

    def handle(self, *args, **options):
        s3_key = options['s3_key']
        output_file = options['output']
        print_output = options['print']

        self.stdout.write(self.style.SUCCESS(f'Restoring backup from: {s3_key}'))

        try:
            # Download from S3
            s3_service = S3BackupService()
            result = s3_service.download_backup(s3_key)

            if not result['success']:
                self.stdout.write(self.style.ERROR(f'✗ Failed to download backup: {result.get("error")}'))
                return

            data = result.get('data', {})
            self.stdout.write(self.style.SUCCESS(f'✓ Downloaded backup successfully'))

            # Display summary
            backup_type = data.get('backup_type', 'unknown')
            timestamp = data.get('timestamp', 'N/A')
            description = data.get('description', 'No description')

            self.stdout.write('\nBackup Summary:')
            self.stdout.write(f'  Type: {backup_type}')
            self.stdout.write(f'  Timestamp: {timestamp}')
            self.stdout.write(f'  Description: {description}')

            if backup_type == 'all':
                tables = data.get('tables', {})
                self.stdout.write(f'  Total tables: {len(tables)}')
                for table_name, items in tables.items():
                    self.stdout.write(f'    - {table_name}: {len(items)} items')
            else:
                items = data.get('items', [])
                self.stdout.write(f'  Total items: {len(items)}')

            # Save to file if specified
            if output_file:
                with open(output_file, 'w') as f:
                    json.dump(data, f, indent=2)
                self.stdout.write(self.style.SUCCESS(f'\n✓ Saved to: {output_file}'))

            # Print to stdout if requested
            if print_output:
                self.stdout.write('\nBackup Contents:')
                self.stdout.write(json.dumps(data, indent=2))

            self.stdout.write(self.style.SUCCESS(f'\n✓ Restore completed successfully!'))

        except Exception as e:
            self.stdout.write(self.style.ERROR(f'✗ Error restoring backup: {str(e)}'))

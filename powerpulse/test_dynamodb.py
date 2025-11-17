"""
Test script to verify DynamoDB connection and tables
Run this in Cloud9 to check if tables were created successfully
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'powerpulse.settings')
django.setup()

from powerpulse_core.aws_config import get_dynamodb_resource
from django.conf import settings

def test_connection():
    """Test DynamoDB connection and list tables"""
    try:
        print("Testing DynamoDB connection...")
        dynamodb = get_dynamodb_resource()
        
        print("\n✓ Successfully connected to DynamoDB")
        
        # List all tables
        print("\nChecking for PowerPulse tables:")
        
        expected_tables = [
            'PowerPulseUsers',
            'PowerPulseSessions',
            'PowerPulseReadings',
            'PowerPulseBackups',
            'PowerPulseAlerts'
        ]
        
        for table_name in expected_tables:
            try:
                table = dynamodb.Table(table_name)
                table.load()  # This will raise an error if table doesn't exist
                print(f"  ✓ {table_name} - EXISTS")
                
                # Get table details
                print(f"    - Status: {table.table_status}")
                print(f"    - Item count: {table.item_count}")
                
            except Exception as e:
                if 'ResourceNotFoundException' in str(e):
                    print(f"  ✗ {table_name} - NOT FOUND")
                else:
                    print(f"  ✗ {table_name} - ERROR: {str(e)}")
        
        print("\n" + "="*60)
        print("SUMMARY:")
        print("="*60)
        print("If tables are NOT FOUND, run:")
        print("  python manage.py create_dynamodb_tables")
        print()
        
    except Exception as e:
        print(f"\n✗ Failed to connect to DynamoDB")
        print(f"Error: {str(e)}")
        print("\nMake sure you're running this in Cloud9 with proper IAM permissions")
        return False
    
    return True

if __name__ == '__main__':
    test_connection()

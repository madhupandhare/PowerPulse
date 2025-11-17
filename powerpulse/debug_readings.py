"""
Debug script to test readings retrieval
Run in Cloud9: python debug_readings.py
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'powerpulse.settings')
django.setup()

from power_data.services import ReadingService
from powerpulse_core.utils import get_current_timestamp, format_timestamp

def test_readings():
    print("="*60)
    print("TESTING READINGS RETRIEVAL")
    print("="*60)
    
    service = ReadingService()
    
    print(f"\nAWS Enabled: {service.aws_enabled}")
    print(f"Table exists: {service.table is not None}")
    
    # Test with device-001
    device_id = 'device-001'
    current_time = get_current_timestamp()
    start_time = current_time - (7 * 24 * 60 * 60)  # 7 days ago
    
    print(f"\nQuerying device: {device_id}")
    print(f"Time range: {format_timestamp(start_time)} to {format_timestamp(current_time)}")
    
    result = service.get_readings_by_device(device_id, start_time, current_time)
    
    print(f"\nResult:")
    print(f"  Success: {result.get('success')}")
    print(f"  Error: {result.get('error')}")
    print(f"  Warning: {result.get('warning')}")
    print(f"  Reading count: {len(result.get('readings', []))}")
    
    if result.get('readings'):
        print(f"\nFirst reading:")
        first = result['readings'][0]
        for key, value in first.items():
            if key == 'timestamp':
                print(f"  {key}: {value} ({format_timestamp(value)})")
            else:
                print(f"  {key}: {value}")
    
    # Try other devices
    for dev_id in ['device-002', 'device-003']:
        result = service.get_readings_by_device(dev_id, start_time, current_time)
        count = len(result.get('readings', []))
        print(f"\n{dev_id}: {count} readings")

if __name__ == '__main__':
    test_readings()

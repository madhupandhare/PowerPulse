import logging
from django.conf import settings
from botocore.exceptions import ClientError
from boto3.dynamodb.conditions import Key

from powerpulse_core.logger import log_aws_operation
from powerpulse_core.utils import sanitize_dynamodb_item, get_current_timestamp
from powerpulse_core.aws_config import get_dynamodb_resource, refresh_credentials

logger = logging.getLogger('powerpulse.aws')


class DashboardService:
    def __init__(self):
        self.aws_enabled = settings.AWS_ENABLED
        if self.aws_enabled:
            try:
                
                self.dynamodb = get_dynamodb_resource()
                log_aws_operation('AWS', 'init', 'SUCCESS', 'DashboardService initialized')
            except Exception as e:
                log_aws_operation('AWS', 'init', 'ERROR', f'Failed to initialize: {str(e)}')
                self.aws_enabled = False
        else:
            log_aws_operation('AWS', 'init', 'DISABLED', 'AWS disabled in settings')

    
    def _get_table(self, table_key):
        """Get a fresh DynamoDB table with automatic credential refresh"""
        table_name = settings.DYNAMODB_TABLES.get(table_key)
        for attempt in range(2):
            try:
                dynamodb = get_dynamodb_resource()
                return dynamodb.Table(table_name)
            except ClientError as e:
                if 'UnrecognizedClientException' in str(e) and attempt == 0:
                    logger.warning(f"AWS token expired. Refreshing before accessing table {table_name}.")
                    refresh_credentials()
                else:
                    raise

    
    def get_recent_readings(self, user_id, limit=100):
        if not user_id:
            log_aws_operation('DynamoDB', 'get_recent_readings', 'ERROR', 'Missing user_id')
            return {'success': False, 'readings': [], 'error': 'Missing user_id'}

        if not self.aws_enabled:
            
            mock_readings = [
                {
                    'reading_id': f'reading_{i}',
                    'user_id': user_id,
                    'device_id': f'device_{i % 3}',
                    'energy_type': 'electricity',
                    'value': 100 + (i * 5),
                    'unit': 'kWh',
                    'timestamp': get_current_timestamp() - (i * 3600)
                }
                for i in range(min(10, limit))
            ]
            log_aws_operation('Mock', 'get_recent_readings', 'SUCCESS', 'Using mock data')
            return {'success': True, 'readings': mock_readings}

        try:
            table = self._get_table('readings')
            response = table.query(
                IndexName='user_id-timestamp-index',
                KeyConditionExpression=Key('user_id').eq(str(user_id)),
                ScanIndexForward=False,
                Limit=limit
            )

            items = [sanitize_dynamodb_item(item) for item in response.get('Items', [])]
            log_aws_operation('DynamoDB', 'get_recent_readings', 'SUCCESS', f'user_id={user_id}, count={len(items)}')
            return {'success': True, 'readings': items}

        except ClientError as e:
            if 'UnrecognizedClientException' in str(e):
                refresh_credentials()
            log_aws_operation('DynamoDB', 'get_recent_readings', 'ERROR', str(e))
            return {'success': False, 'readings': [], 'error': str(e)}

    
    def get_user_alerts(self, user_id, limit=50):
        if not user_id:
            log_aws_operation('Dashboard', 'get_user_alerts', 'ERROR', 'Missing user_id')
            return {'success': False, 'alerts': [], 'alert_count': 0, 'error': 'Missing user_id'}

        if not self.aws_enabled:
            mock_alerts = [
                {
                    'alert_id': f'alert_{i}',
                    'user_id': user_id,
                    'message': f'Sample alert {i}',
                    'severity': 'warning',
                    'created_at': get_current_timestamp() - (i * 86400)
                }
                for i in range(3)
            ]
            log_aws_operation('Mock', 'get_user_alerts', 'SUCCESS', 'Using mock data')
            return {'success': True, 'alerts': mock_alerts, 'alert_count': len(mock_alerts)}

        try:
            table = self._get_table('alerts')
            response = table.query(
                IndexName='user_id-created_at-index',
                KeyConditionExpression=Key('user_id').eq(str(user_id)),
                ScanIndexForward=False,
                Limit=limit
            )

            items = [sanitize_dynamodb_item(item) for item in response.get('Items', [])]
            log_aws_operation('DynamoDB', 'get_user_alerts', 'SUCCESS', f'user_id={user_id}, count={len(items)}')
            return {'success': True, 'alerts': items, 'alert_count': len(items)}

        except ClientError as e:
            if 'UnrecognizedClientException' in str(e):
                refresh_credentials()
            log_aws_operation('DynamoDB', 'get_user_alerts', 'ERROR', str(e))
            return {'success': False, 'alerts': [], 'alert_count': 0, 'error': str(e)}

    
    def get_overall_statistics(self, user_id, start_time, end_time):
        if not self.aws_enabled:
            mock_summary = {
                'total_consumption': 5678.90,
                'average_consumption': 189.30,
                'reading_count': 30,
                'device_count': 3
            }
            log_aws_operation('Mock', 'get_overall_statistics', 'SUCCESS', 'Using mock data')
            return {'success': True, 'summary': mock_summary}

        try:
            table = self._get_table('readings')
            response = table.query(
                IndexName='user_id-timestamp-index',
                KeyConditionExpression=Key('user_id').eq(str(user_id)),
                ScanIndexForward=False
            )

            items = response.get('Items', [])
            while 'LastEvaluatedKey' in response:
                response = table.query(
                    IndexName='user_id-timestamp-index',
                    KeyConditionExpression=Key('user_id').eq(str(user_id)),
                    ExclusiveStartKey=response['LastEvaluatedKey']
                )
                items.extend(response.get('Items', []))

            filtered = [i for i in items if start_time <= float(i.get('timestamp', 0)) <= end_time]

            total = sum(float(i.get('value', 0)) for i in filtered)
            avg = total / len(filtered) if filtered else 0
            devices = {i.get('device_id') for i in filtered if i.get('device_id')}

            summary = {
                'total_consumption': total,
                'average_consumption': avg,
                'reading_count': len(filtered),
                'device_count': len(devices)
            }

            log_aws_operation('DynamoDB', 'get_overall_statistics', 'SUCCESS',
                              f'user_id={user_id}, readings={len(filtered)}')
            return {'success': True, 'summary': summary}

        except ClientError as e:
            if 'UnrecognizedClientException' in str(e):
                refresh_credentials()
            log_aws_operation('DynamoDB', 'get_overall_statistics', 'ERROR', str(e))
            return {'success': False, 'summary': {}, 'error': str(e)}

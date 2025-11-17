import json
from decimal import Decimal
from django.conf import settings
from botocore.exceptions import ClientError
from powerpulse_core.utils import generate_id, get_current_timestamp
from powerpulse_core.logger import log_aws_operation
from powerpulse_core.validators import validate_reading_value, validate_energy_type
from powerpulse_core.aws_config import get_iot_client, get_sns_client, get_dynamodb_resource


class IoTDataService:
    """Handles IoT data publishing via AWS IoT Core"""
    def __init__(self):
        try:
            self.iot_client = get_iot_client()
            self.endpoint = settings.IOT_ENDPOINT
            self.enabled = True
        except Exception as e:
            log_aws_operation('AWS', 'IoTDataService init', 'ERROR', str(e))
            self.enabled = False
            self.iot_client = None

    def publish_reading(self, device_id, energy_type, value, unit='kWh'):
        """Publish IoT reading message to topic"""
        if not self.enabled:
            return {'success': False, 'error': 'IoT not configured'}

        try:
            topic = f"{settings.IOT_TOPIC_PREFIX}{device_id}/{energy_type}"
            payload = {
                'device_id': device_id,
                'energy_type': energy_type,
                'value': value,
                'unit': unit,
                'timestamp': get_current_timestamp()
            }

            self.iot_client.publish(
                topic=topic,
                qos=1,
                payload=json.dumps(payload)
            )

            log_aws_operation('IoT', 'publish_reading', 'SUCCESS', device_id)
            return {'success': True, 'payload': payload}

        except ClientError as e:
            log_aws_operation('IoT', 'publish_reading', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}


class SNSNotificationService:
    """Handles SNS notifications for device readings"""
    def __init__(self):
        try:
            self.sns_client = get_sns_client()
            self.topic_arn = getattr(settings, 'SNS_TOPIC_ARN', None)
            self.enabled = bool(self.topic_arn)
        except Exception as e:
            log_aws_operation('AWS', 'SNSNotificationService init', 'ERROR', str(e))
            self.enabled = False
            self.sns_client = None

    def send_reading_notification(self, reading_data):
        """Send email notification via SNS when new reading is added"""
        if not self.enabled:
            log_aws_operation('Mock', 'send_reading_notification', 'SKIP', 'SNS not configured')
            return {'success': False, 'error': 'SNS not configured'}

        try:
            subject = f"New PowerPulse Reading for Device {reading_data.get('device_id')}"
            message = (
                f"📊 New Energy Reading Recorded\n\n"
                f"Device ID: {reading_data.get('device_id')}\n"
                f"Energy Type: {reading_data.get('energy_type')}\n"
                f"Value: {reading_data.get('value')} {reading_data.get('unit', 'kWh')}\n"
                f"Timestamp: {reading_data.get('timestamp')}\n\n"
                f"PowerPulse System Notification"
            )

            response = self.sns_client.publish(
                TopicArn=self.topic_arn,
                Subject=subject,
                Message=message
            )

            log_aws_operation('SNS', 'send_reading_notification', 'SUCCESS', reading_data.get('reading_id'))
            return {'success': True, 'message_id': response['MessageId']}

        except ClientError as e:
            log_aws_operation('SNS', 'send_reading_notification', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}


class ReadingService:
    """Handles reading storage and notification"""
    def __init__(self):
        self.aws_enabled = getattr(settings, 'AWS_ENABLED', False)
        if self.aws_enabled:
            try:
                self.dynamodb = get_dynamodb_resource()
                self.table = self.dynamodb.Table(settings.DYNAMODB_TABLES['readings'])
            except Exception as e:
                log_aws_operation('AWS', 'ReadingService init', 'ERROR', str(e))
                self.aws_enabled = False
                self.table = None
        else:
            self.dynamodb = None
            self.table = None

        # Initialize SNS notification service
        self.sns_service = SNSNotificationService()

    def store_reading(self, device_id, energy_type, value, unit='kWh'):
        """Store a new reading in DynamoDB and send SNS email"""
        if not validate_reading_value(value) or not validate_energy_type(energy_type):
            return {'success': False, 'error': 'Invalid reading data'}

        reading_id = generate_id('reading_')
        timestamp = get_current_timestamp()

        # Convert value to Decimal for DynamoDB
        decimal_value = Decimal(str(value))

        item = {
            'reading_id': reading_id,
            'device_id': device_id,
            'energy_type': energy_type,
            'value': decimal_value,
            'unit': unit,
            'timestamp': timestamp,
            'created_at': timestamp
        }

        # Store in DynamoDB if available
        if not self.aws_enabled or not self.table:
            log_aws_operation('Mock', 'store_reading', 'SUCCESS', f'{reading_id} (mock only)')
            return {'success': True, 'reading': item, 'warning': 'AWS unavailable'}

        try:
            self.table.put_item(Item=item)
            log_aws_operation('DynamoDB', 'store_reading', 'SUCCESS', reading_id)

            # After storing, send SNS notification email
            self.sns_service.send_reading_notification(item)

            return {'success': True, 'reading': item}

        except ClientError as e:
            log_aws_operation('DynamoDB', 'store_reading', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}

    def get_readings_by_device(self, device_id, start_time, end_time, limit=1000):
        """Retrieve readings for a specific device"""
        if not self.aws_enabled or not self.table:
            log_aws_operation('Mock', 'get_readings_by_device', 'ERROR', 'AWS unavailable')
            return {'success': False, 'readings': [], 'error': 'AWS not configured'}

        try:
            response = self.table.query(
                IndexName='device_id-timestamp-index',
                KeyConditionExpression='device_id = :device_id AND #ts BETWEEN :start AND :end',
                ExpressionAttributeNames={'#ts': 'timestamp'},
                ExpressionAttributeValues={
                    ':device_id': device_id,
                    ':start': start_time,
                    ':end': end_time
                },
                Limit=limit
            )

            items = response.get('Items', [])
            log_aws_operation('DynamoDB', 'get_readings_by_device', 'SUCCESS', device_id)
            return {'success': True, 'readings': items}

        except ClientError as e:
            log_aws_operation('DynamoDB', 'get_readings_by_device', 'ERROR', str(e))
            return {'success': False, 'error': str(e), 'readings': []}

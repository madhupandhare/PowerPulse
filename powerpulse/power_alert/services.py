import json
from django.conf import settings
from botocore.exceptions import ClientError
from powerpulse_core.utils import generate_id, get_current_timestamp
from powerpulse_core.logger import log_aws_operation
from powerpulse_core.aws_config import get_sns_client, get_sqs_client, get_dynamodb_resource
from power_alert.notification_service import SNSNotificationService, SQSNotificationService
from boto3.dynamodb.conditions import Key

class SNSAlertService:
    def __init__(self):
        self.sns_client = get_sns_client()
        self.topic_arn = settings.SNS_TOPIC_ARN
    
    def send_alert(self, subject, message, attributes=None):
        try:
            params = {
                'TopicArn': self.topic_arn,
                'Subject': subject,
                'Message': message
            }
            
            if attributes:
                params['MessageAttributes'] = attributes
            
            response = self.sns_client.publish(**params)
            log_aws_operation('SNS', 'send_alert', 'SUCCESS', subject)
            return {'success': True, 'message_id': response['MessageId']}
        except ClientError as e:
            log_aws_operation('SNS', 'send_alert', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}

class SQSAlertService:
    def __init__(self):
        self.sqs_client = get_sqs_client()
        self.queue_url = settings.SQS_QUEUE_URL
    
    def queue_alert(self, alert_data):
        try:
            response = self.sqs_client.send_message(
                QueueUrl=self.queue_url,
                MessageBody=json.dumps(alert_data),
                MessageAttributes={
                    'alert_type': {
                        'StringValue': alert_data.get('type', 'threshold'),
                        'DataType': 'String'
                    }
                }
            )
            
            log_aws_operation('SQS', 'queue_alert', 'SUCCESS', alert_data.get('alert_id'))
            return {'success': True, 'message_id': response['MessageId']}
        except ClientError as e:
            log_aws_operation('SQS', 'queue_alert', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def receive_alerts(self, max_messages=10):
        try:
            response = self.sqs_client.receive_message(
                QueueUrl=self.queue_url,
                MaxNumberOfMessages=max_messages,
                WaitTimeSeconds=5
            )
            
            messages = response.get('Messages', [])
            log_aws_operation('SQS', 'receive_alerts', 'SUCCESS', f'{len(messages)} messages')
            return {'success': True, 'messages': messages}
        except ClientError as e:
            log_aws_operation('SQS', 'receive_alerts', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def delete_alert(self, receipt_handle):
        try:
            self.sqs_client.delete_message(
                QueueUrl=self.queue_url,
                ReceiptHandle=receipt_handle
            )
            log_aws_operation('SQS', 'delete_alert', 'SUCCESS', '')
            return {'success': True}
        except ClientError as e:
            log_aws_operation('SQS', 'delete_alert', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}

class AlertDynamoDBService:
    def __init__(self):
        try:
            self.dynamodb = get_dynamodb_resource()
            self.table = self.dynamodb.Table(settings.DYNAMODB_TABLES['alerts'])
            self.aws_enabled = True
        except Exception as e:
            log_aws_operation('AWS', 'AlertDynamoDBService init', 'ERROR', str(e))
            self.aws_enabled = False
            self.dynamodb = None
            self.table = None
        
        # Initialize notification services
        self.sns_service = SNSNotificationService()
        self.sqs_service = SQSNotificationService()

    def create_alert(self, user_id, alert_type, message, severity='medium', metadata=None,
                     send_notification=True, user_preferences=None):
       
        # Validate user_id
        if not user_id:
            log_aws_operation('DynamoDB', 'create_alert', 'ERROR', 'Missing or invalid user_id')
            return {'success': False, 'error': 'Missing or invalid user_id'}

        user_id = str(user_id)  

        alert_id = generate_id('alert_')
        timestamp = get_current_timestamp()
        
        item = {
            'alert_id': alert_id,
            'user_id': user_id,
            'type': alert_type,
            'message': message,
            'severity': severity,
            'status': 'unread',
            'created_at': timestamp,
            'metadata': metadata or {},
            'notification_sent': False
        }

        # If AWS is not available, return success with warning
        if not self.aws_enabled or not self.table:
            log_aws_operation('Mock', 'create_alert', 'SUCCESS', f'{alert_id} (not stored - AWS unavailable)')
            return {
                'success': True,
                'alert': item,
                'warning': 'AWS unavailable - alert not persisted to database'
            }

        try:
            # Save alert to DynamoDB
            self.table.put_item(Item=item)
            log_aws_operation('DynamoDB', 'create_alert', 'SUCCESS', alert_id)

            # Send notifications if requested
            notification_results = {}
            if send_notification:
                sqs_result = self.sqs_service.queue_alert(item)
                notification_results['sqs'] = sqs_result

                # Send immediate SNS notification for high/critical alerts
                if severity in ['high', 'critical']:
                    sns_result = self.sns_service.send_alert_notification(item, user_preferences)
                    notification_results['sns'] = sns_result

                    # Update alert notification status
                    if sns_result.get('success'):
                        self.table.update_item(
                            Key={'alert_id': alert_id},
                            UpdateExpression='SET notification_sent = :val',
                            ExpressionAttributeValues={':val': True}
                        )

            return {
                'success': True,
                'alert': item,
                'notifications': notification_results
            }

        except ClientError as e:
            log_aws_operation('DynamoDB', 'create_alert', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}

    def get_user_alerts(self, user_id, limit=50):
        
        # Validate user_id
        if not user_id:
            log_aws_operation('DynamoDB', 'get_user_alerts', 'ERROR', 'Missing or invalid user_id')
            return {'success': False, 'alerts': [], 'error': 'Missing or invalid user_id'}

        if not self.aws_enabled or not self.table:
            log_aws_operation('Mock', 'get_user_alerts', 'ERROR', 'AWS unavailable')
            return {'success': False, 'alerts': [], 'error': 'AWS not configured', 'warning': 'AWS unavailable - no data to display'}

        try:
            response = self.table.query(
                IndexName='user_id-created_at-index',
                KeyConditionExpression=Key('user_id').eq(str(user_id)),
                ScanIndexForward=False,
                Limit=limit
            )
            items = response.get('Items', [])
            log_aws_operation('DynamoDB', 'get_user_alerts', 'SUCCESS', user_id)
            return {'success': True, 'alerts': items}

        except ClientError as e:
            log_aws_operation('DynamoDB', 'get_user_alerts', 'ERROR', str(e))
            return {'success': False, 'error': str(e), 'alerts': []}
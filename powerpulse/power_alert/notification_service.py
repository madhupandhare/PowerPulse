import json
from django.conf import settings
from botocore.exceptions import ClientError
from powerpulse_core.utils import generate_id, get_current_timestamp
from powerpulse_core.logger import log_aws_operation
from powerpulse_core.aws_config import get_sns_client, get_sqs_client


class SNSNotificationService:
    
    def __init__(self):
        try:
            self.sns_client = get_sns_client()
            self.topic_arn = settings.SNS_TOPIC_ARN
            self.aws_enabled = bool(self.topic_arn)
        except Exception as e:
            log_aws_operation('AWS', 'SNSNotificationService init', 'ERROR', str(e))
            self.aws_enabled = False
            self.sns_client = None
    
    def send_alert_notification(self, alert_data, user_preferences=None):
    
        if not self.aws_enabled:
            log_aws_operation('Mock', 'send_alert_notification', 'SUCCESS', 'AWS unavailable')
            return {'success': False, 'error': 'SNS not configured'}
        
        try:
            # Build notification message
            subject = self._format_subject(alert_data)
            message = self._format_message(alert_data)
            
            # Prepare message attributes
            message_attributes = {
                'alert_id': {
                    'DataType': 'String',
                    'StringValue': alert_data.get('alert_id', 'unknown')
                },
                'alert_type': {
                    'DataType': 'String',
                    'StringValue': alert_data.get('type', 'general')
                },
                'severity': {
                    'DataType': 'String',
                    'StringValue': alert_data.get('severity', 'medium')
                }
            }
            
            if user_preferences:
                if user_preferences.get('email'):
                    message_attributes['email'] = {
                        'DataType': 'String',
                        'StringValue': user_preferences['email']
                    }
                if user_preferences.get('phone'):
                    message_attributes['phone'] = {
                        'DataType': 'String',
                        'StringValue': user_preferences['phone']
                    }
            
            # Publish to SNS topic
            response = self.sns_client.publish(
                TopicArn=self.topic_arn,
                Subject=subject,
                Message=message,
                MessageAttributes=message_attributes
            )
            
            log_aws_operation('SNS', 'send_alert_notification', 'SUCCESS', alert_data.get('alert_id'))
            return {
                'success': True,
                'message_id': response['MessageId'],
                'subject': subject
            }
            
        except ClientError as e:
            log_aws_operation('SNS', 'send_alert_notification', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def send_email(self, email, subject, message):
    
        if not self.aws_enabled:
            return {'success': False, 'error': 'SNS not configured'}
        
        try:
            
            response = self.sns_client.publish(
                TopicArn=self.topic_arn,
                Subject=subject,
                Message=message,
                MessageAttributes={
                    'email': {
                        'DataType': 'String',
                        'StringValue': email
                    }
                }
            )
            
            log_aws_operation('SNS', 'send_email', 'SUCCESS', email)
            return {'success': True, 'message_id': response['MessageId']}
            
        except ClientError as e:
            log_aws_operation('SNS', 'send_email', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def send_sms(self, phone_number, message):
      
        if not self.aws_enabled:
            return {'success': False, 'error': 'SNS not configured'}
        
        try:
            response = self.sns_client.publish(
                PhoneNumber=phone_number,
                Message=message
            )
            
            log_aws_operation('SNS', 'send_sms', 'SUCCESS', phone_number)
            return {'success': True, 'message_id': response['MessageId']}
            
        except ClientError as e:
            log_aws_operation('SNS', 'send_sms', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def subscribe_user(self, email=None, phone=None):

        if not self.aws_enabled:
            return {'success': False, 'error': 'SNS not configured'}
        
        subscriptions = {}
        
        try:
            if email:
                email_sub = self.sns_client.subscribe(
                    TopicArn=self.topic_arn,
                    Protocol='email',
                    Endpoint=email
                )
                subscriptions['email'] = email_sub['SubscriptionArn']
                log_aws_operation('SNS', 'subscribe_email', 'SUCCESS', email)
            
            if phone:
                sms_sub = self.sns_client.subscribe(
                    TopicArn=self.topic_arn,
                    Protocol='sms',
                    Endpoint=phone
                )
                subscriptions['sms'] = sms_sub['SubscriptionArn']
                log_aws_operation('SNS', 'subscribe_sms', 'SUCCESS', phone)
            
            return {'success': True, 'subscriptions': subscriptions}
            
        except ClientError as e:
            log_aws_operation('SNS', 'subscribe_user', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def unsubscribe_user(self, subscription_arn):
    
        if not self.aws_enabled:
            return {'success': False, 'error': 'SNS not configured'}
        
        try:
            self.sns_client.unsubscribe(SubscriptionArn=subscription_arn)
            log_aws_operation('SNS', 'unsubscribe_user', 'SUCCESS', subscription_arn)
            return {'success': True}
            
        except ClientError as e:
            log_aws_operation('SNS', 'unsubscribe_user', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def _format_subject(self, alert_data):
        
        severity = alert_data.get('severity', 'medium').upper()
        alert_type = alert_data.get('type', 'Alert').replace('_', ' ').title()
        return f"[{severity}] PowerPulse {alert_type}"
    
    def _format_message(self, alert_data):
        #Format notification message body
        lines = [
            "PowerPulse Alert Notification",
            "=" * 40,
            f"Type: {alert_data.get('type', 'N/A')}",
            f"Severity: {alert_data.get('severity', 'N/A')}",
            f"Message: {alert_data.get('message', 'N/A')}",
            "",
            f"Alert ID: {alert_data.get('alert_id', 'N/A')}",
            f"Timestamp: {alert_data.get('created_at', 'N/A')}",
        ]
        
        if alert_data.get('metadata'):
            lines.append("")
            lines.append("Additional Details:")
            for key, value in alert_data.get('metadata', {}).items():
                lines.append(f"  {key}: {value}")
        
        return "\n".join(lines)


class SQSNotificationService:
    
    
    def __init__(self):
        try:
            self.sqs_client = get_sqs_client()
            self.queue_url = settings.SQS_QUEUE_URL
            self.aws_enabled = bool(self.queue_url)
        except Exception as e:
            log_aws_operation('AWS', 'SQSNotificationService init', 'ERROR', str(e))
            self.aws_enabled = False
            self.sqs_client = None
    
    def queue_alert(self, alert_data, delay_seconds=0):
    
        if not self.aws_enabled:
            log_aws_operation('Mock', 'queue_alert', 'SUCCESS', 'AWS unavailable')
            return {'success': False, 'error': 'SQS not configured'}
        
        try:
            # Prepare message body
            message_body = json.dumps(alert_data)
            
            # Prepare message attributes
            message_attributes = {
                'alert_id': {
                    'DataType': 'String',
                    'StringValue': alert_data.get('alert_id', 'unknown')
                },
                'alert_type': {
                    'DataType': 'String',
                    'StringValue': alert_data.get('type', 'general')
                },
                'severity': {
                    'DataType': 'String',
                    'StringValue': alert_data.get('severity', 'medium')
                },
                'user_id': {
                    'DataType': 'String',
                    'StringValue': alert_data.get('user_id', 'unknown')
                }
            }
            
            # Send message to queue
            response = self.sqs_client.send_message(
                QueueUrl=self.queue_url,
                MessageBody=message_body,
                MessageAttributes=message_attributes,
                DelaySeconds=delay_seconds
            )
            
            log_aws_operation('SQS', 'queue_alert', 'SUCCESS', alert_data.get('alert_id'))
            return {
                'success': True,
                'message_id': response['MessageId'],
                'queue_url': self.queue_url
            }
            
        except ClientError as e:
            log_aws_operation('SQS', 'queue_alert', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def receive_alerts(self, max_messages=10, wait_time=0):
    
        if not self.aws_enabled:
            return {'success': False, 'messages': [], 'error': 'SQS not configured'}
        
        try:
            response = self.sqs_client.receive_message(
                QueueUrl=self.queue_url,
                MaxNumberOfMessages=min(max_messages, 10),
                WaitTimeSeconds=wait_time,
                MessageAttributeNames=['All']
            )
            
            messages = response.get('Messages', [])
            log_aws_operation('SQS', 'receive_alerts', 'SUCCESS', f'{len(messages)} messages')
            return {'success': True, 'messages': messages}
            
        except ClientError as e:
            log_aws_operation('SQS', 'receive_alerts', 'ERROR', str(e))
            return {'success': False, 'error': str(e), 'messages': []}
    
    def delete_message(self, receipt_handle):
        
        if not self.aws_enabled:
            return {'success': False, 'error': 'SQS not configured'}
        
        try:
            self.sqs_client.delete_message(
                QueueUrl=self.queue_url,
                ReceiptHandle=receipt_handle
            )
            
            log_aws_operation('SQS', 'delete_message', 'SUCCESS', '')
            return {'success': True}
            
        except ClientError as e:
            log_aws_operation('SQS', 'delete_message', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def purge_queue(self):
        
        if not self.aws_enabled:
            return {'success': False, 'error': 'SQS not configured'}
        
        try:
            self.sqs_client.purge_queue(QueueUrl=self.queue_url)
            log_aws_operation('SQS', 'purge_queue', 'SUCCESS', 'All messages deleted')
            return {'success': True}
            
        except ClientError as e:
            log_aws_operation('SQS', 'purge_queue', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def get_queue_attributes(self):
        
        if not self.aws_enabled:
            return {'success': False, 'error': 'SQS not configured'}
        
        try:
            response = self.sqs_client.get_queue_attributes(
                QueueUrl=self.queue_url,
                AttributeNames=['All']
            )
            
            attributes = response.get('Attributes', {})
            log_aws_operation('SQS', 'get_queue_attributes', 'SUCCESS', '')
            return {'success': True, 'attributes': attributes}
            
        except ClientError as e:
            log_aws_operation('SQS', 'get_queue_attributes', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}

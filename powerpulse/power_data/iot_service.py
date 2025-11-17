"""
AWS IoT Core Service
Handles real-time device data streaming, MQTT messaging, and IoT device management
"""
import json
import time
from django.conf import settings
from botocore.exceptions import ClientError
from powerpulse_core.utils import generate_id, get_current_timestamp
from powerpulse_core.logger import log_aws_operation
from powerpulse_core.aws_config import get_boto3_session


class IoTCoreService:
    """
    Manages AWS IoT Core integration for real-time device communication
    Supports MQTT messaging, device shadows, and telemetry streaming
    """
    
    def __init__(self):
        try:
            # Get IoT clients using centralized credential management
            session = get_boto3_session()
            self.iot_client = session.client('iot')
            self.iot_data_client = session.client('iot-data')
            self.iot_endpoint = settings.IOT_ENDPOINT
            self.aws_enabled = bool(self.iot_endpoint)
        except Exception as e:
            log_aws_operation('AWS', 'IoTCoreService init', 'ERROR', str(e))
            self.aws_enabled = False
            self.iot_client = None
            self.iot_data_client = None
            self.iot_endpoint = None
    
    def publish_reading(self, device_id, reading_data):
        """
        Publish device reading to IoT Core topic
        
        Args:
            device_id: Device identifier
            reading_data: Dict containing reading data (energy, power, voltage, etc.)
        
        Returns:
            dict: Success status
        """
        if not self.aws_enabled:
            log_aws_operation('Mock', 'publish_reading', 'SUCCESS', 'IoT Core unavailable')
            return {'success': False, 'error': 'IoT Core not configured'}
        
        try:
            topic = f"{settings.IOT_TOPIC_PREFIX}{device_id}/readings"
            
            # Enhance reading data with metadata
            message = {
                'device_id': device_id,
                'timestamp': reading_data.get('timestamp', get_current_timestamp()),
                'reading_id': reading_data.get('reading_id', generate_id('reading_')),
                'data': reading_data
            }
            
            # Publish to IoT topic
            self.iot_data_client.publish(
                topic=topic,
                qos=1,  # At least once delivery
                payload=json.dumps(message)
            )
            
            log_aws_operation('IoT', 'publish_reading', 'SUCCESS', f'{device_id} -> {topic}')
            return {
                'success': True,
                'topic': topic,
                'message_id': message['reading_id']
            }
            
        except ClientError as e:
            log_aws_operation('IoT', 'publish_reading', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def publish_alert(self, device_id, alert_data):
        """
        Publish alert to IoT Core alert topic
        
        Args:
            device_id: Device identifier
            alert_data: Alert information
        
        Returns:
            dict: Success status
        """
        if not self.aws_enabled:
            return {'success': False, 'error': 'IoT Core not configured'}
        
        try:
            topic = f"{settings.IOT_TOPIC_PREFIX}{device_id}/alerts"
            
            message = {
                'device_id': device_id,
                'timestamp': get_current_timestamp(),
                'alert_id': alert_data.get('alert_id', generate_id('alert_')),
                'alert': alert_data
            }
            
            self.iot_data_client.publish(
                topic=topic,
                qos=1,
                payload=json.dumps(message)
            )
            
            log_aws_operation('IoT', 'publish_alert', 'SUCCESS', f'{device_id} -> {topic}')
            return {'success': True, 'topic': topic}
            
        except ClientError as e:
            log_aws_operation('IoT', 'publish_alert', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def update_device_shadow(self, device_id, state):
        """
        Update device shadow (digital twin)
        
        Args:
            device_id: Device identifier (thing name)
            state: Desired or reported state dict
        
        Returns:
            dict: Success status with shadow version
        """
        if not self.aws_enabled:
            return {'success': False, 'error': 'IoT Core not configured'}
        
        try:
            shadow_update = {
                'state': {
                    'reported': state
                }
            }
            
            response = self.iot_data_client.update_thing_shadow(
                thingName=device_id,
                payload=json.dumps(shadow_update)
            )
            
            result = json.loads(response['payload'].read())
            
            log_aws_operation('IoT', 'update_device_shadow', 'SUCCESS', device_id)
            return {
                'success': True,
                'version': result.get('version'),
                'timestamp': result.get('timestamp')
            }
            
        except ClientError as e:
            log_aws_operation('IoT', 'update_device_shadow', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def get_device_shadow(self, device_id):
        """
        Get current device shadow state
        
        Args:
            device_id: Device identifier (thing name)
        
        Returns:
            dict: Device shadow state
        """
        if not self.aws_enabled:
            return {'success': False, 'error': 'IoT Core not configured'}
        
        try:
            response = self.iot_data_client.get_thing_shadow(thingName=device_id)
            shadow = json.loads(response['payload'].read())
            
            log_aws_operation('IoT', 'get_device_shadow', 'SUCCESS', device_id)
            return {
                'success': True,
                'shadow': shadow
            }
            
        except ClientError as e:
            log_aws_operation('IoT', 'get_device_shadow', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def delete_device_shadow(self, device_id):
        """
        Delete device shadow
        
        Args:
            device_id: Device identifier
        
        Returns:
            dict: Success status
        """
        if not self.aws_enabled:
            return {'success': False, 'error': 'IoT Core not configured'}
        
        try:
            self.iot_data_client.delete_thing_shadow(thingName=device_id)
            log_aws_operation('IoT', 'delete_device_shadow', 'SUCCESS', device_id)
            return {'success': True}
            
        except ClientError as e:
            log_aws_operation('IoT', 'delete_device_shadow', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def create_iot_thing(self, device_id, attributes=None):
        """
        Create IoT Thing for a device
        
        Args:
            device_id: Device identifier
            attributes: Device attributes dict
        
        Returns:
            dict: Thing details
        """
        if not self.aws_enabled:
            return {'success': False, 'error': 'IoT Core not configured'}
        
        try:
            params = {'thingName': device_id}
            if attributes:
                params['attributePayload'] = {'attributes': attributes}
            
            response = self.iot_client.create_thing(**params)
            
            log_aws_operation('IoT', 'create_iot_thing', 'SUCCESS', device_id)
            return {
                'success': True,
                'thing_name': response['thingName'],
                'thing_arn': response['thingArn']
            }
            
        except self.iot_client.exceptions.ResourceAlreadyExistsException:
            log_aws_operation('IoT', 'create_iot_thing', 'INFO', f'{device_id} already exists')
            return {'success': True, 'message': 'Thing already exists'}
            
        except ClientError as e:
            log_aws_operation('IoT', 'create_iot_thing', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def delete_iot_thing(self, device_id):
        """
        Delete IoT Thing
        
        Args:
            device_id: Device identifier
        
        Returns:
            dict: Success status
        """
        if not self.aws_enabled:
            return {'success': False, 'error': 'IoT Core not configured'}
        
        try:
            self.iot_client.delete_thing(thingName=device_id)
            log_aws_operation('IoT', 'delete_iot_thing', 'SUCCESS', device_id)
            return {'success': True}
            
        except ClientError as e:
            log_aws_operation('IoT', 'delete_iot_thing', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def list_iot_things(self, max_results=100):
        """
        List all IoT Things
        
        Args:
            max_results: Maximum number of things to return
        
        Returns:
            dict: List of things
        """
        if not self.aws_enabled:
            return {'success': False, 'error': 'IoT Core not configured'}
        
        try:
            response = self.iot_client.list_things(maxResults=max_results)
            things = response.get('things', [])
            
            log_aws_operation('IoT', 'list_iot_things', 'SUCCESS', f'{len(things)} things')
            return {
                'success': True,
                'things': things
            }
            
        except ClientError as e:
            log_aws_operation('IoT', 'list_iot_things', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def subscribe_to_topic(self, topic_filter, callback):
        """
        Subscribe to IoT topic for real-time updates (for backend processing)
        Note: This requires MQTT client library for full implementation
        
        Args:
            topic_filter: Topic pattern to subscribe to
            callback: Function to call when message received
        
        Returns:
            dict: Subscription details
        """
        # This is a placeholder - full MQTT subscription requires AWSIoTPythonSDK
        # For web interface, use WebSocket connection from frontend
        return {
            'success': False,
            'message': 'Use WebSocket connection from frontend for subscriptions'
        }
    
    def get_mqtt_credentials(self, device_id):
        """
        Generate temporary credentials for MQTT connection
        For frontend WebSocket connections
        
        Args:
            device_id: Device identifier
        
        Returns:
            dict: Connection details
        """
        if not self.aws_enabled:
            return {'success': False, 'error': 'IoT Core not configured'}
        
        return {
            'success': True,
            'endpoint': self.iot_endpoint,
            'device_id': device_id,
            'topics': {
                'publish': f"{settings.IOT_TOPIC_PREFIX}{device_id}/readings",
                'subscribe': f"{settings.IOT_TOPIC_PREFIX}{device_id}/#",
                'alerts': f"{settings.IOT_TOPIC_PREFIX}alerts/{device_id}"
            }
        }


class IoTRulesService:
    """
    Manage IoT Rules for automated data processing
    """
    
    def __init__(self):
        try:
            # Use centralized credential management
            session = get_boto3_session()
            self.iot_client = session.client('iot')
            self.aws_enabled = True
        except Exception as e:
            log_aws_operation('AWS', 'IoTRulesService init', 'ERROR', str(e))
            self.aws_enabled = False
            self.iot_client = None
    
    def create_alert_rule(self, device_id, threshold, metric='power'):
        """
        Create IoT rule to trigger alerts based on threshold
        
        Args:
            device_id: Device identifier
            threshold: Threshold value
            metric: Metric to monitor (power, energy, voltage)
        
        Returns:
            dict: Rule details
        """
        if not self.aws_enabled:
            return {'success': False, 'error': 'IoT not configured'}
        
        try:
            rule_name = f"PowerPulse_{device_id}_{metric}_Alert"
            
            # SQL query to filter messages
            sql = f"""
                SELECT * FROM '{settings.IOT_TOPIC_PREFIX}{device_id}/readings'
                WHERE data.{metric} > {threshold}
            """
            
            # Action to invoke Lambda or SNS
            actions = [{
                'sns': {
                    'targetArn': settings.SNS_TOPIC_ARN,
                    'roleArn': settings.IOT_ROLE_ARN,
                    'messageFormat': 'JSON'
                }
            }]
            
            self.iot_client.create_topic_rule(
                ruleName=rule_name,
                topicRulePayload={
                    'sql': sql,
                    'actions': actions,
                    'ruleDisabled': False,
                    'description': f'Alert when {metric} exceeds {threshold} for {device_id}'
                }
            )
            
            log_aws_operation('IoT', 'create_alert_rule', 'SUCCESS', rule_name)
            return {
                'success': True,
                'rule_name': rule_name
            }
            
        except ClientError as e:
            log_aws_operation('IoT', 'create_alert_rule', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def delete_rule(self, rule_name):
        """
        Delete IoT rule
        
        Args:
            rule_name: Rule identifier
        
        Returns:
            dict: Success status
        """
        if not self.aws_enabled:
            return {'success': False, 'error': 'IoT not configured'}
        
        try:
            self.iot_client.delete_topic_rule(ruleName=rule_name)
            log_aws_operation('IoT', 'delete_rule', 'SUCCESS', rule_name)
            return {'success': True}
            
        except ClientError as e:
            log_aws_operation('IoT', 'delete_rule', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def list_rules(self):
        """
        List all IoT rules
        
        Returns:
            dict: List of rules
        """
        if not self.aws_enabled:
            return {'success': False, 'error': 'IoT not configured'}
        
        try:
            response = self.iot_client.list_topic_rules(maxResults=100)
            rules = response.get('rules', [])
            
            log_aws_operation('IoT', 'list_rules', 'SUCCESS', f'{len(rules)} rules')
            return {
                'success': True,
                'rules': rules
            }
            
        except ClientError as e:
            log_aws_operation('IoT', 'list_rules', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}

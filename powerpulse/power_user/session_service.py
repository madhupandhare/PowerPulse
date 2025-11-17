"""
User Session Tracking Service
Logs user login/logout events and session activity to PowerPulseSession DynamoDB table
"""
import json
from django.conf import settings
from botocore.exceptions import ClientError
from powerpulse_core.utils import generate_id, get_current_timestamp
from powerpulse_core.logger import log_aws_operation
from powerpulse_core.aws_config import get_dynamodb_resource


class SessionService:
    """
    Manages user session tracking in DynamoDB
    Tracks: login, logout, session duration, device info, location
    """
    
    def __init__(self):
        try:
            self.dynamodb = get_dynamodb_resource()
            self.table = self.dynamodb.Table(settings.DYNAMODB_TABLES['sessions'])
            self.aws_enabled = True
        except Exception as e:
            log_aws_operation('AWS', 'SessionService init', 'ERROR', str(e))
            self.aws_enabled = False
            self.dynamodb = None
            self.table = None
    
    def create_session(self, user_id, username, device_info=None, ip_address=None):
        """
        Create a new session entry when user logs in
        
        Args:
            user_id: User's unique ID
            username: User's username
            device_info: Browser/device details
            ip_address: User's IP address
        
        Returns:
            dict: Session data with session_id
        """
        session_id = generate_id('session_')
        timestamp = get_current_timestamp()
        
        session_data = {
            'session_id': session_id,
            'user_id': user_id,
            'username': username,
            'login_time': timestamp,
            'last_activity': timestamp,
            'status': 'active',
            'device_info': device_info or {},
            'ip_address': ip_address or 'unknown',
            'logout_time': None,
            'duration_seconds': 0
        }
        
        if not self.aws_enabled or not self.table:
            log_aws_operation('Mock', 'create_session', 'SUCCESS', f'{session_id} (not stored - AWS unavailable)')
            return {
                'success': True,
                'session': session_data,
                'warning': 'AWS unavailable - session not persisted'
            }
        
        try:
            self.table.put_item(Item=session_data)
            log_aws_operation('DynamoDB', 'create_session', 'SUCCESS', session_id)
            return {'success': True, 'session': session_data}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'create_session', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def update_session_activity(self, session_id):
        """
        Update last activity timestamp for a session
        
        Args:
            session_id: Session ID to update
        
        Returns:
            dict: Success status
        """
        if not self.aws_enabled or not self.table:
            return {'success': False, 'error': 'AWS not available'}
        
        try:
            timestamp = get_current_timestamp()
            
            self.table.update_item(
                Key={'session_id': session_id},
                UpdateExpression='SET last_activity = :timestamp',
                ExpressionAttributeValues={':timestamp': timestamp}
            )
            
            log_aws_operation('DynamoDB', 'update_session_activity', 'SUCCESS', session_id)
            return {'success': True}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'update_session_activity', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def end_session(self, session_id):
        """
        Mark session as ended when user logs out
        
        Args:
            session_id: Session ID to end
        
        Returns:
            dict: Success status with session data
        """
        if not self.aws_enabled or not self.table:
            return {'success': False, 'error': 'AWS not available'}
        
        try:
            timestamp = get_current_timestamp()
            
            # First get the session to calculate duration
            response = self.table.get_item(Key={'session_id': session_id})
            
            if 'Item' not in response:
                return {'success': False, 'error': 'Session not found'}
            
            session = response['Item']
            login_time = session.get('login_time', timestamp)
            duration = timestamp - login_time
            
            # Update session with logout info
            self.table.update_item(
                Key={'session_id': session_id},
                UpdateExpression='SET logout_time = :logout, #status = :status, duration_seconds = :duration',
                ExpressionAttributeNames={'#status': 'status'},
                ExpressionAttributeValues={
                    ':logout': timestamp,
                    ':status': 'ended',
                    ':duration': duration
                }
            )
            
            log_aws_operation('DynamoDB', 'end_session', 'SUCCESS', session_id)
            return {
                'success': True,
                'session_id': session_id,
                'duration_seconds': duration
            }
        except ClientError as e:
            log_aws_operation('DynamoDB', 'end_session', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def get_user_sessions(self, user_id, limit=50, active_only=False):
        """
        Get session history for a user
        
        Args:
            user_id: User's unique ID
            limit: Maximum number of sessions to return
            active_only: If True, only return active sessions
        
        Returns:
            dict: List of sessions
        """
        if not self.aws_enabled or not self.table:
            return {'success': False, 'sessions': [], 'error': 'AWS not available'}
        
        try:
            # Query using GSI on user_id
            query_params = {
                'IndexName': 'user_id-login_time-index',
                'KeyConditionExpression': 'user_id = :user_id',
                'ExpressionAttributeValues': {':user_id': user_id},
                'ScanIndexForward': False,  # Most recent first
                'Limit': limit
            }
            
            if active_only:
                query_params['FilterExpression'] = '#status = :active'
                query_params['ExpressionAttributeNames'] = {'#status': 'status'}
                query_params['ExpressionAttributeValues'][':active'] = 'active'
            
            response = self.table.query(**query_params)
            sessions = response.get('Items', [])
            
            log_aws_operation('DynamoDB', 'get_user_sessions', 'SUCCESS', f'{len(sessions)} sessions')
            return {'success': True, 'sessions': sessions}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'get_user_sessions', 'ERROR', str(e))
            return {'success': False, 'error': str(e), 'sessions': []}
    
    def get_active_sessions(self, user_id=None):
        """
        Get all active sessions, optionally filtered by user
        
        Args:
            user_id: Optional user ID to filter by
        
        Returns:
            dict: List of active sessions
        """
        if not self.aws_enabled or not self.table:
            return {'success': False, 'sessions': [], 'error': 'AWS not available'}
        
        try:
            if user_id:
                # Query for specific user's active sessions
                response = self.table.query(
                    IndexName='user_id-login_time-index',
                    KeyConditionExpression='user_id = :user_id',
                    FilterExpression='#status = :active',
                    ExpressionAttributeNames={'#status': 'status'},
                    ExpressionAttributeValues={
                        ':user_id': user_id,
                        ':active': 'active'
                    }
                )
            else:
                # Scan for all active sessions (expensive - use sparingly)
                response = self.table.scan(
                    FilterExpression='#status = :active',
                    ExpressionAttributeNames={'#status': 'status'},
                    ExpressionAttributeValues={':active': 'active'}
                )
            
            sessions = response.get('Items', [])
            log_aws_operation('DynamoDB', 'get_active_sessions', 'SUCCESS', f'{len(sessions)} active sessions')
            return {'success': True, 'sessions': sessions}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'get_active_sessions', 'ERROR', str(e))
            return {'success': False, 'error': str(e), 'sessions': []}
    
    def cleanup_stale_sessions(self, max_age_seconds=86400):
        """
        Mark sessions as ended if they have no activity for max_age_seconds
        
        Args:
            max_age_seconds: Maximum session age in seconds (default 24 hours)
        
        Returns:
            dict: Number of sessions cleaned up
        """
        if not self.aws_enabled or not self.table:
            return {'success': False, 'error': 'AWS not available'}
        
        try:
            current_time = get_current_timestamp()
            cutoff_time = current_time - max_age_seconds
            
            # Scan for active sessions older than cutoff
            response = self.table.scan(
                FilterExpression='#status = :active AND last_activity < :cutoff',
                ExpressionAttributeNames={'#status': 'status'},
                ExpressionAttributeValues={
                    ':active': 'active',
                    ':cutoff': cutoff_time
                }
            )
            
            stale_sessions = response.get('Items', [])
            cleaned_count = 0
            
            # End each stale session
            for session in stale_sessions:
                result = self.end_session(session['session_id'])
                if result.get('success'):
                    cleaned_count += 1
            
            log_aws_operation('DynamoDB', 'cleanup_stale_sessions', 'SUCCESS', f'{cleaned_count} sessions cleaned')
            return {
                'success': True,
                'cleaned_count': cleaned_count,
                'total_stale': len(stale_sessions)
            }
        except ClientError as e:
            log_aws_operation('DynamoDB', 'cleanup_stale_sessions', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}

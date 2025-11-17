from django.conf import settings
from botocore.exceptions import ClientError
from powerpulse_core.utils import generate_id, get_current_timestamp
from powerpulse_core.logger import log_aws_operation
from powerpulse_core.aws_config import get_cognito_client, get_dynamodb_resource



class CognitoService:
    def __init__(self):
        self.client = get_cognito_client()
        self.user_pool_id = settings.COGNITO_USER_POOL_ID
        self.app_client_id = settings.COGNITO_APP_CLIENT_ID

    def sign_up(self, username, password, email):
        try:
            response = self.client.sign_up(
                ClientId=self.app_client_id,
                Username=username,
                Password=password,
                UserAttributes=[{'Name': 'email', 'Value': email}]
            )
            log_aws_operation('Cognito', 'sign_up', 'SUCCESS', username)
            return {'success': True, 'user_sub': response['UserSub']}
        except ClientError as e:
            msg = e.response['Error'].get('Message', str(e))
            log_aws_operation('Cognito', 'sign_up', 'ERROR', msg)
            return {'success': False, 'error': msg}

    def admin_confirm_sign_up(self, username):
        
        try:
            self.client.admin_confirm_sign_up(
                UserPoolId=self.user_pool_id,
                Username=username
            )
            log_aws_operation('Cognito', 'admin_confirm_sign_up', 'SUCCESS', username)
            return {'success': True}
        except ClientError as e:
            msg = e.response['Error'].get('Message', str(e))
            log_aws_operation('Cognito', 'admin_confirm_sign_up', 'ERROR', msg)
            return {'success': False, 'error': msg}

    def confirm_sign_up(self, username, confirmation_code):
        try:
            self.client.confirm_sign_up(
                ClientId=self.app_client_id,
                Username=username,
                ConfirmationCode=confirmation_code
            )
            log_aws_operation('Cognito', 'confirm_sign_up', 'SUCCESS', username)
            return {'success': True}
        except ClientError as e:
            msg = e.response['Error'].get('Message', str(e))
            log_aws_operation('Cognito', 'confirm_sign_up', 'ERROR', msg)
            return {'success': False, 'error': msg}

    def sign_in(self, username, password):
        try:
            response = self.client.initiate_auth(
                ClientId=self.app_client_id,
                AuthFlow='USER_PASSWORD_AUTH',
                AuthParameters={
                    'USERNAME': username,
                    'PASSWORD': password
                }
            )
            if 'AuthenticationResult' in response:
                log_aws_operation('Cognito', 'sign_in', 'SUCCESS', username)
                return {'success': True, 'username': username}
            elif 'ChallengeName' in response:
                log_aws_operation('Cognito', 'sign_in', 'CHALLENGE', response['ChallengeName'])
                return {
                    'success': False,
                    'error': f"Authentication challenge required: {response['ChallengeName']}"
                }
            else:
                log_aws_operation('Cognito', 'sign_in', 'ERROR', 'Unexpected response')
                return {'success': False, 'error': 'Unexpected authentication response'}

        except ClientError as e:
            msg = e.response.get('Error', {}).get('Message', str(e))
            log_aws_operation('Cognito', 'sign_in', 'ERROR', msg)
            return {'success': False, 'error': msg}
        except Exception as e:
            log_aws_operation('Cognito', 'sign_in', 'ERROR', str(e))
            return {'success': False, 'error': f'Sign in failed: {str(e)}'}



class DynamoDBUserService:

    def __init__(self):
        self.dynamodb = get_dynamodb_resource()
        self.table = self.dynamodb.Table(settings.DYNAMODB_TABLES['users'])

        # Determine actual key name from DynamoDB schema
        self.key_name = self._detect_primary_key()

    def _detect_primary_key(self):
        try:
            desc = self.table.key_schema
            if desc:
                key = desc[0]['AttributeName']
                print(f"🔍 Detected DynamoDB primary key: {key}")
                return key
        except Exception:
            pass
        return 'user_id'


    def create_user(self, user_id, email, username, cognito_sub, **kwargs):
        """Create user record with additional profile fields."""
        try:
            item = {
                self.key_name: user_id,
                'email': email,
                'username': username,
                'cognito_sub': cognito_sub,
                'created_at': get_current_timestamp(),
                'updated_at': get_current_timestamp(),
                'is_active': True,
                'first_name': kwargs.get('first_name', ''),
                'last_name': kwargs.get('last_name', ''),
                'phone': kwargs.get('phone', ''),
                'address': kwargs.get('address', ''),
                'city': kwargs.get('city', ''),
                'gender': kwargs.get('gender', ''),
                'company': kwargs.get('company', '')
            }

            self.table.put_item(Item=item)
            print(f"✅ User record saved to DynamoDB: {item}")
            log_aws_operation('DynamoDB', 'create_user', 'SUCCESS', user_id)
            return {'success': True, 'user': item}

        except ClientError as e:
            msg = e.response['Error'].get('Message', str(e))
            print(f"❌ DynamoDB create_user error: {msg}")
            log_aws_operation('DynamoDB', 'create_user', 'ERROR', msg)
            return {'success': False, 'error': msg}
        except Exception as e:
            print(f"❌ Unexpected error creating user: {e}")
            return {'success': False, 'error': str(e)}

    
    def get_user_by_id(self, user_id):
        try:
            response = self.table.get_item(Key={self.key_name: user_id})
            user = response.get('Item')
            if user:
                log_aws_operation('DynamoDB', 'get_user_by_id', 'SUCCESS', user_id)
                return {'success': True, 'user': user}
            return {'success': False, 'error': 'User not found'}
        except ClientError as e:
            msg = e.response['Error'].get('Message', str(e))
            log_aws_operation('DynamoDB', 'get_user_by_id', 'ERROR', msg)
            return {'success': False, 'error': msg}

    
    def get_user_by_email(self, email):
        try:
            response = self.table.query(
                IndexName='email-index',
                KeyConditionExpression='email = :email',
                ExpressionAttributeValues={':email': email}
            )
            items = response.get('Items', [])
            if items:
                log_aws_operation('DynamoDB', 'get_user_by_email', 'SUCCESS', email)
                return {'success': True, 'user': items[0]}
            return {'success': False, 'error': 'User not found'}
        except ClientError as e:
            if 'ValidationException' in str(e) or 'ResourceNotFoundException' in str(e):
                response = self.table.scan(
                    FilterExpression='email = :email',
                    ExpressionAttributeValues={':email': email}
                )
                items = response.get('Items', [])
                if items:
                    log_aws_operation('DynamoDB', 'get_user_by_email', 'SUCCESS (scan)', email)
                    return {'success': True, 'user': items[0]}
                return {'success': False, 'error': 'User not found'}
            msg = e.response['Error'].get('Message', str(e))
            log_aws_operation('DynamoDB', 'get_user_by_email', 'ERROR', msg)
            return {'success': False, 'error': msg}

    
    def update_user(self, user_id, **kwargs):
        try:
            update_parts = []
            expr_values = {}
            expr_names = {}

            for key, value in kwargs.items():
                if value is not None:
                    update_parts.append(f'#{key} = :{key}')
                    expr_values[f':{key}'] = value
                    expr_names[f'#{key}'] = key

            update_parts.append('#updated_at = :updated_at')
            expr_values[':updated_at'] = get_current_timestamp()
            expr_names['#updated_at'] = 'updated_at'

            update_expression = 'SET ' + ', '.join(update_parts)

            response = self.table.update_item(
                Key={self.key_name: user_id},
                UpdateExpression=update_expression,
                ExpressionAttributeValues=expr_values,
                ExpressionAttributeNames=expr_names,
                ReturnValues='ALL_NEW'
            )

            log_aws_operation('DynamoDB', 'update_user', 'SUCCESS', user_id)
            print(f"✅ User updated: {response['Attributes']}")
            return {'success': True, 'user': response['Attributes']}
        except ClientError as e:
            msg = e.response['Error'].get('Message', str(e))
            print(f"❌ DynamoDB update_user error: {msg}")
            log_aws_operation('DynamoDB', 'update_user', 'ERROR', msg)
            return {'success': False, 'error': msg}
        except Exception as e:
            print(f"❌ Unexpected error updating user: {e}")
            return {'success': False, 'error': str(e)}

    def delete_user(self, user_id):
        try:
            self.table.delete_item(Key={self.key_name: user_id})
            log_aws_operation('DynamoDB', 'delete_user', 'SUCCESS', user_id)
            print(f"🗑️ User {user_id} deleted successfully.")
            return {'success': True}
        except ClientError as e:
            msg = e.response['Error'].get('Message', str(e))
            log_aws_operation('DynamoDB', 'delete_user', 'ERROR', msg)
            print(f"❌ DynamoDB delete_user error: {msg}")
            return {'success': False, 'error': msg}
        except Exception as e:
            print(f"❌ Unexpected error deleting user: {e}")
            return {'success': False, 'error': str(e)}

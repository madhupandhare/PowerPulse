import json
from datetime import datetime
from django.conf import settings
from botocore.exceptions import ClientError
from powerpulse_core.utils import generate_id, get_current_timestamp
from powerpulse_core.logger import log_aws_operation
from powerpulse_core.aws_config import get_s3_client, get_dynamodb_resource

class S3BackupService:
    def __init__(self):
        self.s3_client = get_s3_client()
        self.bucket_name = settings.S3_BUCKET_NAME
        self.backup_prefix = settings.S3_BACKUP_PREFIX
    
    def upload_backup(self, data, backup_type='readings'):
        try:
            backup_id = generate_id('backup_')
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            key = f"{self.backup_prefix}{backup_type}/{timestamp}_{backup_id}.json"
            
            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=json.dumps(data),
                ContentType='application/json',
                Metadata={
                    'backup_id': backup_id,
                    'backup_type': backup_type,
                    'timestamp': str(get_current_timestamp())
                }
            )
            
            log_aws_operation('S3', 'upload_backup', 'SUCCESS', backup_id)
            return {'success': True, 'backup_id': backup_id, 's3_key': key}
        except ClientError as e:
            log_aws_operation('S3', 'upload_backup', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def download_backup(self, s3_key):
        try:
            response = self.s3_client.get_object(
                Bucket=self.bucket_name,
                Key=s3_key
            )
            
            data = json.loads(response['Body'].read().decode('utf-8'))
            log_aws_operation('S3', 'download_backup', 'SUCCESS', s3_key)
            return {'success': True, 'data': data}
        except ClientError as e:
            log_aws_operation('S3', 'download_backup', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def list_backups(self, backup_type='readings', max_keys=100):
        try:
            prefix = f"{self.backup_prefix}{backup_type}/"
            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket_name,
                Prefix=prefix,
                MaxKeys=max_keys
            )
            
            backups = []
            for obj in response.get('Contents', []):
                backups.append({
                    'key': obj['Key'],
                    'size': obj['Size'],
                    'last_modified': obj['LastModified'].isoformat()
                })
            
            log_aws_operation('S3', 'list_backups', 'SUCCESS', f'{len(backups)} backups')
            return {'success': True, 'backups': backups}
        except ClientError as e:
            log_aws_operation('S3', 'list_backups', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def delete_backup(self, s3_key):
        try:
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=s3_key
            )
            log_aws_operation('S3', 'delete_backup', 'SUCCESS', s3_key)
            return {'success': True, 'message': 'Backup deleted successfully'}
        except ClientError as e:
            log_aws_operation('S3', 'delete_backup', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def generate_download_url(self, s3_key, expiration=3600):
        
        try:
            url = self.s3_client.generate_presigned_url(
                'get_object',
                Params={
                    'Bucket': self.bucket_name,
                    'Key': s3_key
                },
                ExpiresIn=expiration
            )
            log_aws_operation('S3', 'generate_download_url', 'SUCCESS', s3_key)
            return {'success': True, 'url': url, 'expires_in': expiration}
        except ClientError as e:
            log_aws_operation('S3', 'generate_download_url', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def get_backup_metadata(self, s3_key):
        
        try:
            response = self.s3_client.head_object(
                Bucket=self.bucket_name,
                Key=s3_key
            )
            
            metadata = {
                'size': response.get('ContentLength', 0),
                'last_modified': response.get('LastModified').isoformat() if response.get('LastModified') else None,
                'content_type': response.get('ContentType', 'application/json'),
                'metadata': response.get('Metadata', {})
            }
            
            log_aws_operation('S3', 'get_backup_metadata', 'SUCCESS', s3_key)
            return {'success': True, 'metadata': metadata}
        except ClientError as e:
            log_aws_operation('S3', 'get_backup_metadata', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def upload_device_image(self, image_file, device_id, user_id):
        
        try:
            image_id = generate_id('img_')
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            
            user_id_str = str(user_id) 
            device_id_str = str(device_id) 
            
            file_extension = image_file.name.split('.')[-1].lower() if '.' in image_file.name else 'jpg'
            
            content_type_map = {
                'jpg': 'image/jpeg',
                'jpeg': 'image/jpeg',
                'png': 'image/png',
                'gif': 'image/gif',
                'webp': 'image/webp'
            }
            content_type = content_type_map.get(file_extension, 'image/jpeg')
            
            # craeted S3 for device images
            key = f"{self.backup_prefix}device_images/{user_id_str}/{device_id_str}/{timestamp}_{image_id}.{file_extension}"
            
           
            image_data = image_file.read()
            
            # Upload image to S3
            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=image_data,
                ContentType=content_type,
                Metadata={
                    'image-id': image_id, 
                    'device-id': device_id_str,
                    'user-id': user_id_str,
                    'timestamp': str(get_current_timestamp())
                }
            )
            
            log_aws_operation('S3', 'upload_device_image', 'SUCCESS', image_id)
            return {'success': True, 'image_id': image_id, 's3_key': key, 'content_type': content_type}
        except ClientError as e:
            log_aws_operation('S3', 'upload_device_image', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
        except Exception as e:
            log_aws_operation('S3', 'upload_device_image', 'ERROR', f'Unexpected error: {str(e)}')
            return {'success': False, 'error': f'Unexpected error: {str(e)}'}
    
    def get_device_images(self, device_id, user_id, max_keys=50):
        try:
            prefix = f"{self.backup_prefix}device_images/{user_id}/{device_id}/"
            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket_name,
                Prefix=prefix,
                MaxKeys=max_keys
            )
            
            images = []
            for obj in response.get('Contents', []):
                
                url_result = self.generate_download_url(obj['Key'], expiration=3600)
                
                # Extract device_id from  path
                key_parts = obj['Key'].split('/')
                extracted_device_id = key_parts[3] if len(key_parts) > 3 else device_id
                
                images.append({
                    'key': obj['Key'],
                    'size': obj['Size'],
                    'last_modified': obj['LastModified'].isoformat(),
                    'url': url_result.get('url') if url_result['success'] else None,
                    'device_id': extracted_device_id
                })
            
            log_aws_operation('S3', 'get_device_images', 'SUCCESS', f'{len(images)} images')
            return {'success': True, 'images': images}
        except ClientError as e:
            log_aws_operation('S3', 'get_device_images', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def get_all_user_device_images(self, user_id, max_keys=100):
        """List all device images for a user across all devices"""
        import logging
        logger = logging.getLogger('powerpulse')
        
        try:
            
            prefix = f"{self.backup_prefix}device_images/{user_id}/"
            logger.info(f"S3 list_objects_v2: bucket={self.bucket_name}, prefix={prefix}")
            
            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket_name,
                Prefix=prefix,
                MaxKeys=max_keys
            )
            
            key_count = response.get('KeyCount', 0)
            contents = response.get('Contents', [])
            logger.info(f"S3 response: KeyCount={key_count}, Contents length={len(contents)}")
            
            if key_count == 0:
                logger.warning(f"No objects found in S3 with prefix: {prefix}")
                logger.warning(f"This means no images have been uploaded yet, or they're in a different path")
            
            images = []
            for idx, obj in enumerate(contents):
                
                url_result = self.generate_download_url(obj['Key'], expiration=3600)
                
                # Extract device_id from key path: backups/device_images/user_id/device_id/filename
                key_parts = obj['Key'].split('/')
                device_id = key_parts[3] if len(key_parts) > 3 else 'unknown'
                
                if idx < 3: 
                    logger.info(f"  Object {idx+1}: key={obj['Key']}, device_id={device_id}, size={obj['Size']}")
                
                images.append({
                    'key': obj['Key'],
                    'size': obj['Size'],
                    'last_modified': obj['LastModified'].isoformat(),
                    'url': url_result.get('url') if url_result['success'] else None,
                    'device_id': device_id
                })
            
            log_aws_operation('S3', 'get_all_user_device_images', 'SUCCESS', f'{len(images)} images')
            return {'success': True, 'images': images}
        except ClientError as e:
            logger.error(f"S3 ClientError: {e}")
            log_aws_operation('S3', 'get_all_user_device_images', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
        except Exception as e:
            logger.error(f"Unexpected error in get_all_user_device_images: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {'success': False, 'error': str(e)}
    
    def delete_device_image(self, s3_key):
        
        try:
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=s3_key
            )
            log_aws_operation('S3', 'delete_device_image', 'SUCCESS', s3_key)
            return {'success': True, 'message': 'Device image deleted successfully'}
        except ClientError as e:
            log_aws_operation('S3', 'delete_device_image', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
        except Exception as e:
            log_aws_operation('S3', 'delete_device_image', 'ERROR', f'Unexpected error: {str(e)}')
            return {'success': False, 'error': f'Unexpected error: {str(e)}'}

class BackupDynamoDBService:
    def __init__(self):
        try:
            self.dynamodb = get_dynamodb_resource()
            self.table = self.dynamodb.Table(settings.DYNAMODB_TABLES['backups'])
            self.aws_enabled = True
        except Exception as e:
            log_aws_operation('AWS', 'BackupDynamoDBService init', 'ERROR', str(e))
            self.aws_enabled = False
            self.dynamodb = None
            self.table = None
    
    def fetch_table_data(self, table_name, limit=1000):
        
        try:
            table = self.dynamodb.Table(table_name)
            response = table.scan(Limit=limit)
            items = response.get('Items', [])
            
            
            while 'LastEvaluatedKey' in response and len(items) < limit:
                response = table.scan(
                    ExclusiveStartKey=response['LastEvaluatedKey'],
                    Limit=limit - len(items)
                )
                items.extend(response.get('Items', []))
            
            log_aws_operation('DynamoDB', 'fetch_table_data', 'SUCCESS', f'{len(items)} items')
            return {'success': True, 'items': items, 'count': len(items)}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'fetch_table_data', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def log_backup(self, backup_id, backup_type, s3_key, size, user_id=None, username=None, status='completed', metadata=None):
        
        if not self.aws_enabled or not self.table:
            log_aws_operation('Mock', 'log_backup', 'SUCCESS', f'{backup_id} (not stored - AWS unavailable)')
            return {
                'success': False,
                'warning': 'AWS unavailable - backup log not persisted'
            }
        
        try:
            timestamp = get_current_timestamp()
            
            item = {
                'backup_id': backup_id,
                'backup_type': backup_type,
                's3_key': s3_key,
                'size': size,
                'status': status,
                'created_at': timestamp,
                'last_accessed': None,
                'download_count': 0
            }
            
            
            if user_id:
                item['user_id'] = user_id
            if username:
                item['username'] = username
            
            
            if metadata:
                item['metadata'] = metadata
            
            self.table.put_item(Item=item)
            log_aws_operation('DynamoDB', 'log_backup', 'SUCCESS', backup_id)
            return {'success': True, 'backup_log': item}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'log_backup', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def get_backup_history(self, limit=50, user_id=None, backup_type=None):
        
        if not self.aws_enabled or not self.table:
            return {'success': False, 'backups': [], 'error': 'AWS not available'}
        
        try:
            
            scan_params = {'Limit': limit}
            filter_expressions = []
            expr_attr_values = {}
            
            if user_id:
                filter_expressions.append('user_id = :user_id')
                expr_attr_values[':user_id'] = user_id
            
            if backup_type:
                filter_expressions.append('backup_type = :backup_type')
                expr_attr_values[':backup_type'] = backup_type
            
            if filter_expressions:
                scan_params['FilterExpression'] = ' AND '.join(filter_expressions)
                scan_params['ExpressionAttributeValues'] = expr_attr_values
            
            response = self.table.scan(**scan_params)
            items = response.get('Items', [])
            
           
            items.sort(key=lambda x: x.get('created_at', 0), reverse=True)
            
            log_aws_operation('DynamoDB', 'get_backup_history', 'SUCCESS', f'{len(items)} records')
            return {'success': True, 'backups': items}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'get_backup_history', 'ERROR', str(e))
            return {'success': False, 'error': str(e), 'backups': []}
    
    def delete_backup_log(self, backup_id):
        
        try:
            self.table.delete_item(
                Key={'backup_id': backup_id}
            )
            log_aws_operation('DynamoDB', 'delete_backup_log', 'SUCCESS', backup_id)
            return {'success': True, 'message': 'Backup log deleted successfully'}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'delete_backup_log', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def update_backup_status(self, backup_id, status, last_accessed=None):
        
        if not self.aws_enabled or not self.table:
            return {'success': False, 'error': 'AWS not available'}
        
        try:
            update_expr = 'SET #status = :status'
            expr_attr_names = {'#status': 'status'}
            expr_attr_values = {':status': status}
            
            if last_accessed:
                update_expr += ', last_accessed = :last_accessed'
                expr_attr_values[':last_accessed'] = last_accessed
            
            self.table.update_item(
                Key={'backup_id': backup_id},
                UpdateExpression=update_expr,
                ExpressionAttributeNames=expr_attr_names,
                ExpressionAttributeValues=expr_attr_values
            )
            
            log_aws_operation('DynamoDB', 'update_backup_status', 'SUCCESS', backup_id)
            return {'success': True, 'message': 'Backup status updated'}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'update_backup_status', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def get_backup_by_id(self, backup_id):
        
        try:
            response = self.table.get_item(
                Key={'backup_id': backup_id}
            )
            
            item = response.get('Item')
            if item:
                log_aws_operation('DynamoDB', 'get_backup_by_id', 'SUCCESS', backup_id)
                return {'success': True, 'backup': item}
            else:
                return {'success': False, 'error': 'Backup not found'}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'get_backup_by_id', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}

class PaymentTrackingService:
   
    
    def __init__(self):
        try:
            self.dynamodb = get_dynamodb_resource()
            
            self.table = self.dynamodb.Table(settings.DYNAMODB_TABLES.get('backups', 'PowerPulseBackups'))
            self.aws_enabled = True
        except Exception as e:
            log_aws_operation('AWS', 'PaymentTrackingService init', 'ERROR', str(e))
            self.aws_enabled = False
            self.dynamodb = None
            self.table = None
    
    def add_payment(self, user_id, amount, month, year, description='', payment_date=None):
        
        if not self.aws_enabled or not self.table:
            return {'success': False, 'error': 'AWS not available'}
        
        try:
            payment_id = generate_id('payment_')
            timestamp = get_current_timestamp()
            
            # Create payment record
            item = {
                'backup_id': payment_id,  
                'backup_type': 'payment',  
                'user_id': user_id,
                'amount': str(amount),  
                'month': int(month),
                'year': int(year),
                'description': description,
                'payment_date': payment_date if payment_date else f"{year}-{str(month).zfill(2)}-01",
                'created_at': timestamp,
                'status': 'recorded'
            }
            
            self.table.put_item(Item=item)
            log_aws_operation('DynamoDB', 'add_payment', 'SUCCESS', payment_id)
            return {'success': True, 'payment_id': payment_id, 'payment': item}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'add_payment', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def get_user_payments(self, user_id, limit=50):
        
        if not self.aws_enabled or not self.table:
            return {'success': False, 'payments': [], 'error': 'AWS not available'}
        
        try:
            
            response = self.table.scan(
                FilterExpression='user_id = :user_id AND backup_type = :backup_type',
                ExpressionAttributeValues={
                    ':user_id': user_id,
                    ':backup_type': 'payment'
                },
                Limit=limit
            )
            
            payments = response.get('Items', [])
            
            
            payments.sort(key=lambda x: (x.get('year', 0), x.get('month', 0)), reverse=True)
            
            log_aws_operation('DynamoDB', 'get_user_payments', 'SUCCESS', f'{len(payments)} payments')
            return {'success': True, 'payments': payments}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'get_user_payments', 'ERROR', str(e))
            return {'success': False, 'error': str(e), 'payments': []}
    
    def get_payment_by_id(self, payment_id):
        
        if not self.aws_enabled or not self.table:
            return {'success': False, 'error': 'AWS not available'}
        
        try:
            response = self.table.get_item(
                Key={'backup_id': payment_id}  
            )
            
            item = response.get('Item')
            if item and item.get('backup_type') == 'payment':
                log_aws_operation('DynamoDB', 'get_payment_by_id', 'SUCCESS', payment_id)
                return {'success': True, 'payment': item}
            else:
                return {'success': False, 'error': 'Payment not found'}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'get_payment_by_id', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def update_payment(self, payment_id, amount=None, description=None, payment_date=None):
        
        if not self.aws_enabled or not self.table:
            return {'success': False, 'error': 'AWS not available'}
        
        try:
            update_expr_parts = []
            expr_attr_values = {}
            
            if amount is not None:
                update_expr_parts.append('amount = :amount')
                expr_attr_values[':amount'] = str(amount)
            
            if description is not None:
                update_expr_parts.append('description = :description')
                expr_attr_values[':description'] = description
            
            if payment_date is not None:
                update_expr_parts.append('payment_date = :payment_date')
                expr_attr_values[':payment_date'] = payment_date
            
            if not update_expr_parts:
                return {'success': False, 'error': 'No fields to update'}
            
            update_expr = 'SET ' + ', '.join(update_expr_parts)
            
            self.table.update_item(
                Key={'backup_id': payment_id},
                UpdateExpression=update_expr,
                ExpressionAttributeValues=expr_attr_values
            )
            
            log_aws_operation('DynamoDB', 'update_payment', 'SUCCESS', payment_id)
            return {'success': True, 'message': 'Payment updated successfully'}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'update_payment', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def delete_payment(self, payment_id):
        
        
        if not self.aws_enabled or not self.table:
            return {'success': False, 'error': 'AWS not available'}
        
        try:
            self.table.delete_item(
                Key={'backup_id': payment_id}
            )
            log_aws_operation('DynamoDB', 'delete_payment', 'SUCCESS', payment_id)
            return {'success': True, 'message': 'Payment deleted successfully'}
        except ClientError as e:
            log_aws_operation('DynamoDB', 'delete_payment', 'ERROR', str(e))
            return {'success': False, 'error': str(e)}
    
    def get_payment_summary(self, user_id, year=None):
        
        
        result = self.get_user_payments(user_id, limit=1000)
        if not result['success']:
            return result
        
        payments = result['payments']
        
        
        if year:
            payments = [p for p in payments if p.get('year') == int(year)]
        
        total_amount = sum(float(p.get('amount', 0)) for p in payments)
        payment_count = len(payments)
        
        # Breakdown by month
        monthly_breakdown = {}
        for payment in payments:
            month_key = f"{payment.get('year')}-{str(payment.get('month', 0)).zfill(2)}"
            if month_key not in monthly_breakdown:
                monthly_breakdown[month_key] = {'count': 0, 'total': 0}
            monthly_breakdown[month_key]['count'] += 1
            monthly_breakdown[month_key]['total'] += float(payment.get('amount', 0))
        
        return {
            'success': True,
            'total_amount': total_amount,
            'payment_count': payment_count,
            'monthly_breakdown': monthly_breakdown,
            'payments': payments
        }

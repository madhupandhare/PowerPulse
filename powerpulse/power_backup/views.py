from django.shortcuts import render, redirect
from django.views import View
from django.http import JsonResponse
from django.contrib import messages
import json
from datetime import datetime
from .services import S3BackupService, BackupDynamoDBService, PaymentTrackingService

class CreateBackupView(View):
    def get(self, request):
        if not request.session.get('username'):
            return redirect('power_user:signin')
        return render(request, 'power_backup/backup_create.html')
    
    def post(self, request):
        if not request.session.get('username'):
            return JsonResponse({'success': False, 'message': 'Authentication required'})
        
        try:
            backup_type = request.POST.get('type', 'readings')
            source = request.POST.get('source', 'manual')
            description = request.POST.get('description', '')
            compress = request.POST.get('compress') == 'true'
            
            if source == 'manual':
                data_str = request.POST.get('data', '{}')
                try:
                    data = json.loads(data_str)
                except json.JSONDecodeError as e:
                    return JsonResponse({
                        'success': False, 
                        'message': f'Invalid JSON: {str(e)}'
                    })
            else:
                from django.conf import settings
                db_service = BackupDynamoDBService()
                table_map = {
                    'readings': settings.DYNAMODB_TABLES.get('readings', 'PowerPulseReadings'),
                    'alerts': settings.DYNAMODB_TABLES.get('alerts', 'PowerPulseAlerts'),
                    'devices': settings.DYNAMODB_TABLES.get('users', 'PowerPulseUsers'),
                    'all': None
                }
                
                if backup_type == 'all':
                    all_items = {}
                    for table_type, table_name in table_map.items():
                        if table_name:
                            result = db_service.fetch_table_data(table_name)
                            if result['success']:
                                all_items[table_type] = result['items']
                    data = {
                        'backup_type': 'all',
                        'description': description,
                        'timestamp': datetime.now().isoformat(),
                        'source': 'dynamodb',
                        'tables': all_items
                    }
                else:
                    table_name = table_map.get(backup_type)
                    if not table_name:
                        return JsonResponse({
                            'success': False,
                            'message': f'Invalid backup type: {backup_type}'
                        })
                    
                    result = db_service.fetch_table_data(table_name)
                    if not result['success']:
                        return JsonResponse({
                            'success': False,
                            'message': f"Failed to fetch data: {result.get('error', 'Unknown error')}"
                        })
                    
                    data = {
                        'backup_type': backup_type,
                        'description': description,
                        'timestamp': datetime.now().isoformat(),
                        'source': 'dynamodb',
                        'items': result['items'],
                        'count': result['count']
                    }
            
            data['metadata'] = {
                'created_by': request.session.get('username'),
                'description': description,
                'compressed': compress,
                'created_at': datetime.now().isoformat()
            }
            
            s3_service = S3BackupService()
            result = s3_service.upload_backup(data, backup_type)
            
            if result['success']:
                db_service = BackupDynamoDBService()
                data_size = len(json.dumps(data))
                db_service.log_backup(
                    backup_id=result['backup_id'],
                    backup_type=backup_type,
                    s3_key=result['s3_key'],
                    size=data_size,
                    status='success'
                )
                
                return JsonResponse({
                    'success': True,
                    'message': 'Backup created successfully',
                    'backup_id': result['backup_id'],
                    's3_key': result['s3_key']
                })
            else:
                return JsonResponse({
                    'success': False,
                    'message': result.get('error', 'Failed to upload backup')
                })
        
        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': f'Error creating backup: {str(e)}'
            })

class RestoreBackupView(View):
    def post(self, request):
        if not request.session.get('username'):
            return JsonResponse({'success': False, 'message': 'Authentication required'})
        
        try:
            s3_key = request.POST.get('s3_key')
            
            if not s3_key:
                return JsonResponse({
                    'success': False,
                    'message': 'S3 key is required'
                })
            
            s3_service = S3BackupService()
            result = s3_service.download_backup(s3_key)
            
            if result['success']:
                return JsonResponse({
                    'success': True,
                    'message': 'Backup restored successfully',
                    'data': result.get('data', {})
                })
            else:
                return JsonResponse({
                    'success': False,
                    'message': result.get('error', 'Failed to restore backup')
                })
        
        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': f'Error restoring backup: {str(e)}'
            })

class DownloadBackupView(View):
    def get(self, request):
        if not request.session.get('username'):
            return JsonResponse({'success': False, 'message': 'Authentication required'})
        
        try:
            s3_key = request.GET.get('s3_key')
            backup_id = request.GET.get('backup_id')
            
            if not s3_key:
                return JsonResponse({
                    'success': False,
                    'message': 'S3 key is required'
                })
            
            s3_service = S3BackupService()
            result = s3_service.generate_download_url(s3_key, expiration=3600)
            
            if result['success']:
                if backup_id:
                    db_service = BackupDynamoDBService()
                    db_service.update_backup_status(
                        backup_id=backup_id,
                        status='accessed',
                        last_accessed=datetime.now().isoformat()
                    )
                
                return JsonResponse({
                    'success': True,
                    'url': result['url'],
                    'expires_in': result['expires_in'],
                    'message': 'Download URL generated successfully'
                })
            else:
                return JsonResponse({
                    'success': False,
                    'message': result.get('error', 'Failed to generate download URL')
                })
        
        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': f'Error generating download URL: {str(e)}'
            })

class DeleteBackupView(View):
    def post(self, request):
        if not request.session.get('username'):
            return JsonResponse({'success': False, 'message': 'Authentication required'})
        
        try:
            s3_key = request.POST.get('s3_key')
            backup_id = request.POST.get('backup_id')
            
            if not s3_key or not backup_id:
                return JsonResponse({
                    'success': False,
                    'message': 'Both S3 key and backup ID are required'
                })
            
            s3_service = S3BackupService()
            s3_result = s3_service.delete_backup(s3_key)
            
            if not s3_result['success']:
                return JsonResponse({
                    'success': False,
                    'message': f"Failed to delete from S3: {s3_result.get('error', 'Unknown error')}"
                })
            
            db_service = BackupDynamoDBService()
            db_result = db_service.delete_backup_log(backup_id)
            
            if not db_result['success']:
                return JsonResponse({
                    'success': True,
                    'message': 'Backup deleted from S3, but failed to remove log from database',
                    'warning': db_result.get('error')
                })
            
            return JsonResponse({
                'success': True,
                'message': 'Backup deleted successfully'
            })
        
        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': f'Error deleting backup: {str(e)}'
            })

class UploadDeviceImageView(View):
    def post(self, request):
        if not request.session.get('username'):
            return JsonResponse({'success': False, 'message': 'Authentication required'})
        
        try:
            import logging
            logger = logging.getLogger('powerpulse')
            logger.info(f"Image upload request - POST data: {list(request.POST.keys())}")
            logger.info(f"Image upload request - FILES data: {list(request.FILES.keys())}")
            
            device_id = request.POST.get('device_id')
            image_file = request.FILES.get('device_image')
            user_id = request.session.get('user_id', request.session.get('username'))
            description = request.POST.get('description', '')
            
            logger.info(f"Parsed data - device_id: {device_id}, image_file: {image_file}, user_id: {user_id}")
            
            if not device_id:
                return JsonResponse({
                    'success': False,
                    'message': 'Device ID is required'
                })
            
            if not image_file:
                return JsonResponse({
                    'success': False,
                    'message': 'Image file is required. Please select an image to upload.'
                })
            
            allowed_types = ['image/jpeg', 'image/jpg', 'image/png', 'image/gif', 'image/webp']
            if image_file.content_type not in allowed_types:
                logger.warning(f"Invalid file type: {image_file.content_type}")
                return JsonResponse({
                    'success': False,
                    'message': f"Invalid file type. Allowed types: {', '.join(allowed_types)}"
                })
            
            max_size = 5 * 1024 * 1024
            if image_file.size > max_size:
                logger.warning(f"File too large: {image_file.size} bytes")
                return JsonResponse({
                    'success': False,
                    'message': f'File too large. Maximum size: 5MB'
                })
            
            logger.info(f"Initiating S3 upload - device_id: {device_id}, user_id: {user_id}, file_size: {image_file.size}")
            s3_service = S3BackupService()
            result = s3_service.upload_device_image(image_file, device_id, user_id)
            logger.info(f"S3 upload completed - result: {result}")
            
            if result['success']:
                db_service = BackupDynamoDBService()
                db_service.log_backup(
                    backup_id=result['image_id'],
                    backup_type='device_image',
                    s3_key=result['s3_key'],
                    size=image_file.size,
                    user_id=user_id,
                    username=request.session.get('username'),
                    status='success',
                    metadata={
                        'device_id': device_id,
                        'description': description,
                        'content_type': result['content_type']
                    }
                )
                
                return JsonResponse({
                    'success': True,
                    'message': 'Device image uploaded successfully',
                    'image_id': result['image_id'],
                    's3_key': result['s3_key']
                })
            else:
                return JsonResponse({
                    'success': False,
                    'message': result.get('error', 'Failed to upload image')
                })
        
        except Exception as e:
            import traceback
            logger.error(f"Exception during image upload: {str(e)}")
            logger.error(f"Traceback: {traceback.format_exc()}")
            return JsonResponse({
                'success': False,
                'message': f'Error uploading image: {str(e)}'
            })

class DeviceImagesView(View):
    def get(self, request):
        if not request.session.get('username'):
            return redirect('power_user:signin')
        
        import logging
        logger = logging.getLogger('powerpulse')
        
        device_id = request.GET.get('device_id', '').strip()
        user_id = request.session.get('user_id', request.session.get('username'))
        
        logger.info("="*80)
        logger.info(f"DeviceImagesView GET request")
        logger.info(f"  user_id: {user_id}")
        logger.info(f"  device_id filter: '{device_id}'")
        logger.info(f"  session keys: {list(request.session.keys())}")
        
        s3_service = S3BackupService()
        logger.info(f"  S3 bucket: {s3_service.bucket_name}")
        logger.info(f"  S3 prefix: {s3_service.backup_prefix}")
        
        if device_id:
            prefix = f"{s3_service.backup_prefix}device_images/{user_id}/{device_id}/"
            logger.info(f"  Fetching specific device images from S3 prefix: {prefix}")
            result = s3_service.get_device_images(device_id, user_id)
            images = result.get('images', []) if result['success'] else []
            logger.info(f"  Result success: {result.get('success')}, images found: {len(images)}")
            if not result['success']:
                logger.error(f"  Error: {result.get('error')}")
        else:
            prefix = f"{s3_service.backup_prefix}device_images/{user_id}/"
            logger.info(f"  Fetching all user images from S3 prefix: {prefix}")
            result = s3_service.get_all_user_device_images(user_id)
            images = result.get('images', []) if result['success'] else []
            device_id = 'All Devices'
            logger.info(f"  Result success: {result.get('success')}, images found: {len(images)}")
            if not result['success']:
                logger.error(f"  Error: {result.get('error')}")
            
        for idx, img in enumerate(images[:3]):
            logger.info(f"  Image {idx+1}: key={img.get('key')}, device={img.get('device_id')}, size={img.get('size')}, url_exists={bool(img.get('url'))}")
        
        if len(images) > 3:
            logger.info(f"  ... and {len(images) - 3} more images")
        
        logger.info("="*80)
        
        context = {
            'device_id': device_id,
            'images': images,
            'filter_device_id': request.GET.get('device_id', '')
        }
        
        return render(request, 'power_backup/device_images.html', context)

class DeleteDeviceImageView(View):
    def post(self, request):
        if not request.session.get('username'):
            return JsonResponse({'success': False, 'message': 'Authentication required'})
        
        try:
            import logging
            import re
            logger = logging.getLogger('powerpulse')
            
            s3_key = request.POST.get('s3_key')
            
            if not s3_key:
                return JsonResponse({
                    'success': False,
                    'message': 'S3 key is required'
                })
            
            logger.info(f"Deleting device image: {s3_key}")
            
            match = re.search(r'(img_[a-zA-Z0-9]+)', s3_key)
            image_id = match.group(1) if match else None
            
            if image_id:
                logger.info(f"Extracted image_id: {image_id}")
            else:
                logger.warning(f"Could not extract image_id from s3_key: {s3_key}")
            
            s3_service = S3BackupService()
            s3_result = s3_service.delete_device_image(s3_key)
            
            if not s3_result['success']:
                logger.error(f"Failed to delete from S3: {s3_result.get('error')}")
                return JsonResponse({
                    'success': False,
                    'message': s3_result.get('error', 'Failed to delete image from S3')
                })
            
            logger.info(f"Successfully deleted image from S3: {s3_key}")
            
            if image_id:
                db_service = BackupDynamoDBService()
                db_result = db_service.delete_backup_log(image_id)
                
                if db_result['success']:
                    logger.info(f"Successfully deleted image record from DynamoDB: {image_id}")
                else:
                    logger.warning(f"Failed to delete from DynamoDB (image still deleted from S3): {db_result.get('error')}")
            
            return JsonResponse({
                'success': True,
                'message': 'Image deleted successfully'
            })
        
        except Exception as e:
            import traceback
            logger.error(f"Exception deleting image: {str(e)}")
            logger.error(traceback.format_exc())
            return JsonResponse({
                'success': False,
                'message': f'Error deleting image: {str(e)}'
            })

class AddPaymentView(View):
    def post(self, request):
        if not request.session.get('username'):
            return JsonResponse({'success': False, 'message': 'Authentication required'})
        
        try:
            user_id = request.session.get('user_id', request.session.get('username'))
            amount = request.POST.get('amount')
            month = request.POST.get('month')
            year = request.POST.get('year')
            description = request.POST.get('description', '')
            payment_date = request.POST.get('payment_date')
            
            if not all([amount, month, year]):
                return JsonResponse({
                    'success': False,
                    'message': 'Amount, month, and year are required'
                })
            
            try:
                amount = float(amount)
                month = int(month)
                year = int(year)
                
                if month < 1 or month > 12:
                    return JsonResponse({
                        'success': False,
                        'message': 'Month must be between 1 and 12'
                    })
                
                if amount <= 0:
                    return JsonResponse({
                        'success': False,
                        'message': 'Amount must be greater than 0'
                    })
            except ValueError:
                return JsonResponse({
                    'success': False,
                    'message': 'Invalid amount, month, or year format'
                })
            
            payment_service = PaymentTrackingService()
            result = payment_service.add_payment(
                user_id=user_id,
                amount=amount,
                month=month,
                year=year,
                description=description,
                payment_date=payment_date
            )
            
            if result['success']:
                return JsonResponse({
                    'success': True,
                    'message': 'Payment recorded successfully',
                    'payment_id': result['payment_id']
                })
            else:
                return JsonResponse({
                    'success': False,
                    'message': result.get('error', 'Failed to record payment')
                })
        
        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': f'Error recording payment: {str(e)}'
            })

class PaymentListView(View):
    def get(self, request):
        if not request.session.get('username'):
            return redirect('power_user:signin')
        
        user_id = request.session.get('user_id', request.session.get('username'))
        year = request.GET.get('year')
        
        payment_service = PaymentTrackingService()
        
        result = payment_service.get_user_payments(user_id, limit=100)
        payments = result.get('payments', []) if result['success'] else []
        
        summary_result = payment_service.get_payment_summary(user_id, year=year)
        summary = {
            'total_amount': summary_result.get('total_amount', 0),
            'payment_count': summary_result.get('payment_count', 0),
            'monthly_breakdown': summary_result.get('monthly_breakdown', {})
        } if summary_result['success'] else {'total_amount': 0, 'payment_count': 0, 'monthly_breakdown': {}}
        
        context = {
            'payments': payments,
            'summary': summary,
            'selected_year': year
        }
        
        return render(request, 'power_backup/payment_list.html', context)

class DeletePaymentView(View):
    def post(self, request):
        if not request.session.get('username'):
            return JsonResponse({'success': False, 'message': 'Authentication required'})
        
        try:
            payment_id = request.POST.get('payment_id')
            
            if not payment_id:
                return JsonResponse({
                    'success': False,
                    'message': 'Payment ID is required'
                })
            
            payment_service = PaymentTrackingService()
            result = payment_service.delete_payment(payment_id)
            
            if result['success']:
                return JsonResponse({
                    'success': True,
                    'message': 'Payment deleted successfully'
                })
            else:
                return JsonResponse({
                    'success': False,
                    'message': result.get('error', 'Failed to delete payment')
                })
        
        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': f'Error deleting payment: {str(e)}'
            })

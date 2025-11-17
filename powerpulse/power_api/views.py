from django.http import JsonResponse
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from power_data.services import ReadingService, IoTDataService
from power_alert.services import AlertDynamoDBService
from power_backup.services import S3BackupService, BackupDynamoDBService
import json


@method_decorator(csrf_exempt, name='dispatch')
class APIReadingsView(View):
    """
    REST API for energy readings
    POST: Create new reading
    GET: Get readings by device
    """
    
    def post(self, request):
        """Create a new energy reading"""
        try:
            data = json.loads(request.body)
            
            device_id = data.get('device_id')
            energy_type = data.get('energy_type')
            value = data.get('value')
            unit = data.get('unit', 'kWh')
            
            if not all([device_id, energy_type, value]):
                return JsonResponse({
                    'success': False,
                    'error': 'Missing required fields: device_id, energy_type, value'
                }, status=400)
            
            reading_service = ReadingService()
            result = reading_service.store_reading(device_id, energy_type, value, unit)
            
            if result['success']:
                # Publish to IoT if successful
                iot_service = IoTDataService()
                iot_service.publish_reading(device_id, energy_type, value, unit)
                
                return JsonResponse({
                    'success': True,
                    'reading': result['reading']
                }, status=201)
            else:
                return JsonResponse({
                    'success': False,
                    'error': result.get('error', 'Failed to store reading')
                }, status=500)
        
        except json.JSONDecodeError:
            return JsonResponse({
                'success': False,
                'error': 'Invalid JSON'
            }, status=400)
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)
    
    def get(self, request):
        """Get readings for a device"""
        try:
            device_id = request.GET.get('device_id')
            limit = int(request.GET.get('limit', 100))
            
            if not device_id:
                return JsonResponse({
                    'success': False,
                    'error': 'device_id parameter is required'
                }, status=400)
            
            from powerpulse_core.utils import get_current_timestamp
            current_time = get_current_timestamp()
            start_time = current_time - (7 * 24 * 60 * 60)  # Last 7 days
            
            reading_service = ReadingService()
            result = reading_service.get_readings_by_device(device_id, start_time, current_time, limit)
            
            if result['success']:
                return JsonResponse({
                    'success': True,
                    'readings': result['readings'],
                    'count': len(result['readings'])
                })
            else:
                return JsonResponse({
                    'success': False,
                    'error': result.get('error', 'Failed to fetch readings')
                }, status=500)
        
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)


@method_decorator(csrf_exempt, name='dispatch')
class APIAlertsView(View):
    """
    REST API for alerts
    POST: Create new alert
    GET: Get alerts for user
    """
    
    def post(self, request):
        """Create a new alert"""
        try:
            data = json.loads(request.body)
            
            user_id = data.get('user_id')
            alert_type = data.get('type', 'threshold')
            message = data.get('message')
            severity = data.get('severity', 'medium')
            metadata = data.get('metadata', {})
            
            if not all([user_id, message]):
                return JsonResponse({
                    'success': False,
                    'error': 'Missing required fields: user_id, message'
                }, status=400)
            
            alert_service = AlertDynamoDBService()
            result = alert_service.create_alert(user_id, alert_type, message, severity, metadata)
            
            if result['success']:
                return JsonResponse({
                    'success': True,
                    'alert': result['alert']
                }, status=201)
            else:
                return JsonResponse({
                    'success': False,
                    'error': result.get('error', 'Failed to create alert')
                }, status=500)
        
        except json.JSONDecodeError:
            return JsonResponse({
                'success': False,
                'error': 'Invalid JSON'
            }, status=400)
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)
    
    def get(self, request):
        """Get alerts for a user"""
        try:
            user_id = request.GET.get('user_id')
            limit = int(request.GET.get('limit', 50))
            
            if not user_id:
                return JsonResponse({
                    'success': False,
                    'error': 'user_id parameter is required'
                }, status=400)
            
            alert_service = AlertDynamoDBService()
            result = alert_service.get_user_alerts(user_id, limit)
            
            if result['success']:
                return JsonResponse({
                    'success': True,
                    'alerts': result['alerts'],
                    'count': len(result['alerts'])
                })
            else:
                return JsonResponse({
                    'success': False,
                    'error': result.get('error', 'Failed to fetch alerts')
                }, status=500)
        
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)


@method_decorator(csrf_exempt, name='dispatch')
class APIBackupsView(View):
    """
    REST API for backups
    POST: Create new backup
    GET: List backups
    """
    
    def post(self, request):
        """Create a new backup"""
        try:
            data = json.loads(request.body)
            
            backup_type = data.get('type', 'readings')
            backup_data = data.get('data', {})
            
            if not backup_data:
                return JsonResponse({
                    'success': False,
                    'error': 'data field is required'
                }, status=400)
            
            s3_service = S3BackupService()
            result = s3_service.upload_backup(backup_data, backup_type)
            
            if result['success']:
                # Log to DynamoDB
                db_service = BackupDynamoDBService()
                size = len(json.dumps(backup_data))
                db_service.log_backup(
                    backup_id=result['backup_id'],
                    backup_type=backup_type,
                    s3_key=result['s3_key'],
                    size=size,
                    status='success'
                )
                
                return JsonResponse({
                    'success': True,
                    'backup_id': result['backup_id'],
                    's3_key': result['s3_key']
                }, status=201)
            else:
                return JsonResponse({
                    'success': False,
                    'error': result.get('error', 'Failed to create backup')
                }, status=500)
        
        except json.JSONDecodeError:
            return JsonResponse({
                'success': False,
                'error': 'Invalid JSON'
            }, status=400)
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)
    
    def get(self, request):
        """List backups"""
        try:
            backup_type = request.GET.get('type', 'readings')
            max_keys = int(request.GET.get('max_keys', 100))
            
            s3_service = S3BackupService()
            result = s3_service.list_backups(backup_type, max_keys)
            
            if result['success']:
                return JsonResponse({
                    'success': True,
                    'backups': result['backups'],
                    'count': len(result['backups'])
                })
            else:
                return JsonResponse({
                    'success': False,
                    'error': result.get('error', 'Failed to list backups')
                }, status=500)
        
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)


class APIHealthView(View):
    """Health check endpoint for monitoring"""
    
    def get(self, request):
        """Return health status"""
        try:
            # Basic health check
            from django.conf import settings
            
            health_status = {
                'status': 'healthy',
                'version': '1.0.0',
                'timestamp': __import__('time').time(),
                'services': {
                    'aws_region': settings.AWS_REGION,
                    'dynamodb_tables': len(settings.DYNAMODB_TABLES),
                    's3_configured': bool(settings.S3_BUCKET_NAME),
                }
            }
            
            return JsonResponse(health_status)
        
        except Exception as e:
            return JsonResponse({
                'status': 'unhealthy',
                'error': str(e)
            }, status=500)


class APIDocsView(View):
    """API documentation endpoint"""
    
    def get(self, request):
        """Return API documentation as HTML or JSON"""
        # Check if client prefers JSON
        accept_header = request.META.get('HTTP_ACCEPT', '')
        
        # If requesting JSON explicitly, return JSON docs
        if 'application/json' in accept_header and 'text/html' not in accept_header:
            docs = {
                'api_version': '1.0.0',
                'endpoints': {
                    '/api/readings/': {
                        'methods': ['GET', 'POST'],
                        'description': 'Manage energy readings',
                        'post_fields': ['device_id', 'energy_type', 'value', 'unit'],
                        'get_params': ['device_id', 'limit']
                    },
                    '/api/alerts/': {
                        'methods': ['GET', 'POST'],
                        'description': 'Manage alerts',
                        'post_fields': ['user_id', 'type', 'message', 'severity', 'metadata'],
                        'get_params': ['user_id', 'limit']
                    },
                    '/api/backups/': {
                        'methods': ['GET', 'POST'],
                        'description': 'Manage backups',
                        'post_fields': ['type', 'data'],
                        'get_params': ['type', 'max_keys']
                    },
                    '/api/health/': {
                        'methods': ['GET'],
                        'description': 'Health check endpoint'
                    },
                    '/api/docs/': {
                        'methods': ['GET'],
                        'description': 'API documentation'
                    }
                },
                'authentication': 'API Key required (coming soon)',
                'base_url': request.build_absolute_uri('/api/')
            }
            return JsonResponse(docs, json_dumps_params={'indent': 2})
        
        # Default: render HTML documentation
        from django.shortcuts import render
        return render(request, 'power_api/docs.html')

from django.shortcuts import render, redirect
from django.views import View
from django.http import JsonResponse
from .services import AlertDynamoDBService
from powerpulse_core.utils import format_timestamp, sanitize_dynamodb_item

class AlertsListView(View):
    def get(self, request):
        if not request.session.get('username'):
            return redirect('power_user:signin')
        
        user_id = request.session.get('user_id') or request.session.get('username') or 'default-user'
        user_id = str(user_id)
        
        alert_service = AlertDynamoDBService()
        result = alert_service.get_user_alerts(user_id)
        
        context = {
            'alerts': result.get('alerts', []) if result['success'] else []
        }
        
        return render(request, 'power_alert/alerts_list.html', context)

class CreateAlertView(View):
    def post(self, request):
        user_id = request.POST.get('user_id') or request.session.get('user_id') or request.session.get('username') or 'default-user'
        user_id = str(user_id)
        
        alert_type = request.POST.get('type', 'threshold')
        message = request.POST.get('message')
        severity = request.POST.get('severity', 'medium')
        
        user_preferences = None
        if request.session.get('user_email'):
            user_preferences = {'email': request.session.get('user_email')}
        
        alert_db_service = AlertDynamoDBService()
        result = alert_db_service.create_alert(
            user_id=user_id,
            alert_type=alert_type,
            message=message,
            severity=severity,
            send_notification=True,
            user_preferences=user_preferences
        )
        
        return JsonResponse(result)

class ProcessAlertsView(View):
    def post(self, request):
        from .notification_service import SQSNotificationService
        
        sqs_service = SQSNotificationService()
        result = sqs_service.receive_alerts()
        
        processed = []
        if result['success']:
            for message in result.get('messages', []):
                processed.append(message['MessageId'])
                sqs_service.delete_alert(message['ReceiptHandle'])
        
        return JsonResponse({'success': True, 'processed_count': len(processed)})

class ManageAlertsView(View):
    """Alert management interface"""
    def get(self, request):
        username = request.session.get('username')
        if not username:
            return redirect('power_user:signin')
        
        user_id = request.session.get('user_id') or username or 'default-user'
        user_id = str(user_id)
        
        alerts = []
        try:
            alert_service = AlertDynamoDBService()
            result = alert_service.get_user_alerts(user_id)
            if result.get('success'):
                raw_alerts = result.get('alerts', [])
                formatted_alerts = []
                for alert in raw_alerts:
                    sanitized = sanitize_dynamodb_item(alert)
                    if 'created_at' in sanitized:
                        sanitized['formatted_time'] = format_timestamp(sanitized['created_at'])
                    formatted_alerts.append(sanitized)
                alerts = formatted_alerts
        except Exception:
            from django.contrib import messages
            messages.info(request, 'Alert history unavailable. You can still create new alerts.')
        
        context = {
            'alerts': alerts,
            'user_id': user_id,
            'username': username
        }
        return render(request, 'power_alert/manage.html', context)
    
    def post(self, request):
        username = request.session.get('username')
        if not username:
            from django.contrib import messages
            messages.error(request, 'Please log in to create alerts')
            return redirect('power_user:signin')
        
        user_id = request.session.get('user_id') or username or 'default-user'
        user_id = str(user_id)
        
        device_id = request.POST.get('device_id')
        threshold = request.POST.get('threshold')
        energy_type = request.POST.get('energy_type', 'electricity')
        
        from django.contrib import messages
        
        try:
            user_preferences = None
            if request.session.get('email'):
                user_preferences = {'email': request.session.get('email')}
            
            alert_service = AlertDynamoDBService()
            result = alert_service.create_alert(
                user_id=user_id,
                alert_type='threshold',
                message=f'Alert for {device_id}: {energy_type} threshold set to {threshold} kWh',
                severity='medium',
                metadata={'device_id': device_id, 'threshold': threshold, 'energy_type': energy_type},
                send_notification=True,
                user_preferences=user_preferences
            )
            
            if result.get('success'):
                notification_status = ''
                if result.get('notifications'):
                    if result['notifications'].get('sns', {}).get('success'):
                        notification_status = ' (Email notification sent)'
                    elif result['notifications'].get('sqs', {}).get('success'):
                        notification_status = ' (Queued for notification)'
                messages.success(request, f'Alert threshold created: {threshold} kWh for {device_id}{notification_status}')
            else:
                messages.warning(request, f'Alert configured locally but not saved to database: {result.get("error")}')
        except Exception:
            messages.warning(request, f'Alert configured: {threshold} kWh for {device_id}. Note: Database unavailable.')
        
        return redirect('power_alert:manage')

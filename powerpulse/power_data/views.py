from django.shortcuts import render, redirect
from django.views import View
from django.http import JsonResponse
from django.contrib import messages
from decimal import Decimal
import requests
from django.conf import settings
import boto3
import json

from .services import ReadingService
from .iot_service import IoTCoreService
from powerpulse_core.utils import (
    get_current_timestamp,
    format_timestamp,
    sanitize_dynamodb_item
)

#API_BASE = settings.REPORT_API_BASE 
lambda_client = boto3.client("lambda", region_name="us-east-1")

class IngestReadingView(View):
    """API endpoint to ingest new readings"""
    def post(self, request):
        device_id = request.POST.get('device_id')
        energy_type = request.POST.get('energy_type')
        value = request.POST.get('value')
        unit = request.POST.get('unit', 'kWh')

        reading_service = ReadingService()
        result = reading_service.store_reading(device_id, energy_type, value, unit)

        if result['success']:
            iot_service = IoTCoreService()
            iot_result = iot_service.publish_reading(
                device_id=device_id,
                reading_data={
                    'energy_type': energy_type,
                    'value': float(value),
                    'unit': unit,
                    'reading_id': result['reading'].get('reading_id')
                }
            )

            if iot_result.get('success'):
                result['iot_published'] = True
                result['iot_topic'] = iot_result.get('topic')

        return JsonResponse(result)


class ReadingsListView(View):
    """Displays list of readings for a given device"""
    def get(self, request):
        if not request.session.get('username'):
            return redirect('power_user:signin')

        device_id = request.GET.get('device_id', 'device-001')

        current_time = get_current_timestamp()
        start_time = current_time - (7 * 24 * 60 * 60)  # last 7 days

        reading_service = ReadingService()
        result = reading_service.get_readings_by_device(device_id, start_time, current_time)

        available_devices = ['device-001', 'device-002', 'device-003']

        readings = []
        for reading in result.get('readings', []):
            sanitized = sanitize_dynamodb_item(reading)
            if 'timestamp' in sanitized:
                sanitized['formatted_time'] = format_timestamp(sanitized['timestamp'])
            readings.append(sanitized)

        context = {
            'readings': readings,
            'device_id': device_id,
            'available_devices': available_devices,
            'warning': result.get('warning'),
            'error': result.get('error') if not result.get('success') else None
        }

        return render(request, 'power_data/readings.html', context)


class IoTDevicesView(View):
    """Manage IoT devices list"""
    def get(self, request):
        if not request.session.get('username'):
            return redirect('power_user:signin')

        # default mock devices
        if 'devices' not in request.session:
            request.session['devices'] = [
                {'device_id': 'device-001', 'name': 'Main Building', 'type': 'electricity', 'status': 'active'},
                {'device_id': 'device-002', 'name': 'Gas Meter', 'type': 'gas', 'status': 'active'},
                {'device_id': 'device-003', 'name': 'Steam Plant', 'type': 'steam', 'status': 'inactive'},
            ]

        context = {
            'devices': request.session.get('devices', []),
            # Pass API URL to template
            'report_api_url': settings.REPORT_API_URL
        }

        return render(request, 'power_data/devices.html', context)


class SimulateReadingView(View):
    """Simulate IoT data and trigger SNS email"""
    def get(self, request):
        if not request.session.get('username'):
            return redirect('power_user:signin')
        return render(request, 'power_data/simulate.html')

    def post(self, request):
        device_id = request.POST.get('device_id', 'device-001')
        energy_type = request.POST.get('energy_type', 'electricity')
        value = Decimal(str(request.POST.get('value', 100)))

        reading_service = ReadingService()
        result = reading_service.store_reading(device_id, energy_type, value)

        if result['success']:
            iot_service = IoTCoreService()
            iot_result = iot_service.publish_reading(
                device_id=device_id,
                reading_data={
                    'energy_type': energy_type,
                    'value': float(value),
                    'unit': 'kWh',
                    'reading_id': result['reading'].get('reading_id')
                }
            )

            if result.get('warning'):
                messages.warning(request, f'Reading created: {value} kWh for {device_id}. Note: {result["warning"]}')
            else:
                msg = f'Reading saved: {value} kWh for {device_id}'
                if iot_result.get('success'):
                    msg += ' (Streamed to IoT Core)'
                messages.success(request, msg)

            messages.info(request, 'Notification sent to your registered Email.')

        else:
            messages.error(request, f'Failed to save reading: {result.get("error")}')

        return redirect('power_data:simulate')


class UpdateDeviceSettingsView(View):
    """Update IoT device metadata (session-based)"""
    def post(self, request):
        if not request.session.get('username'):
            return JsonResponse({'success': False, 'message': 'Authentication required'})

        try:
            device_id = request.POST.get('device_id')
            name = request.POST.get('device_name')
            type_ = request.POST.get('device_type')
            status = request.POST.get('device_status')

            devices = request.session.get('devices', [])
            found = False

            for dev in devices:
                if dev["device_id"] == device_id:
                    dev["name"] = name
                    dev["type"] = type_
                    dev["status"] = status
                    found = True
                    break

            if not found:
                return JsonResponse({'success': False, 'message': 'Device not found'})

            request.session['devices'] = devices
            request.session.modified = True

            return JsonResponse({'success': True, 'message': 'Device updated'})

        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)})


# --------------------------------------------------------------------
#  UPDATED VIEW → Generate report by invoking Lambda directly
# --------------------------------------------------------------------

class GenerateReportView(View):
    def post(self, request):
        user_id = request.session.get('user_id')  # <- must exist
        if not user_id:
            messages.error(request, "User session expired.")
            return redirect('power_data:devices')

        payload = {"user_id": user_id, "report_type": "csv"}
        url = f"{settings.REPORT_API_URL}/generate-report"
        try:
            resp = requests.post(url, json=payload, timeout=60)
            resp.raise_for_status()
            data = resp.json()
            report_url = data.get("report_url")
            if report_url:
                request.session['last_report_url'] = report_url
                messages.success(request, "Report ready — click to download.")
            else:
                messages.error(request, "Report generation failed.")
        except Exception as e:
            messages.error(request, f"API call failed: {str(e)}")

        return redirect('power_data:devices')

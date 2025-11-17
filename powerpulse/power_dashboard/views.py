from django.shortcuts import render, redirect
from django.views import View
from .services import DashboardService
from powerpulse_core.utils import get_current_timestamp

class HomeView(View):
    def get(self, request):
        if request.session.get('username'):
            return redirect('power_dashboard:index')
        return render(request, 'home.html')

class DashboardIndexView(View):
    def get(self, request):
        if not request.session.get('username'):
            return redirect('power_user:signin')

        device_id = request.GET.get('device_id', 'device-001')
        user_id = request.session.get('user_id') or request.session.get('username') or 'default-user'
        user_id = str(user_id)

        dashboard_service = DashboardService()

        current_time = get_current_timestamp()
        start_time = current_time - (30 * 24 * 60 * 60)  

        
        overall_stats = dashboard_service.get_overall_statistics(user_id, start_time, current_time)
        alerts_result = dashboard_service.get_user_alerts(user_id, limit=10)
        readings_result = dashboard_service.get_recent_readings(user_id, limit=50)

        context = {
            'readings': readings_result.get('readings', []),
            'summary': overall_stats.get('summary', {}),
            'alerts': alerts_result.get('alerts', []),
            'alert_count': alerts_result.get('alert_count', 0),
            'device_id': device_id
        }

        return render(request, 'power_dashboard/index.html', context)



class EnergyAnalyticsView(View):
    def get(self, request):
        if not request.session.get('username'):
            return redirect('power_user:signin')

        device_id = request.GET.get('device_id', 'default-device')
        energy_type = request.GET.get('energy_type', 'electricity')

        context = {
            'device_id': device_id,
            'energy_type': energy_type
        }

        return render(request, 'power_dashboard/analytics.html', context)

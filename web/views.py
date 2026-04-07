from django.shortcuts import render

# Create your views here.
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
import requests


@login_required
def reports_page(request):
    return render(request, 'web/reports.html')

@login_required
def dashboard_pro(request):
    """Professional dashboard with sidebar and dynamic content."""
    return render(request, 'web/dashboard_pro.html')

@login_required
def dashboard(request):
    # Get the JWT token from the session (or you could pass it via request header)
    token = request.session.get('access_token', None)
    # if not token:
    #     # Optionally, you could fetch a token using the user's credentials
    #     # For now, we'll just redirect to login or show a message.
    #     return render(request, 'web/no_token.html')

    headers = {'Authorization': f'Bearer {token}'}
    response = requests.get('http://127.0.0.1:8000/api/dashboard/owner/', headers=headers)
    if response.status_code == 200:
        data = response.json()
    else:
        data = {'error': 'Could not fetch data'}

    return render(request, 'web/dashboard.html', {'data': data})
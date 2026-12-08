import time
from datetime import date, timedelta
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from apps.core.models import Site, User
from apps.work.models import WorkOrder

client = APIClient(HTTP_HOST="localhost")
client.force_authenticate(User.objects.get(email="responsable@demo.gmao"))
sfx = Site.objects.get(code="SFX").pk
today = date.today(); monday = today - timedelta(days=today.weekday())
wo = WorkOrder.objects.filter(base_state="APPROVED").order_by("code").first()
day = monday + timedelta(days=8)
urls = [
    "/api/v1/work-orders/?page_size=25", "/api/v1/work-orders/?page_size=100",
    "/api/v1/work-requests/?page_size=50", "/api/v1/employees/?page_size=100",
    "/api/v1/assets/?page_size=100", "/api/v1/items/?page_size=100",
    "/api/v1/purchase-orders/?page_size=50", "/api/v1/purchase-requests/?page_size=50",
    "/api/v1/stock-lines/?page_size=100", "/api/v1/pm-plans/?page_size=100",
    "/api/v1/pm-plans/forecast/", "/api/v1/supplier-rankings/",
    f"/api/v1/planning/backlog/?site={sfx}",
    f"/api/v1/planning/events/?site={sfx}&from={monday}&to={monday + timedelta(days=6)}",
    f"/api/v1/planning/load-capacity/?site={sfx}&from={monday}&weeks=4",
    f"/api/v1/planning/candidates/?work_order={wo.pk}&start={day}T08:00:00%2B01:00&end={day}T10:00:00%2B01:00",
    "/api/v1/dashboard/",
]
for url in urls:
    with CaptureQueriesContext(connection) as ctx:
        start = time.perf_counter()
        response = client.get(url)
        elapsed = (time.perf_counter() - start) * 1000
    print(f"QRY|{response.status_code}|{len(ctx.captured_queries)}|{elapsed:.0f}|{url.split('?')[0]}|{url.split('?')[1] if '?' in url else ''}")

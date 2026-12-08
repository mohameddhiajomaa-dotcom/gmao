"""Essai de bout en bout du lot 13.2 : astreintes, règle 16, widget, droits."""

import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "http://localhost:8000"
VITE = "http://localhost:5173"
PASSWORD = "Demo-2026!"
results = []


def check(label, ok, detail=""):
    results.append(bool(ok))
    print(("OK   " if ok else "FAIL ") + label + (f" — {detail}" if detail and not ok else ""))


def call(method, path, token=None, body=None, base=API):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(base + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request) as response:
            raw = response.read()
            return response.status, (json.loads(raw) if raw and raw[:1] in b"[{" else raw.decode())
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            return error.code, json.loads(raw)
        except ValueError:
            return error.code, raw.decode()


def login(email):
    status, body = call("POST", "/api/v1/auth/login/", body={"email": email, "password": PASSWORD})
    assert status == 200, (email, status, body)
    return body["access"]


status, html = call("GET", "/on-call", base=VITE)
check("Vite sert /on-call", status == 200 and '<div id="root"' in html, str(status))
status, _ = call("GET", "/src/features/calendars/OnCallPage.tsx", base=VITE)
check("Vite compile la page Astreintes", status == 200)

manager = login("responsable@demo.gmao")
technician = login("technicien@demo.gmao")
requester = login("demandeur@demo.gmao")

status, current = call("GET", "/api/v1/on-call-shifts/current/", manager)
check("astreinte en cours sur chaque site", status == 200 and all(row["shift"] for row in current), str(current)[:200])
sfx = next(row for row in current if row["site_code"] == "SFX")

status, mine = call("GET", "/api/v1/on-call-shifts/current/", technician)
check("le technicien voit l'astreinte en cours", status == 200 and len(mine) >= 1, str(status))
status, _ = call("POST", "/api/v1/on-call-shifts/generate/", technician, {
    "site": sfx["site"], "employees": [sfx["shift"]["employee"]], "start": "2030-01-07", "turns": 1,
})
check("le technicien ne génère pas de planning", status == 403, str(status))
status, widget = call("GET", "/api/v1/dashboard/widgets/on_call/", technician)
check("widget Astreinte rempli", status == 200 and widget["total"] >= 1, str(widget)[:200])
status, home = call("GET", "/api/v1/dashboard/", technician)
codes = [row["code"] for row in home["widgets"] if row["visible"]]
check("le widget est sur l'accueil du technicien", "on_call" in codes, str(codes))

# Règle 16 à des instants choisis, dans une transaction annulée (aucune trace).
script = r'''
from datetime import datetime, time, timedelta
from unittest import mock
from zoneinfo import ZoneInfo
from django.db import transaction
from django.utils import timezone
from apps.assets.models import Asset
from apps.core.models import User
from apps.people.models import Holiday
from apps.work.services.requests import create_request
tz = ZoneInfo("Africa/Tunis")
today = timezone.localdate()
def next_day(weekday):
    day = today + timedelta(days=1)
    while day.weekday() != weekday or Holiday.objects.filter(day=day).exists():
        day += timedelta(days=1)
    return day
user = User.objects.get(email="demandeur@demo.gmao")
machine = Asset.objects.filter(site__code="SFX", node_type="MACHINE").order_by("code").first()
with transaction.atomic():
    for label, moment in (("dimanche", datetime.combine(next_day(6), time(10), tzinfo=tz)),
                          ("lundi", datetime.combine(next_day(0), time(6), tzinfo=tz))):
        with mock.patch("apps.work.services.requests.timezone.now", return_value=moment):
            request = create_request(user=user, asset=machine, title="Essai règle 16", urgency="URGENT")
        name = request.alert_employee.full_name if request.alert_employee else ""
        print(f"RULE16|{label}|{request.alert_mode}|{name}|{request.alert_phone}")
    transaction.set_rollback(True)
'''
output = subprocess.run(
    ["docker", "compose", "exec", "-T", "backend", "python", "manage.py", "shell"],
    input=script, capture_output=True, text=True, encoding="utf-8",
).stdout
rows = {line.split("|")[1]: line.split("|")[2:] for line in output.splitlines() if line.startswith("RULE16|")}
check("dimanche 10 h, personne en poste : astreinte prévenue", rows.get("dimanche", [""])[0] == "ON_CALL" and rows["dimanche"][2], str(rows))
check("lundi 6 h, équipe du matin en poste : équipe prévenue", rows.get("lundi", [""])[0] == "ON_SHIFT", str(rows))

# Une vraie DI urgente par l'API : le message correspond à la situation du moment.
status, machines = call("GET", "/api/v1/assets/?search=PR-630&page_size=5", requester)
machine = machines["results"][0]
status, created = call("POST", "/api/v1/work-requests/", requester, {
    "asset": machine["id"], "title": "Essai de bout en bout (règle 16)", "urgency": "URGENT",
})
notice = created.get("on_call_notice") if status == 201 else None
check("la DI urgente renvoie qui a été prévenu", status == 201 and notice and notice["mode"] in ("ON_SHIFT", "ON_CALL", "MANAGERS"), str(created)[:200])
if notice and notice["mode"] == "ON_CALL":
    check("c'est la personne d'astreinte de Sfax", notice["name"] == sfx["shift"]["employee_name"], str(notice))
status, _ = call("POST", f"/api/v1/work-requests/{created['id']}/cancel/", requester)
check("DI d'essai annulée", status == 200, str(status))

print(f"{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)

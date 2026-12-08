"""Essai de bout en bout du lot 17 : backlog, événements, candidats, dépôt, charge, droits."""

import json
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta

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


status, html = call("GET", "/planning", base=VITE)
check("Vite sert /planning", status == 200 and '<div id="root"' in html, str(status))

planner = login("methodes@demo.gmao")
leader = login("chef.equipe@demo.gmao")
technician = login("technicien@demo.gmao")
status, me = call("GET", "/api/v1/me/", planner)
sfx = next(site["id"] for site in me["sites"] if site["code"] == "SFX")

status, backlog = call("GET", f"/api/v1/planning/backlog/?site={sfx}", planner)
check("backlog de Sfax", status == 200 and len(backlog) >= 3, str(status))
today = date.today()
monday = today - timedelta(days=today.weekday())
sunday = monday + timedelta(days=6)
status, events = call("GET", f"/api/v1/planning/events/?site={sfx}&from={monday}&to={sunday}", planner)
check("événements de la semaine", status == 200 and len(events["resources"]) >= 5
      and len(events["assignments"]) >= 3, f"{len(events.get('resources', []))} / {len(events.get('assignments', []))}")
status, load = call("GET", f"/api/v1/planning/load-capacity/?site={sfx}&from={monday}&weeks=4", planner)
check("charge et capacité sur 4 semaines", status == 200 and len(load["weeks"]) == 4
      and any(float(row["capacity"]) > 0 for row in load["rows"]), str(status))
status, reassign = call("GET", f"/api/v1/planning/to-reassign/?site={sfx}", planner)
check("une affectation à réaffecter", status == 200 and len(reassign) >= 1, str(reassign)[:150])

target = backlog[0]
day = today + timedelta(days=1)
while day.weekday() >= 5:
    day += timedelta(days=1)
start, end = f"{day}T14:00:00%2B01:00", f"{day}T16:00:00%2B01:00"
status, rows = call("GET", f"/api/v1/planning/candidates/?work_order={target['id']}&start={start}&end={end}", planner)
check("candidats triés (conditions remplies d'abord)", status == 200 and rows
      and [row["ok"] for row in rows] == sorted((row["ok"] for row in rows), reverse=True), str(status))

script = f'''
from django.db import transaction
from rest_framework.test import APIClient
from apps.core.models import User
from apps.work.models import WorkOrder
client = APIClient(HTTP_HOST="localhost")
client.force_authenticate(User.objects.get(email="methodes@demo.gmao"))
with transaction.atomic():
    employee = "{next((row['employee'] for row in rows if row['ok']), rows[0]['employee'])}"
    response = client.post("/api/v1/planning/assignments/", {{"work_order": "{target['id']}", "employee": employee,
        "start": "{day}T14:00:00+01:00", "end": "{day}T16:00:00+01:00", "override_reason": "essai"}}, format="json")
    print("DROP|", response.status_code)
    order = WorkOrder.objects.get(pk="{target['id']}")
    print("STATE|", order.base_state, order.planned_start is not None)
    moved = client.patch(f"/api/v1/planning/assignments/{{response.json()['assignment']['id']}}/",
        {{"start": "{day}T15:00:00+01:00", "end": "{day}T18:00:00+01:00"}}, format="json")
    print("MOVE|", moved.status_code, moved.json()["assignment"]["hours"])
    transaction.set_rollback(True)
'''
output = subprocess.run(
    ["docker", "compose", "exec", "-T", "backend", "python", "manage.py", "shell"],
    input=script, capture_output=True, text=True, encoding="utf-8",
).stdout
check("dépôt d'un OT du backlog (201)", "DROP| 201" in output, output[-400:])
check("l'OT passe « Planifié » avec ses dates", "STATE| PLANNED True" in output or "STATE| WAITING_PARTS True" in output, output[-400:])
check("déplacer et étirer le créneau", "MOVE| 200 3.00" in output, output[-400:])

status, _ = call("GET", f"/api/v1/planning/backlog/?site={sfx}", technician)
check("le technicien n'a pas de planning", status == 403, str(status))
status, team_events = call("GET", f"/api/v1/planning/events/?site={sfx}&from={monday}&to={sunday}", leader)
check("le chef d'équipe voit seulement son équipe", status == 200
      and 0 < len(team_events["resources"]) < len(events["resources"])
      and len({row["team_name"] for row in team_events["resources"]}) == 1, str(status))

print(f"{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)

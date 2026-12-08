"""Essai de bout en bout du lot 16.2 : prévisionnel, échéancier, routes, plans des modèles."""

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


def shell(script):
    return subprocess.run(
        ["docker", "compose", "exec", "-T", "backend", "python", "manage.py", "shell"],
        input=script, capture_output=True, text=True, encoding="utf-8",
    ).stdout


for path in ("/preventive/forecast", "/preventive/routes"):
    status, html = call("GET", path, base=VITE)
    check(f"Vite sert {path}", status == 200 and '<div id="root"' in html, str(status))

planner = login("methodes@demo.gmao")
technician = login("technicien@demo.gmao")

status, data = call("GET", "/api/v1/pm-plans/forecast/", planner)
check("prévisionnel sur 12 mois", status == 200 and len(data["months"]) == 12, str(status))
rate = data["summary"]["rate"]
check("taux de réalisation plausible", rate is not None and 75 <= rate <= 98, str(data["summary"]))
check("des échéances réalisées et projetées",
      {o["status"] for r in data["rows"] for o in r["occurrences"]} >= {"DONE", "FORECAST"})

status, routes = call("GET", "/api/v1/inspection-routes/", planner)
check("deux routes avec leurs arrêts", status == 200 and routes["count"] == 2
      and all(len(r["stops"]) >= 2 for r in routes["results"]), str(routes)[:200])
route = routes["results"][0]
status, plans = call("GET", f"/api/v1/pm-plans/?route={route['id']}", planner)
check("un plan hebdomadaire sur la route", status == 200 and plans["count"] == 1, str(plans)[:200])
plan = plans["results"][0]
status, schedule = call("GET", f"/api/v1/pm-plans/{plan['id']}/schedule/", planner)
check("échéancier : 5 prochaines échéances et historique",
      status == 200 and len(schedule["next"]) == 5 and len(schedule["history"]) >= 10, str(status))

status, generated = call("POST", f"/api/v1/pm-plans/{plan['id']}/generate/", planner)
check("« Générer maintenant » sur la route", status == 201, str(generated)[:150])
status, tasks = call("GET", f"/api/v1/work-orders/{generated['id']}/tasks/", planner)
tasks = tasks["results"] if isinstance(tasks, dict) else tasks
check("une série de tâches par arrêt",
      len(tasks) == 2 * len(route["stops"]) and tasks[0]["asset_code"] == route["stops"][0]["asset_code"],
      str([t.get("asset_code") for t in tasks]))
shell(f'''
from apps.work.models import WorkOrder
from apps.work.services import parts_stock
order = WorkOrder.objects.get(pk="{generated['id']}")
parts_stock.release(order, user=None)
order.delete()
''')

status, templates = call("GET", "/api/v1/machine-templates/?search=ROB-KR210", planner)
active = next(t for t in templates["results"] if t["status"] == "ACTIVE")
status, rows = call("GET", f"/api/v1/machine-templates/{active['id']}/pm-plans/", planner)
check("plans du modèle de robot", status == 200 and len(rows) == 2, str(rows)[:200])
status, _ = call("POST", f"/api/v1/machine-templates/{active['id']}/pm-plans/",
                 planner, {"job_plan": rows[0]["job_plan"], "trigger_type": "TIME",
                           "interval_value": 1, "interval_unit": "YEAR"})
check("modèle actif : plans non modifiables", status in (400, 409), str(status))

output = shell('''
from django.db import transaction
from apps.assets.models import MachineTemplate
from apps.assets.services import templates
from apps.core.models import Site
from apps.preventive.models import PMPlan
template = MachineTemplate.objects.get(code="CNV-RLX", status="ACTIVE")
site = Site.objects.get(code="SFX")
with transaction.atomic():
    machine = templates.instantiate(template, site=site, code="CV-E2E")
    print("PLANS|", PMPlan.objects.filter(asset=machine).count())
    transaction.set_rollback(True)
''')
check("une machine créée depuis le modèle reçoit ses plans", "PLANS| 1" in output, output[-300:])

status, _ = call("POST", "/api/v1/inspection-routes/", technician,
                 {"site": route["site"], "code": "RT-X", "name": "X", "location": route["location"], "stops": []})
check("le technicien ne crée pas de route", status == 403, str(status))
status, orders = call("GET", "/api/v1/work-orders/?page_size=1", planner)
check("environ 300 OT au total", orders["count"] >= 280, str(orders.get("count")))

print(f"{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)

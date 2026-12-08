"""Essai de bout en bout du lot 16.1 : gammes, plans, génération, réarmement, droits."""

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


status, html = call("GET", "/preventive/plans", base=VITE)
check("Vite sert /preventive/plans", status == 200 and '<div id="root"' in html, str(status))

planner = login("methodes@demo.gmao")
technician = login("technicien@demo.gmao")

status, gammes = call("GET", "/api/v1/job-plans/?page_size=50", planner)
check("20 gammes actives", status == 200 and sum(1 for g in gammes["results"] if g["status"] == "ACTIVE") == 20, str(gammes.get("count")))
status, plans = call("GET", "/api/v1/pm-plans/?page_size=200", planner)
check("plans préventifs avec échéance", status == 200 and plans["count"] >= 40 and all(p["next_due_date"] for p in plans["results"]), str(plans.get("count")))
check("des plans sur compteur", any(t["trigger_type"] == "METER" for p in plans["results"] for t in p["triggers"]))
status, orders = call("GET", "/api/v1/work-orders/?page_size=200", planner)
preventive = [row for row in orders["results"] if row.get("pm_plan_code")]
check("OT préventifs générés et approuvés", preventive and all(row["base_state"] == "APPROVED" for row in preventive), str(len(preventive)))
status, widget = call("GET", "/api/v1/dashboard/widgets/pm_this_week/", planner)
check("widget « PM de la semaine »", status == 200 and widget["total"] >= 1, str(widget.get("total")))

target = next(p for p in plans["results"] if p["open_work_orders"] == 0 and p["status"] == "ACTIVE")
status, generated = call("POST", f"/api/v1/pm-plans/{target['id']}/generate/", planner)
check("« Générer maintenant »", status == 201, str(generated)[:150])
status, wo = call("GET", f"/api/v1/work-orders/{generated['id']}/", planner)
check("l'OT porte le plan d'origine et ses tâches", wo["pm_plan_code"] == target["code"], str(wo.get("pm_plan_code")))
status, tasks = call("GET", f"/api/v1/work-orders/{generated['id']}/tasks/", planner)
tasks = tasks["results"] if isinstance(tasks, dict) else tasks
check("tâches de la gamme copiées", status == 200 and len(tasks) >= 1, str(status))
status, _ = call("POST", f"/api/v1/pm-plans/{target['id']}/suspend/", technician)
check("le technicien ne suspend pas un plan", status == 403, str(status))

# Réarmement par la clôture, dans une transaction annulée.
script = f'''
from django.db import transaction
from apps.preventive.models import PMPlan
from apps.preventive.services import generation
from apps.work.models import WorkOrder
plan = PMPlan.objects.get(pk="{target['id']}")
order = WorkOrder.objects.get(pk="{generated['id']}")
with transaction.atomic():
    before = plan.next_due_date
    generation.on_closed(order, None, "COMPLETED")
    plan.refresh_from_db()
    print("REARM|", plan.last_completed_on is not None, plan.next_due_date >= before)
    transaction.set_rollback(True)
'''
output = subprocess.run(
    ["docker", "compose", "exec", "-T", "backend", "python", "manage.py", "shell"],
    input=script, capture_output=True, text=True, encoding="utf-8",
).stdout
check("la clôture réarme le plan", "REARM| True True" in output, output[-300:])
# Nettoyage : kit libéré et OT d'essai supprimé (suppression logique).
script = f'''
from apps.work.models import WorkOrder
from apps.work.services import parts_stock
order = WorkOrder.objects.get(pk="{generated['id']}")
parts_stock.release(order, user=None)
order.delete()
print("DELETED")
'''
subprocess.run(["docker", "compose", "exec", "-T", "backend", "python", "manage.py", "shell"], input=script, capture_output=True, text=True, encoding="utf-8")

print(f"{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)

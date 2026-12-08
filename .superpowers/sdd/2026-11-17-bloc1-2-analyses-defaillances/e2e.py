"""Essai de bout en bout du bloc 1 : symptôme, à classer, classement, analyses."""

import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "http://localhost:8000"
VITE = "http://localhost:5173"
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
    status, body = call("POST", "/api/v1/auth/login/", body={"email": email, "password": "Demo-2026!"})
    assert status == 200, (email, status, body)
    return body["access"]


status, html = call("GET", "/failures/to-classify", base=VITE)
check("Vite sert /failures/to-classify", status == 200, str(status))
planner = login("methodes@demo.gmao")
technician = login("technicien@demo.gmao")
manager = login("responsable@demo.gmao")

status, symptoms = call("GET", "/api/v1/lookups/?domain=symptom&page_size=50", manager)
check("liste des symptômes (9)", status == 200 and symptoms["count"] == 9, str(symptoms.get("count")))
status, tree = call("GET", "/api/v1/failure-codes/tree/", manager)
leak = next(m for c in tree for m in c["children"] if m["code"] == "MEC-FUI")
check("synonymes de « Fuite (graisse, huile) »", "Dégagement d'huile" in leak["synonyms"], str(leak["synonyms"]))
status, queue = call("GET", "/api/v1/failures/to-classify/", planner)
check("file : trois défaillances à classer", status == 200 and queue["count"] == 3, str(queue.get("count")))
status, _ = call("GET", "/api/v1/failures/to-classify/", technician)
check("le technicien n'a pas la file", status == 403, str(status))
status, kpi = call("GET", "/api/v1/kpis/failures/", manager)
check("analyses : Pareto et taux", status == 200 and kpi["pareto"] and kpi["classified_rate"] is not None
      and kpi["to_classify"] >= 3, str(kpi)[:200])

target = queue["results"][0]
cause = leak["children"][0]
remedy = cause["children"][0]
script = f'''
from django.db import transaction
from rest_framework.test import APIClient
from apps.core.models import User
from apps.work.models import FailureCode
client = APIClient(HTTP_HOST="localhost")
client.force_authenticate(User.objects.get(email="methodes@demo.gmao"))
with transaction.atomic():
    response = client.post("/api/v1/work-orders/{target['id']}/classify-failure/", {{
        "failure_problem": "{leak['id']}", "failure_cause": "{cause['id']}",
        "failure_remedy": "{remedy['id']}", "add_synonym": True}}, format="json")
    print("CLASSIFY|", response.status_code, response.json().get("failure_to_classify"))
    print("SYNONYM|", {target['failure_observed']!r} in FailureCode.objects.get(pk="{leak['id']}").synonyms)
    transaction.set_rollback(True)
'''
output = subprocess.run(["docker", "compose", "exec", "-T", "backend", "python", "manage.py", "shell"],
                        input=script, capture_output=True, text=True, encoding="utf-8").stdout
check("classer une défaillance clôturée", "CLASSIFY| 200 False" in output, output[-300:])
check("le constat devient synonyme", "SYNONYM| True" in output, output[-300:])
print(f"{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)

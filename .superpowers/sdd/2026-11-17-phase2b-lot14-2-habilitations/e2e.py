"""Essai de bout en bout du lot 14.2 : habilitations, aptitude, alertes, règle 13, widget."""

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


status, html = call("GET", "/certifications", base=VITE)
check("Vite sert /certifications", status == 200 and '<div id="root"' in html, str(status))

manager = login("responsable@demo.gmao")
hr = login("rh@demo.gmao")
leader = login("chef.equipe@demo.gmao")
technician = login("technicien@demo.gmao")
direction = login("direction@demo.gmao")

status, renewals = call("GET", "/api/v1/certifications/renewals/?within=60", hr)
kinds = {row["kind"] for row in renewals} if status == 200 else set()
check("RH : habilitations et aptitudes à renouveler", status == 200 and kinds == {"CERTIFICATION", "MEDICAL_FITNESS"}, str(kinds))
check("une habilitation expirée", any(row["days_left"] < 0 for row in renewals))
status, widget = call("GET", "/api/v1/dashboard/widgets/expiring_certifications/", hr)
check("widget RH rempli", status == 200 and widget["total"] >= 7, str(widget.get("total")))
status, widget = call("GET", "/api/v1/dashboard/widgets/expiring_certifications/", technician)
check("widget du technicien (les siennes)", status == 200 and {row["title"] for row in widget["items"]} <= {"Amine Mansour"}, str(widget)[:200])

status, me = call("GET", "/api/v1/employees/me/", technician)
url = f"/api/v1/employees/{me['id']}/medical-fitness/"
check("aptitude : le chef d'équipe n'y a pas accès", call("GET", url, leader)[0] == 403)
check("aptitude : la direction n'y a pas accès", call("GET", url, direction)[0] in (403, 404))
status, fitness = call("GET", url, hr)
check("aptitude : les RH la lisent", status == 200 and fitness["status"] in ("FIT", "FIT_WITH_RESTRICTIONS"), str(fitness))

status, control = call("GET", "/api/v1/certification-types/control/", manager)
check("mode de contrôle : blocage par défaut", control == {"mode": "BLOCK"}, str(control))

# Règle 13 : l'OT exigeant B2V refuse un technicien sans B2V, puis le forçage motivé passe.
status, orders = call("GET", "/api/v1/work-orders/?page_size=200", manager)
target = None
for row in orders["results"]:
    if row.get("base_state") not in ("APPROVED", "PLANNED"):
        continue
    status, req = call("GET", f"/api/v1/work-orders/{row['id']}/requirements/", manager)
    if req.get("certification_types"):
        target = row
        break
check("un OT de démonstration exige une habilitation", target is not None)
status, trades = call("GET", "/api/v1/trades/", manager)
trade = next(t for t in trades["results"] if t["code"] == "MEC")
body = {"trade": trade["id"], "employee": me["id"], "planned_hours": "2", "headcount": 1}
assign_url = f"/api/v1/work-orders/{target['id']}/assignments/"
status, refused = call("POST", assign_url, manager, body)
check("affectation refusée (règle 13)", status == 400 and "employee" in refused.get("errors", {}), str(refused)[:200])
status, forced = call("POST", assign_url, manager, {**body, "override_reason": "Essai de bout en bout"})
check("forçage motivé accepté et historisé", status == 201 and forced["check_result"] == "OVERRIDDEN" and forced["overridden_by_name"], str(forced)[:200])
if status == 201:
    status, _ = call("DELETE", f"{assign_url}{forced['id']}/", manager)
    check("affectation d'essai supprimée", status == 204, str(status))

# Alertes : un passage de la tâche quotidienne dans une transaction annulée.
script = r'''
from django.db import transaction
from apps.people.services.certifications import send_alerts
with transaction.atomic():
    print("ALERTS|", send_alerts())
    transaction.set_rollback(True)
'''
output = subprocess.run(
    ["docker", "compose", "exec", "-T", "backend", "python", "manage.py", "shell"],
    input=script, capture_output=True, text=True, encoding="utf-8",
).stdout
sent = [int(line.split("|")[1]) for line in output.splitlines() if line.startswith("ALERTS|")]
check("la tâche d'alerte notifierait les échéances à 60 et 30 jours (expirée exclue)", sent and sent[0] >= 6, output[-300:])

print(f"{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)

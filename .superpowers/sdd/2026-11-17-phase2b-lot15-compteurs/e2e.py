"""Essai de bout en bout du lot 15 : compteurs, relevés, usage des composants, règle 19."""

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


status, _ = call("GET", "/src/features/meters/MetersTab.tsx", base=VITE)
check("Vite compile l'onglet Compteurs", status == 200)

manager = login("responsable@demo.gmao")
technician = login("technicien@demo.gmao")
requester = login("demandeur@demo.gmao")

status, assets = call("GET", "/api/v1/assets/?search=PR-400&page_size=5", manager)
press = next(row for row in assets["results"] if row["code"] == "PR-400")
status, meters = call("GET", f"/api/v1/meters/?asset={press['id']}", manager)
codes = sorted(row["code"] for row in meters["results"])
check("PR-400 : compteur d'heures et de coups", codes == ["CY", "H"], str(codes))
hours = next(row for row in meters["results"] if row["code"] == "H")
check("moyenne par jour calculée", hours["avg_daily_usage"] is not None and float(hours["avg_daily_usage"]) > 0)
status, readings = call("GET", f"/api/v1/meters/{hours['id']}/readings/", manager)
check("historique des relevés", status == 200 and len(readings) >= 30, str(len(readings)))

status, life = call("GET", f"/api/v1/assets/{press['id']}/component-life/", manager)
check("durée de vie des composants de PR-400", status == 200 and len(life) > 0, str(status))

status, widget = call("GET", "/api/v1/dashboard/widgets/component_life/", manager)
check("widget « Composants en fin de vie » rempli", status == 200 and widget["total"] >= 3, str(widget.get("total")))

before = float(hours["current_value"])
status, low = call("POST", f"/api/v1/meters/{hours['id']}/readings/", technician, {"value": str(before - 10)})
check("valeur plus basse refusée", status == 400 and "value" in low.get("errors", {}), str(low)[:150])
status, _ = call("POST", f"/api/v1/meters/{hours['id']}/readings/", requester, {"value": str(before + 5)})
check("le demandeur ne saisit pas de relevé", status == 403, str(status))

# Relevé du technicien et effet sur l'usage, dans une transaction annulée.
script = f'''
from decimal import Decimal
from django.db import transaction
from apps.assets.models import Asset, Meter
from apps.assets.services import meters
meter = Meter.objects.get(pk="{hours['id']}")
component = Asset.objects.filter(path__startswith=meter.asset.path, node_type="COMPONENT", expected_life_unit="HOURS").exclude(meters__meter_type="RUNNING_HOURS").order_by("code").first()
with transaction.atomic():
    before = component.usage_since_install
    meters.add_reading(meter, value=meter.current_value + Decimal(25))
    component.refresh_from_db()
    print("USAGE|", component.usage_since_install - before)
    transaction.set_rollback(True)
'''
output = subprocess.run(
    ["docker", "compose", "exec", "-T", "backend", "python", "manage.py", "shell"],
    input=script, capture_output=True, text=True, encoding="utf-8",
).stdout
delta = [line.split("|")[1].strip() for line in output.splitlines() if line.startswith("USAGE|")]
check("un relevé de 25 h ajoute 25 h à l'usage des composants", delta == ["25.0"], output[-300:])

print(f"{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)

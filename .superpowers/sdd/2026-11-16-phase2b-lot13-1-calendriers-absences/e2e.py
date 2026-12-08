"""Essai de bout en bout du lot 13.1 : calendriers, absences (règle 15), capacité, droits."""

import json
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


today = date.today()
first = today.replace(day=1)
last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)

status, html = call("GET", "/teams/schedules", base=VITE)
check("Vite sert /teams/schedules", status == 200 and '<div id="root"' in html, str(status))
status, module = call("GET", "/src/features/calendars/ShiftCalendarsPage.tsx", base=VITE)
check("Vite compile la page Équipes et régimes", status == 200)

manager = login("responsable@demo.gmao")
leader = login("chef.equipe@demo.gmao")
planner = login("methodes@demo.gmao")
technician = login("technicien@demo.gmao")
requester = login("demandeur@demo.gmao")

status, cals = call("GET", "/api/v1/work-calendars/?page_size=50", manager)
names = {row["name"]: row for row in cals["results"]}
check("4 calendriers de démonstration", {"Maintenance 2×8", "Couverture 3×8", "Journée Sfax", "Journée Sousse"} <= set(names), str(list(names)))
rotation = names["Maintenance 2×8"]
status, preview = call("GET", f"/api/v1/work-calendars/{rotation['id']}/preview/?from={first}&to={last}", manager)
check("vue du mois : deux équipes en rotation", status == 200 and len(preview["rows"]) == 2, str(preview)[:200])
if status == 200 and len(preview["rows"]) == 2:
    a, b = preview["rows"]
    differ = any(x != y and "OFF" not in (x, y) and "HOLIDAY" not in (x, y) for x, y in zip(a["codes"], b["codes"]))
    check("les deux équipes ne sont pas au même poste", differ)

status, teams = call("GET", "/api/v1/teams/?page_size=50", manager)
mec = next(row for row in teams["results"] if row["code"] == "EQ-MEC")
status, members = call("GET", f"/api/v1/employees/?team={mec['id']}&page_size=50", manager)
person = next(row for row in members["results"] if row["employee_number"] == "M0007")

status, orders = call("GET", "/api/v1/work-orders/?page_size=100", manager)
work_order = next(
    row for row in orders["results"]
    if row.get("base_state") in ("APPROVED", "PLANNED") and row["site"] == person["site"]
)
day = today + timedelta(days=20)
while day.weekday() >= 5:
    day += timedelta(days=1)
status, trades = call("GET", "/api/v1/trades/", manager)
trade = next(row for row in trades["results"] if row["code"] == "MEC")
status, assignment = call(
    "POST",
    f"/api/v1/work-orders/{work_order['id']}/assignments/",
    manager,
    {
        "trade": trade["id"],
        "employee": person["id"],
        "planned_hours": "4",
        "headcount": 1,
        "scheduled_start": f"{day}T08:00:00",
        "scheduled_end": f"{day}T12:00:00",
    },
)
check("le responsable planifie un créneau pour M0007", status == 201, str(assignment)[:200])

span = f"from={day - timedelta(days=1)}&to={day + timedelta(days=1)}"
status, before = call("GET", f"/api/v1/teams/{mec['id']}/capacity/?{span}", manager)
status, absence = call(
    "POST",
    "/api/v1/absences/",
    leader,
    {
        "employee": person["id"],
        "absence_type": "TRAINING",
        "starts_at": f"{day - timedelta(days=1)}T00:00:00",
        "ends_at": f"{day + timedelta(days=2)}T00:00:00",
        "comment": "",
    },
)
check("le chef d'équipe déclare l'absence d'un membre", status == 201, str(absence)[:200])
codes = [row["work_order_code"] for row in absence.get("to_reassign", [])] if status == 201 else []
check("règle 15 : l'OT planifié est signalé", work_order["code"] in codes, str(codes))
status, after = call("GET", f"/api/v1/teams/{mec['id']}/capacity/?{span}", manager)
check(
    "la capacité de l'équipe baisse",
    float(after["total"]) < float(before["total"]),
    f"{before['total']} → {after['total']}",
)
status, notes = call("GET", "/api/v1/notifications/?page_size=50", planner)
rows = notes["results"] if isinstance(notes, dict) else notes
check(
    "le planificateur est prévenu",
    any(row.get("event_type") == "ABSENCE_REASSIGN" and work_order["code"] in row.get("title", "") for row in rows),
)
status, listing = call("GET", f"/api/v1/work-orders/{work_order['id']}/assignments/", manager)
listing = listing["results"] if isinstance(listing, dict) else listing
mine = next(row for row in listing if row["id"] == assignment["id"])
check("badge à réaffecter côté API", mine["to_reassign"] is True)

status, _ = call("POST", "/api/v1/absences/", leader, {
    "employee": next(row for row in call("GET", "/api/v1/employees/?search=M0016", manager)[1]["results"])["id"],
    "absence_type": "LEAVE", "starts_at": f"{day}T00:00:00", "ends_at": f"{day + timedelta(days=1)}T00:00:00", "comment": "",
})
check("le chef d'équipe ne déclare pas pour une autre équipe", status in (400, 403), str(status))

status, me = call("GET", "/api/v1/employees/me/", technician)
status, schedule = call("GET", f"/api/v1/employees/{me['id']}/schedule/", technician)
check("le technicien voit son calendrier", status == 200 and schedule["has_calendar"], str(status))
status, _ = call("POST", "/api/v1/absences/", technician, {
    "employee": me["id"], "absence_type": "LEAVE", "starts_at": f"{day}T00:00:00",
    "ends_at": f"{day + timedelta(days=1)}T00:00:00", "comment": "",
})
check("le technicien ne déclare pas d'absence", status == 403, str(status))
status, _ = call("GET", "/api/v1/absences/", requester)
check("le demandeur n'a pas accès aux absences", status == 403, str(status))
status, holidays = call("GET", f"/api/v1/holidays/?year={today.year}", manager)
check("fériés de l'année", status == 200 and holidays["count"] >= 8, str(holidays.get("count")))
status, staff = call("GET", "/api/v1/employees/?page_size=5", manager)
check("is_absent sur la liste du personnel", status == 200 and "is_absent" in staff["results"][0])

# Nettoyage : l'absence et le créneau d'essai.
status, _ = call("DELETE", f"/api/v1/absences/{absence['id']}/", leader)
check("suppression de l'absence d'essai", status == 204, str(status))
status, listing = call("GET", f"/api/v1/work-orders/{work_order['id']}/assignments/", manager)
listing = listing["results"] if isinstance(listing, dict) else listing
mine = next(row for row in listing if row["id"] == assignment["id"])
check("la marque disparaît avec l'absence", mine["to_reassign"] is False)
status, _ = call("DELETE", f"/api/v1/work-orders/{work_order['id']}/assignments/{assignment['id']}/", manager)
check("suppression du créneau d'essai", status == 204, str(status))

print(f"{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)

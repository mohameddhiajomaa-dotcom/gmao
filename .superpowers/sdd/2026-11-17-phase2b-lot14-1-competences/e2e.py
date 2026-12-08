"""Essai de bout en bout du lot 14.1 : compétences, matrice, formation machine, droits."""

import json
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


status, html = call("GET", "/skills", base=VITE)
check("Vite sert /skills", status == 200 and '<div id="root"' in html, str(status))
status, _ = call("GET", "/src/features/skills/SkillsMatrixPage.tsx", base=VITE)
check("Vite compile la matrice", status == 200)

manager = login("responsable@demo.gmao")
leader = login("chef.equipe@demo.gmao")
technician = login("technicien@demo.gmao")
requester = login("demandeur@demo.gmao")

status, matrix = call("GET", "/api/v1/skills/matrix/", manager)
check("matrice remplie", status == 200 and len(matrix["skills"]) >= 15 and len(matrix["rows"]) >= 15, str(status))
status, risks = call("GET", "/api/v1/skills/single-holder/", manager)
codes = {row["skill"]["code"] for row in risks}
check("Soudure TIG et Robotique à risque", {"SOUD", "ROB"} <= codes, str(codes))
status, gaps = call("GET", "/api/v1/skills/gaps/", manager)
check("écarts au niveau cible", status == 200 and len(gaps) > 0, str(status))

status, led = call("GET", "/api/v1/skills/matrix/", leader)
teams = {row["employee"]["team_name"] for row in led["rows"]}
check("le chef d'équipe voit son équipe seulement", status == 200 and teams <= {"Équipe mécanique"}, str(teams))
member = led["rows"][-1]["employee"]
skill = next(s for s in matrix["skills"] if s["code"] == "ALI")
before = next(c["level"] for c in next(r for r in matrix["rows"] if r["employee"]["id"] == member["id"])["cells"] if c["skill"] == skill["id"])
status, row = call("PUT", "/api/v1/employee-skills/set/", leader, {"employee": member["id"], "skill": skill["id"], "level": 4})
check("le chef d'équipe évalue un membre", status == 200 and row["level"] == 4, str(row)[:200])
status, _ = call("PUT", "/api/v1/employee-skills/set/", leader, {"employee": member["id"], "skill": skill["id"], "level": before})
check("niveau d'origine rétabli", status in (200, 204), str(status))

status, me = call("GET", "/api/v1/employees/me/", technician)
status, row = call("PUT", "/api/v1/employee-skills/set/", technician, {"employee": me["id"], "skill": skill["id"], "level": 4})
check("le technicien ne s'évalue pas", status == 403, str(status))
status, mine = call("GET", f"/api/v1/employee-skills/?employee={me['id']}", technician)
check("le technicien lit ses niveaux", status == 200 and mine["count"] > 0, str(status))
status, _ = call("GET", "/api/v1/skills/matrix/", requester)
check("le demandeur n'a pas la matrice", status == 403, str(status))

status, quals = call("GET", "/api/v1/machine-qualifications/?level=AUTHORIZED", manager)
check("formations machine", status == 200 and quals["count"] >= 6, str(quals.get("count")))
answers = [call("GET", f"/api/v1/assets/{row['asset']}/qualifications/", technician) for row in quals["results"]]
visible = [body for code, body in answers if code == 200]
hidden = [code for code, _ in answers if code != 200]
check("la fiche machine liste les intervenants formés (machines de Sfax)", visible and all(len(body) >= 2 for body in visible), str(len(visible)))
check("les machines de Sousse restent cachées au technicien de Sfax", all(code == 404 for code in hidden), str(hidden))

print(f"{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)

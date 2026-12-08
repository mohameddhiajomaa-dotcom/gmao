# Phase 2B — Lot 13.2 : Astreintes (règle 16) — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Lot 13 en deux plans (conception validée le 2026-11-16) ; plan 13.2 écrit et lancé le 2026-11-17 (« lancer 13.2 ») directement à partir de la conception validée. Règle 16 : « hors heures ouvrées » = personne de la maintenance en poste sur le site (choix du 2026-11-16).

**Goal:** Planning d'astreinte tournant par site, personne d'astreinte en cours et son téléphone mis en avant, et règle 16 : une DI urgente prévient l'équipe en poste, sinon la personne d'astreinte, sinon les responsables du site, et le demandeur voit qui a été prévenu.

**Architecture:** `OnCallShift` dans `people/models/calendars.py`, services `people/services/oncall.py` (enregistrement, génération d'un tour, astreinte en cours). La règle 16 vit dans `work/services/requests.py` (`alert_on_call`, appelée par `create_request`) et lit `people.services.availability.on_shift` (lot 13.1) et `oncall.current`. Le résultat est stocké sur la DI (`alert_mode`, `alert_employee`, `alert_phone`) pour être relu par l'écran. Widget d'accueil « Astreinte » dans le registre existant (E35).

**Tech Stack:** existant ; aucune dépendance nouvelle.

**Spec:** [conception du lot 13](../specs/2026-11-16-lot13-calendriers-absences-astreintes-design.md) ; [docs/SPEC.md](../../SPEC.md) § 9.2 (« Astreintes : planning tournant, avec le contact de la personne d'astreinte ; une DI urgente hors heures ouvrées notifie automatiquement la personne d'astreinte »), règle 16 ; conception [02](../../conception/02-modele-de-donnees.md) (`OnCallShift`, note « Astreinte »), [03](../../conception/03-api.md) (`/on-call-shifts/`, `generate`, `current`), [04](../../conception/04-ecrans.md) (Astreintes, message de la nouvelle DI, accueil du technicien « mon astreinte »).

## Global Constraints

- Règle 16 : « Une DI urgente hors heures ouvrées notifie automatiquement la personne d'astreinte. » Lue avec le choix de l'utilisateur : hors heures ouvrées = aucune personne de la maintenance (catégories Technicien et Agent de maîtrise) en poste sur le site à cet instant (`availability.on_shift`).
- Conception (choix 5 et 6) : quelqu'un en poste → chefs des équipes en poste prévenus ; personne en poste ni d'astreinte → responsables maintenance du site prévenus ; une seule astreinte à la fois par site.
- Message du demandeur (04-ecrans) : « La personne d'astreinte (S. Gharbi, 98 xxx xxx) a été prévenue » ; sans astreinte : « Aucune astreinte n'est prévue : les responsables du site ont été prévenus ».
- Notification `ON_CALL_URGENT_WR` (existe depuis le lot 1), dans l'application et par e-mail selon les préférences.
- Conventions des lots précédents (voir plan 13.1) : services seuls à écrire, droits par site, tests `test_rule_16_…`, ruff, `makemigrations --check`, spectacular, `npm run api:types`, i18n FR/EN, jeu idempotent sans e-mail, ne jamais modifier le code pendant qu'une suite tourne.

## Décisions du plan

1. Un tour d'astreinte commence à 8 h (heure du site) et dure `days` jours (7 par défaut) ; la génération enchaîne les personnes dans l'ordre donné, `turns` tours ; elle refuse un chevauchement avec une astreinte existante du site.
2. Téléphone : `contact_phone` saisi, sinon le téléphone professionnel de la personne.
3. En poste et chefs : chefs (`Team.leader`) des équipes des personnes en poste qui ont un compte ; à défaut, les personnes en poste elles-mêmes qui ont un compte.
4. Personne d'astreinte sans compte : son téléphone est affiché au demandeur, et les responsables du site reçoivent la notification à sa place.
5. La règle s'applique à la création de la DI (pas à un passage ultérieur en « Urgente »).
6. Lecture de l'astreinte en cours : tout utilisateur qui a accès au site ; écriture : responsable maintenance (`people.add/change/delete_oncallshift`).

## Review Focus

- **Poste de nuit en cours à 2 h** (créneau commencé la veille) : la DI urgente va à l'équipe de nuit, pas à l'astreinte → test tâche 2 `test_rule_16_night_shift_team_is_notified_not_on_call`.
- **Personne d'astreinte absente** (absence déclarée pendant son tour) : elle reste notifiée (l'astreinte prévaut) mais rien ne casse ; la personne en poste absente ne compte pas comme en poste → test tâche 2 `test_rule_16_absent_worker_is_not_on_shift`.
- **DI normale ou basse** : aucune alerte, `alert_mode` vide → test tâche 2.
- **Génération qui chevauche** un tour existant → refus `400` sans rien créer → test tâche 1.
- **DI urgente sur un site sans calendrier ni astreinte** → responsables du site prévenus, message correspondant → test tâche 2.

## Structure des fichiers

```text
backend/apps/people/models/calendars.py      # + OnCallShift
backend/apps/people/services/oncall.py       # save, delete, generate, current, shifts_of
backend/apps/people/api/oncall.py            # /on-call-shifts/ (+ generate, current)
backend/apps/work/services/requests.py       # alert_on_call (règle 16)
backend/apps/analytics/widgets.py            # widget « Astreinte »
backend/apps/people/seed_calendars.py        # + astreintes
frontend/src/features/calendars/{OnCallPage,GenerateOnCallDialog}.tsx · oncall.test.tsx
```

---

### Task 1: Modèle, droits et services d'astreinte

**Files:** Create `people/services/oncall.py`, migration `people/00NN_on_call`, `people/tests/test_oncall.py` ; Modify `people/models/calendars.py`, `people/models/__init__.py`, `people/apps.py` (audit), `core/system_roles.py`.

**Interfaces:**
- `OnCallShift(BaseModel)` : `site` (FK, `related_name="on_call_shifts"`), `employee` (FK `Employee`, `related_name="on_call_shifts"`), `team` (FK `Team`, nullable), `starts_at`, `ends_at` (> début), `contact_phone` (≤ 30, vide = téléphone de la personne). Propriété `phone`. Ordre `starts_at`.
- `oncall.save_on_call(shift, *, actor=None)` : personne active du site, équipe du site, fin > début, aucun autre tour du site qui chevauche (`ValidationError({"starts_at": …})`).
- `oncall.generate(site, *, employees: list[Employee], start: date, days: int = 7, turns: int, actor=None) -> list[OnCallShift]` : tour *k* = personne `employees[k % len]`, de `start + k×days` 8 h à `start + (k+1)×days` 8 h (fuseau du site) ; tout ou rien.
- `oncall.current(site, at=None) -> OnCallShift | None`.
- Rôles : `ON_CALL_READ = ("people.view_oncallshift",)` pour tous les rôles qui lisent le site (`SITE_READ` étendu) ; `ON_CALL_ALL` (add, change, delete) pour le responsable maintenance.

- [ ] **Step 1: Tests** `test_oncall.py` : `test_generate_rotates_people_weekly` (3 personnes, 4 tours : 1-2-3-1, début 8 h, fin 8 h sept jours plus tard) ; `test_generate_refuses_overlap_and_writes_nothing` ; `test_current_finds_the_running_shift` ; `test_phone_defaults_to_work_phone` ; `test_employee_must_be_active_on_site` ; `test_roles_hold_the_on_call_permissions` (technicien : `view_oncallshift` ; responsable : `add_oncallshift`).
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Modèle, migration, services, rôles, audit.**
- [ ] **Step 4: Les voir passer ; suite `apps/people` ; ruff ; `makemigrations --check`.**

---

### Task 2: Règle 16 sur la création des DI

**Files:** Modify `work/models/requests.py` (`WorkRequest` + `alert_mode`, `alert_employee`, `alert_phone`), migration `work/00NN_request_alert`, `work/services/requests.py` ; Create `work/tests/test_rule_16_on_call.py`.

**Interfaces:**
- `AlertMode` : `ON_SHIFT` « Équipe en poste », `ON_CALL` « Astreinte », `MANAGERS` « Responsables du site » ; `alert_mode` vide par défaut.
- `requests.alert_on_call(request, *, at=None) -> None` : seulement pour `URGENT` ; décisions 3 et 4 ; notification `ON_CALL_URGENT_WR`, titre « DI urgente %(code)s : %(target)s », lien `/requests` ; enregistre le mode, la personne d'astreinte et son téléphone. Appelée par `create_request` après `declare_breakdown`.

- [ ] **Step 1: Tests** `test_rule_16_on_call.py` (site avec équipe de nuit `N` 21 h–5 h et astreinte de la semaine) : `test_rule_16_night_shift_team_is_notified_not_on_call` (mardi 2 h 10 : chef de l'équipe de nuit notifié, `alert_mode == "ON_SHIFT"`, la personne d'astreinte ne l'est pas) ; `test_rule_16_nobody_on_shift_calls_the_on_call_person` (dimanche 10 h : `ON_CALL`, `alert_employee`, `alert_phone`, notification à son compte) ; `test_rule_16_no_on_call_falls_back_to_managers` ; `test_rule_16_on_call_without_account_alerts_managers_and_shows_phone` ; `test_rule_16_absent_worker_is_not_on_shift` ; `test_rule_16_normal_request_alerts_nobody`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Champs, migration, service.**
- [ ] **Step 4: Les voir passer ; suite `apps/work` ; ruff.**

---

### Task 3: API

**Files:** Create `people/api/oncall.py`, `people/tests/test_oncall_api.py` ; Modify `config/api_v1.py`, `people/api/absences.py` (`schedule` : `on_call`), `work/api/requests.py` (`on_call_notice`), `backend/schema.yml`.

**Interfaces:**
- `/on-call-shifts/` (SiteScoped) : `id`, `site`, `site_code`, `employee`, `employee_name`, `team`, `team_name`, `starts_at`, `ends_at`, `contact_phone`, `phone`, `is_current` ; filtres `site`, `employee`, `from`, `to`.
- `POST /on-call-shifts/generate/` `{site, employees: [uuid…], start, days, turns}` → `201` liste ; droit `people.add_oncallshift` sur le site.
- `GET /on-call-shifts/current/?site=` → `{site, site_code, shift|null}` pour chaque site accessible (ou le seul site demandé).
- `schedule` : + `on_call` (tours qui chevauchent la période).
- DI : `on_call_notice` = `{mode, name, phone}` ou `null`.

- [ ] **Step 1: Tests** : `test_manager_generates_a_rotation` ; `test_technician_reads_current_but_cannot_write` ; `test_other_site_hidden` ; `test_urgent_request_returns_the_notice` (POST `/work-requests/` urgente → `on_call_notice.mode`) ; `test_schedule_lists_on_call_turns`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Vues, routes, schéma.**
- [ ] **Step 4: Suite backend complète ; ruff ; spectacular.**

---

### Task 4: Widget « Astreinte »

**Files:** Modify `analytics/widgets.py` (fonction `on_call`, registre, `ROLE_DEFAULTS`), `analytics/api/dashboard.py` (`kind` + `on_call_shift`) ; Create `people/tests/test_oncall_widget.py`.

**Interfaces:** `on_call(user, filters) -> dict` : un élément par site visible (filtre de site) avec l'astreinte en cours (`kind = "on_call_shift"`, `code` = code du site, `title` = nom, `detail` = téléphone, `date` = fin), puis « Mon prochain tour » si l'utilisateur a une fiche (valeur `my_next_turn` : jours avant le début, ou `null`) ; disponible avec `people.view_oncallshift`. Modèles : technicien, chef d'équipe et responsable maintenance + « on_call ».

- [ ] **Step 1: Tests** : `test_widget_lists_current_on_call_per_site` ; `test_widget_shows_my_next_turn` ; `test_role_defaults_include_on_call`.
- [ ] **Step 2–4.** (puis mise à jour des tests de l'accueil qui listent les modèles par rôle)

---

### Task 5: Écrans

**Files:** Create `frontend/src/features/calendars/{OnCallPage,GenerateOnCallDialog}.tsx`, `oncall.test.tsx` ; Modify `PeopleTabs.tsx` (onglet « Astreintes »), `router.tsx` (`/on-call`), `EmployeeCalendarTab.tsx` (tours d'astreinte), nouvelle DI (message de la règle 16), `home/WidgetCard.tsx` (`on_call_shift` → `/on-call`), locales, `schema.ts`.

**Interfaces:**
- **Astreintes** (`/on-call`) : encart « D'astreinte maintenant » par site (nom, téléphone en lien `tel:`, jusqu'à quand) ; liste des tours (personne, du, au, téléphone) avec mois précédent / suivant ; « Générer un planning » (personnes choisies dans l'ordre, date de début, durée d'un tour, nombre de tours) et suppression d'un tour pour le responsable.
- Nouvelle DI urgente : toast ou encart avec le message de `on_call_notice` (trois formes : équipe en poste, astreinte, responsables).

- [ ] **Step 1: Tests** (MSW) : l'encart montre la personne et son téléphone ; « Générer un planning » envoie `{site, employees, start, days, turns}` dans l'ordre choisi ; le technicien ne voit pas « Générer » ; la DI urgente affiche « La personne d'astreinte (… , …) a été prévenue » ; le calendrier de la fiche montre « Astreinte ».
- [ ] **Step 2–4.** `npm run test`, `lint`, `typecheck`, `format:check`, `build`.

---

### Task 6: Jeu de démonstration, documentation, vérifications

**Files:** Modify `people/seed_calendars.py` (astreintes : un tour hebdomadaire par site, du début des calendriers à 3 mois devant ; Sfax : chefs d'équipe et techniciens confirmés ; Sousse : chef et techniciens ; idempotent par `OnCallShift`), `people/tests/test_seed_calendars.py` ; docs : 00-synthese (E47, lot 13 livré), 02, 03, 04, README (parcours, accueil), CLAUDE.md, graphe Obsidian.

- [ ] **Step 1: Test** : astreinte en cours sur chaque site ; deux passages identiques.
- [ ] **Step 2–3.**
- [ ] **Step 4: Vérifications finales** (suite complète, ruff, migrations, schéma, frontend, `seed_demo` deux fois, redémarrage, essai de bout en bout : DI urgente un dimanche via le service → astreinte ; en semaine à 6 h → équipe en poste ; page Astreintes et widget).

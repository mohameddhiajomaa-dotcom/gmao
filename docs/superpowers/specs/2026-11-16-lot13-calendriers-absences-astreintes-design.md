# Lot 13 — Calendriers, absences et astreintes (phase 2B) : conception

Date : 2026-11-16. Statut : validée le 2026-11-16 (« valider, écrire le plan 13.1 »).

## Intention

Premier lot de la phase 2B (choix de l'utilisateur du 2026-11-16 : sept lots, le socle d'abord). Il donne à l'application le **temps de travail** du personnel : qui travaille quand, qui est absent, qui est d'astreinte. Les lots suivants s'en servent : capacité du planning et affectation intelligente (lot 17), dates du préventif (lot 16), relances en jours ouvrés (lot 10.1, aujourd'hui du lundi au vendredi).

Sources : SPEC 9.2, 9.3, règles 15 et 16 ; conception 02-modele (§ personnel : `ShiftType`, `WorkCalendar`, `CalendarAssignment`, `Holiday`, `Absence`, `Overtime`, `OnCallShift`), 03-api (routes 2B du personnel), 04-ecrans (onglet Calendrier, Équipes et régimes, Astreintes).

## Objectifs

1. Postes et calendriers de travail par site (journée, 2×8, 3×8, cycle libre), affectés à une équipe ou à une personne, avec rotation.
2. Jours fériés par pays, éventuellement propres à un site.
3. Absences génériques (congé, formation, absence, autre), sans aucune information médicale ; statut « absent » calculé ; **règle 15**.
4. Heures supplémentaires, approuvées par le responsable.
5. Capacité d'une personne et d'une équipe sur une période, calculée.
6. Astreintes en planning tournant ; personne d'astreinte et son contact ; **règle 16**.
7. Écrans, droits, jeu de démonstration, documentation.

## Non-objectifs

- Vues planning (calendrier, Gantt, backlog, charge/capacité) et affectation intelligente : lot 17. Le lot 13 fournit le calcul de capacité qu'elles liront.
- Circuit de demande et d'approbation de congés : relève du logiciel RH ; on déclare des absences.
- Feuilles de temps, espace personnel, SMS et notifications push : phase 3.
- Compétences et habilitations : lot 14.

## Anti-objectifs

- Aucune donnée médicale, nulle part (type générique et remarque libre avertie).
- Réveiller la personne d'astreinte alors qu'une équipe est en poste sur le site.
- Une capacité stockée qui se périme : elle est calculée à la lecture (comme le retard et le risque des BC, E38).

## Décisions de l'utilisateur (2026-11-16)

- **Règle 16 : « hors heures ouvrées » = personne de la maintenance en poste sur le site à cet instant**, d'après les calendriers. Une DI urgente la nuit en 3×8 avec une équipe présente ne prévient pas l'astreinte ; un dimanche sans équipe, si.

## Approches envisagées

| Approche | Pour | Contre |
|---|---|---|
| **A. Capacité calculée à la lecture** (retenue) | Toujours juste ; aucun déclencheur à maintenir ; même principe que les données dérivées des lots 7 et 10 | Calcul à chaque lecture (25 personnes × quelques semaines : négligeable ; à surveiller au lot 17 sur 12 mois) |
| B. Table journalière de capacité recalculée à chaque changement | Lectures rapides sur de longues périodes | Une dizaine de déclencheurs (calendrier, affectation, férié, absence, HS) ; risque de données périmées |
| C. Horaires d'ouverture par site, sans calendrier par personne | Très simple | Ne répond ni à SPEC 9.3 (calendrier individuel) ni à la décision sur la règle 16 |

Choix : A (mon choix technique, l'utilisateur s'exprimant sur le résultat). Si le lot 17 se révèle lent, un cache par semaine pourra s'ajouter sans changer l'API.

## Conception

### Modèles (app `people`, fichier `models/calendars.py`)

- `ShiftType` (site) : `code` (J, M, AM, N), `label`, `start_time`, `end_time` (fin ≤ début = le poste finit le lendemain), `paid_hours`. Code unique sur le site.
- `WorkCalendar` (site) : `name`, `regime` (`DAY`, `TWO_SHIFTS`, `THREE_SHIFTS`, `CUSTOM`), `cycle_days` (1 à 56), `pattern` (liste de `cycle_days` codes de poste du site ou `OFF`). Validation : longueur = `cycle_days`, codes existants.
- `CalendarAssignment` : `work_calendar`, **équipe ou personne** (exactement une), `cycle_start` (jour 1 du cycle : décalage de rotation entre équipes), `valid_from`, `valid_to` (vide = sans fin). Pas de chevauchement pour une même équipe ou personne ; une nouvelle affectation ferme la précédente la veille (comme les taux, E31). L'équipe ou la personne est sur le site du calendrier.
- `Holiday` (organisation) : `country` (pays du site), `site` (vide = tout le pays), `day`, `name`. Unique par pays, site et jour.
- `Absence` : `employee`, `starts_at`, `ends_at`, `absence_type` (`LEAVE`, `TRAINING`, `ABSENCE`, `OTHER`), `comment` (aide à la saisie : « Aucune information médicale »). Pas de chevauchement pour une personne. Suppression logique.
- `Overtime` : `employee`, `starts_at`, `ends_at`, `reason`, `status` (`PENDING`, `APPROVED`, `REJECTED`), `decided_by`, `decided_at`. Seules les heures approuvées comptent.
- `OnCallShift` (site) : `employee`, `team` (facultatif), `starts_at`, `ends_at`, `contact_phone` (par défaut le téléphone professionnel de la personne). Pas de chevauchement sur un site (une seule personne d'astreinte à la fois par site).
- `WorkOrderAssignment` + `to_reassign` (booléen) et `to_reassign_reason` (texte court) : marque de la règle 15, effacée quand l'intervenant ou le créneau change.

### Calcul (`people/services/availability.py`)

- `calendar_of(employee, day)` : affectation individuelle valide ce jour, sinon celle de son équipe, sinon aucune (personne sans calendrier = pas de capacité, signalée).
- `shifts(employee, start: date, end: date)` → liste de créneaux `(day, shift_code, starts_at, ends_at, hours)` : poste du jour du cycle `(day − cycle_start) mod cycle_days`, en heure de `Africa/Tunis` (fuseau de l'organisation) ; jour férié du pays du site (ou du site) = pas de poste ; absences retranchées (créneau réduit ou supprimé) ; heures supplémentaires approuvées ajoutées.
- `capacity(employee | team, start, end)` → heures par jour et total ; équipe = somme de ses membres actifs.
- `on_shift(site, at)` → personnes actives du site, catégories Technicien et Agent de maîtrise, dont un créneau couvre `at` (heures supplémentaires approuvées comprises).
- `on_call(site, at)` → astreinte en cours (ou `None`).
- `is_absent(employee, at)` → statut « absent » de la fiche (non stocké, E30).

### Règle 15 (`people/services/absences.py`)

Déclarer, modifier ou supprimer une absence (après validation, `on_commit`) : les affectations d'OT de la personne dont le créneau chevauche l'absence, sur un OT non terminé, non clôturé, non annulé, passent `to_reassign` ; les planificateurs du site (droit `work.plan_workorder`) reçoivent une notification. La réponse de création renvoie les affectations touchées. La capacité, calculée, est à jour d'elle-même.

### Règle 16 (`work/services/requests.py`, `on_commit` à la création)

DI `URGENT` :
- quelqu'un est en poste sur le site (`on_shift`) → les chefs des équipes en poste reçoivent la notification `ON_CALL_URGENT_WR` (dans l'application et par e-mail), pas l'astreinte ;
- personne en poste → la personne d'astreinte en cours la reçoit ; la DI retient qui a été prévenu (`on_call_notified` : personne, téléphone) et le demandeur voit « La personne d'astreinte (S. Gharbi, 98 xxx xxx) a été prévenue » ;
- personne en poste et pas d'astreinte → les responsables maintenance du site sont prévenus et le demandeur voit « Aucune astreinte n'est prévue : les responsables du site ont été prévenus ».

### Droits

| Action | Qui |
|---|---|
| Postes, calendriers, affectations, astreintes | Responsable maintenance (site) ; Administrateur |
| Jours fériés | Rôle valable sur tous les sites (référentiel de l'organisation, E24) |
| Absences | RH et responsable maintenance (site) ; chef d'équipe pour son équipe (droit d'objet `add_team_absence`, comme `view_team_employee`) ; chacun voit les siennes |
| Heures supplémentaires | Saisie : chef d'équipe (son équipe), responsable ; approbation : responsable maintenance (`people.approve_overtime`) |
| Astreinte en cours (nom, téléphone) | Tout utilisateur du site |

Calendriers, absences et heures supplémentaires sont des données personnelles : leur lecture suit les droits de la fiche (lot 5.1). Les modifications passent par le journal d'audit.

### API (03-api, routes 2B)

`/shift-types/`, `/work-calendars/` (+ `GET …/{id}/preview/?from&to` : poste par jour et par équipe), `/calendar-assignments/`, `/holidays/` (+ `POST /holidays/fixed/?country&year` : pré-remplit les fêtes fixes tunisiennes), `/absences/` (la création renvoie `to_reassign`), `/overtime/` (+ `approve`, `reject`), `/on-call-shifts/` (+ `generate` : liste ordonnée de personnes, date de début, durée d'un tour en jours, nombre de tours ; `current/?site=`), `/employees/{id}/schedule/?from&to` (créneaux et capacité), `/teams/{id}/capacity/?from&to`. Fiche personnel : `is_absent`. DI : `on_call_notified` en lecture.

### Écrans (04-ecrans)

- Fiche personnel, onglet **Calendrier** : mois avec le poste de chaque jour, fériés, absences, heures supplémentaires, astreintes ; actions selon les droits.
- Personnel › **Équipes et régimes** (nouvel onglet en tête, après Équipes) : postes et calendriers du site ; vue du mois, une ligne par équipe, le poste de chaque jour.
- Personnel › **Astreintes** : planning (liste et mois), génération d'un tour, encart « D'astreinte maintenant » avec le téléphone.
- Administration › **Jours fériés** : liste par année, bouton « Pré-remplir les fêtes fixes ».
- Liste du personnel : statut « Absent » calculé.
- Nouvelle DI urgente : message de la règle 16.
- Liste « À réaffecter » simple sur l'onglet Ressources de l'OT (marque sur l'affectation) ; la liste globale est au lot 17.

### Jours fériés tunisiens

Fêtes fixes pré-remplies : 1er janvier, 14 janvier, 20 mars, 9 avril, 1er mai, 25 juillet, 13 août, 15 octobre. Fêtes religieuses (Aïd el-Fitr, Aïd el-Idha, Ras el-Am el-Hijri, Mouled) : saisies chaque année par l'administrateur, le calendrier lunaire n'étant pas calculable à l'avance de façon sûre. Le jeu de démonstration les fournit de 2025 à 2027.

### Jeu de démonstration

Postes J, M, AM, N par site ; site principal en 3×8 pour la production et en journée + 2×8 pour la maintenance (deux équipes en rotation), second site en journée ; affectations des équipes et de quelques personnes ; fériés 2025 à 2027 ; une dizaine d'absences sur 18 mois (dont une à venir qui touche un OT planifié : règle 15 visible) ; heures supplémentaires approuvées et en attente ; astreinte hebdomadaire tournante sur chaque site, 18 mois passés et 3 mois à venir. Idempotent, comme les jeux précédents.

### Plans

Deux plans (mon choix, pour garder des plans courts comme aux lots 10 à 12) :
- **13.1 « Calendriers, absences et capacité »** : postes, calendriers, affectations, fériés, absences (règle 15), heures supplémentaires, calcul de capacité, écrans Calendrier, Équipes et régimes, Jours fériés, statut absent, seed.
- **13.2 « Astreintes »** : astreintes et génération, astreinte en cours, règle 16, écran Astreintes, message de la DI, widget « Mon astreinte » du technicien et encart d'astreinte sur l'accueil, seed, documentation de fin de lot.

## Laissé au constructeur

Noms internes, découpage des sérialiseurs, mise en page fine des écrans dans le style existant (frises, onglets), ordre des tests.

## Choix que j'ai faits (à vérifier)

1. Capacité calculée à la lecture (approche A).
2. Pas de circuit de demande de congé ; absences déclarées par RH, responsable, chef d'équipe.
3. Heures supplémentaires comptées une fois approuvées.
4. « En poste » = catégories Technicien et Agent de maîtrise du site.
5. Si quelqu'un est en poste, les chefs des équipes en poste sont prévenus ; si personne n'est en poste ni d'astreinte, les responsables du site.
6. Une seule astreinte à la fois par site.
7. Fêtes religieuses saisies chaque année (pré-remplissage des fêtes fixes seulement).
8. Deux plans, 13.1 et 13.2.

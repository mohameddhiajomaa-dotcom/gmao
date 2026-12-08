# Bloc 6 « Planning » — conception

Lancé le 2026-11-18 (« Continuer », après le bloc 3) ; conception validée le 2026-11-18 (« seuil 60% vert 75% orange rouge au-delà, oui écris le plan 6.1 et le lancer »). Source : retours du 2026-11-17, point 6 (« nombre de postes et heures de chaque poste, visibles dans l'organisation ; Gantt repliable par équipe : un clic sur « − » masque les OT de l'équipe ; la charge de chaque personne »). Socle : lots 13 (postes, régimes, capacité) et 17 (Planning, FullCalendar 6.1.22, licence non commerciale E5).

## Choix de l'utilisateur (2026-11-18)

1. **Postes : visibles dans l'organisation et dans le Gantt.** La saisie reste dans Personnel › « Équipes et régimes ».
2. **Équipe repliée : une ligne de synthèse** avec la charge de l'équipe par jour, plus « Tout replier / Tout déplier ».
3. **Charge par personne : un tableau sous le Gantt** (personne × jour, heures planifiées / heures du poste, couleurs), filtres équipe et personne.

## Ce qui existe déjà

- `ShiftType` par site (code, libellé, début, fin, heures payées, poste de nuit si la fin précède le début) ; `WorkCalendar` (régime Journée, 2×8, 3×8, cycle libre ; motif du cycle) affecté aux équipes ou aux personnes ; jeu : postes J, M, AM, N.
- `availability.shifts(employee, start, end)` : créneaux de travail réels (jours fériés retirés, absences découpées, heures supplémentaires approuvées ajoutées) ; `availability.capacity` : heures par jour.
- `planning.events` : personnes, affectations, absences, astreintes, fériés, **surcharges** (jours où la charge dépasse la capacité) ; il calcule déjà charge et capacité de chaque personne pour chaque jour, mais ne renvoie que les dépassements.
- Gantt : une ligne par personne, regroupées par équipe (`resourceGroupField`), affiché de 5 h à 23 h quel que soit le poste ; les postes n'apparaissent pas.

## Conception

### A. Postes dans l'organisation

Administration › Organisation : nouvelle section **« Postes et horaires »** en lecture, un bloc par site :
- nombre de postes ; pour chacun : code, libellé, début – fin (« poste de nuit » s'il passe minuit), heures payées ;
- plage couverte par jour (premier début → dernière fin, avec sa durée, ex. « 06:00 → 06:00, 24 h ») ;
- régimes du site (nom, régime, durée du cycle, équipes et personnes affectées) ;
- lien « Modifier dans Équipes et régimes » pour qui en a le droit.

Données : API existantes `shift-types` et `work-calendars` (sans changement backend).

### B. Postes dans le Gantt

- `planning.events` renvoie en plus **`shifts`** : les créneaux de chaque personne sur la période (`employee`, `start`, `end`, `code`), issus de `availability.shifts` (même calcul que la capacité, appelé une fois par personne).
- Le Gantt les affiche **en fond** sur la ligne de la personne (teinte légère, code du poste en infobulle) ; hors poste, le fond reste neutre.
- La plage horaire affichée se cale sur les postes de la période : du plus tôt au plus tard ; s'il y a un poste de nuit, la journée entière. Sans aucun poste : 5 h – 23 h comme aujourd'hui.
- **Dépôt d'un OT du backlog sur une personne** : si l'heure visée tombe hors de son poste ce jour-là, le créneau est recalé au début du poste du jour (message « Calé sur le poste M 06:00–14:00 ») ; la durée reste celle demandée. Pas de poste ce jour-là : on dépose tel quel (l'avertissement « absent / hors poste » de la règle 13 s'applique comme aujourd'hui). Le déplacement d'un événement déjà posé n'est pas recalé.

### C. Repli par équipe et ligne de synthèse

- Les équipes deviennent des **lignes parentes** (ressources parentes FullCalendar) avec leurs personnes en dessous, au lieu du simple regroupement. « − » / « + » sur l'équipe replie ou déplie ses personnes et leurs OT.
- La ligne de l'équipe porte, pour chaque jour, une **pastille de charge** : « 18 h / 24 h » = heures planifiées de ses membres / heures de leurs postes, en vert (≤ 60 %), orange (60–75 %), rouge (> 75 %), gris sans poste. Elle reste visible repliée ou dépliée.
- Boutons **« Tout replier » / « Tout déplier »** au-dessus du Gantt. Le repli est mémorisé dans le navigateur (par utilisateur, sans garantie).
- Personnes sans équipe : ligne parente « Sans équipe ».
- Vues Semaine et Mois (calendrier) : inchangées.

### D. Charge par personne

- `planning.events` renvoie en plus **`loads`** : pour chaque personne et chaque jour de la période, `load` (heures planifiées) et `capacity` (heures de poste). `overloads` reste pour la compatibilité (sous-ensemble de `loads`).
- Sous le Gantt, tableau **« Charge par personne »** : une ligne par personne (groupées par équipe), une colonne par jour de la période affichée (Gantt jour : 1 ; Gantt semaine : 7), une colonne « Total » ; chaque case « 6 h / 8 h », mêmes couleurs que la synthèse ; « — » si ni charge ni poste ; charge sans poste = rouge.
- **Filtres** : l'équipe (filtre existant de la page) et un nouveau filtre **« Personne »** qui s'applique au Gantt et au tableau (le backlog reste complet, pour pouvoir lui déposer des OT). Un clic sur un nom du tableau sélectionne cette personne.
- Le tableau « Charge et capacité par métier » (semaines) reste en dessous, inchangé.

### Périmètre et droits

Inchangés : le chef d'équipe ne voit que son équipe, le planificateur et le responsable tout le site. Aucune nouvelle donnée sensible (heures seulement, pas de coût).

### Hors périmètre

Ordonnancement automatique (proposer seul les créneaux), affectation multi-sites, saisie des postes depuis l'organisation, charge par métier secondaire (audit 137, à trancher), optimisation groupée de la disponibilité (audit 112).

## Découpage

Un plan, **6.1 « Postes, repli par équipe et charge par personne »**, écart E60 :
1. API : `shifts` et `loads` dans `planning.events` (un seul calcul de créneaux par personne), schéma, types.
2. Organisation : section « Postes et horaires ».
3. Gantt : postes en fond, plage horaire calée, recalage au dépôt.
4. Gantt : équipes parentes, synthèse par jour, tout replier / déplier.
5. Tableau « Charge par personne », filtre « Personne » ; README, E60, CLAUDE.md, vérifications (suites, jeu ×2, essai de bout en bout).

## Mes choix à vérifier

1. Seuils de couleur : vert ≤ 60 %, orange ≤ 75 %, rouge au-delà (fixés par l'utilisateur le 2026-11-18).
2. Recalage au dépôt seulement depuis le backlog, pas au déplacement.
3. Repli mémorisé par navigateur.
4. Le filtre « Personne » ne filtre pas le backlog.
5. La section « Postes et horaires » est en lecture seule dans l'organisation.

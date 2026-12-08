# Lot 17 « Planning et affectation » — conception

Lancé le 2026-11-17 (« Lancer lot 17 »). Sources : SPEC § 8 et § 9.9, conception 03 § 12, 04 § 3.7, E5 (licence FullCalendar), lots 13 (calendriers, capacité, règle 15) et 14 (règle 13).

## Ce qui existe déjà

- `WorkOrderAssignment` : métier, intervenant, heures prévues, effectif, créneau (`scheduled_start`, `scheduled_end`), `to_reassign` (règle 15), contrôles de la règle 13 (`checks`, `check_result`, forçage motivé).
- `labor.save_assignment` : règles 13 et 15, avertissements (absence, métier), notification `WO_ASSIGNED`, coûts.
- `people.services.availability` : postes (`shifts`), capacité par personne et par équipe ; absences, astreintes, jours fériés.
- Droits : `can_assign` = planificateur (`work.plan_workorder`) ou `change_workorder` sur le site, ou chef de l'équipe de l'OT.

## Choix (à vérifier)

1. **Deux plans** : 17.1 « API du planning » (backlog, événements, affectation par glisser-déposer, candidats, charge et capacité, à réaffecter) ; 17.2 « Écran Planning » (FullCalendar 6.1.22 avec la vue par ressource sous licence non commerciale, E5 ; graphique Recharts ; jeu de démonstration).
2. **Backlog** = OT ouverts « Approuvé », « Planifié » ou « En attente de pièces » qui ont des heures à planifier : affectation sans intervenant ou sans créneau, ou aucune affectation (heures estimées de l'OT). Tri : priorité, puis échéance.
3. **Déposer un OT du backlog** sur une personne et un créneau remplit la première affectation sans créneau dont la personne a le métier (sinon la première sans créneau), sinon en crée une (métier principal de la personne, heures = durée du créneau). Déplacer ou étirer un événement modifie l'affectation. Toujours par `save_assignment` : règles 13 et 15, avertissements, forçage motivé.
4. **État de l'OT** : le premier créneau posé sur un OT « Approuvé » le fait passer au premier statut « Planifié » si le workflow le permet à l'utilisateur ; sinon il reste « Approuvé ». `planned_start`/`planned_end` de l'OT = premier début et dernière fin des créneaux.
5. **Candidats** (SPEC 9.9) : personnel de maintenance actif (techniciens, agents de maîtrise) du site de l'OT ; pour le chef d'équipe, son équipe. Conditions : **disponible** (en poste sur le créneau, pas absent, pas déjà affecté sur un créneau qui chevauche), **compétences**, **habilitations**, **formation machine** (contrôles de la règle 13), **métier** si un métier est demandé. Tri : ceux qui remplissent tout, puis par charge de la semaine (heures planifiées ÷ capacité). Un manque de la règle 13 se force par un planificateur avec un motif (comme au lot 14.2 : la maquette disait « forçage impossible » pour une habilitation expirée, je garde la règle déjà livrée) ; une indisponibilité n'empêche pas l'affectation (avertissement).
6. **Charge et capacité** par semaine (lundi à dimanche) et par métier : charge = heures des affectations planifiées de la semaine (métier de l'affectation, semaine du début) ; capacité = capacité des personnes dont c'est le métier principal ; « à planifier » = heures du backlog par métier. Huit semaines au plus.
7. **Vues** : « Gantt » = une ligne par personne, regroupées par équipe (jour, semaine) ; « Calendrier » = semaine ou mois. Absences, astreintes et jours fériés en arrière-plan ; les créneaux qui dépassent la capacité d'une personne sur la journée sont signalés en rouge.
8. **Périmètre** : le chef d'équipe ne voit et ne modifie que le planning de son équipe ; le planificateur et le responsable voient tout le site.
9. **Jeu** : les affectations des OT ouverts de démonstration sont placées sur cette semaine et la suivante, une dizaine d'OT restent au backlog, une affectation reste « à réaffecter ».

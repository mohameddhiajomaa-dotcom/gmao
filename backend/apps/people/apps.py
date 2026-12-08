from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PeopleConfig(AppConfig):
    name = "apps.people"
    label = "people"
    verbose_name = _("Personnel")

    def ready(self) -> None:
        from apps.core.services import audit
        from apps.people.models import (
            Absence,
            CalendarAssignment,
            Certification,
            CertificationType,
            Department,
            Employee,
            EmployeeSkill,
            Holiday,
            JobTitle,
            LaborRate,
            MachineQualification,
            OnCallShift,
            Overtime,
            ShiftType,
            Skill,
            TargetSkillLevel,
            Team,
            Trade,
            Training,
            TrainingBudget,
            TrainingParticipation,
            WorkCalendar,
        )

        # Le coût standard n'est pas une donnée personnelle : il passe au journal d'audit.
        audit.register(LaborRate, organisation="organisation_id")
        audit.register(Department, organisation="organisation_id")
        audit.register(JobTitle, organisation="organisation_id")
        audit.register(Trade, organisation="organisation_id")
        audit.register(Team, organisation="site.organisation_id")
        audit.register(Employee, organisation="organisation_id")
        audit.register(ShiftType, organisation="site.organisation_id")
        audit.register(WorkCalendar, organisation="site.organisation_id")
        audit.register(CalendarAssignment, organisation="work_calendar.site.organisation_id")
        audit.register(Holiday, organisation="organisation_id")
        # Remarque libre exclue du journal : donnée personnelle (SPEC 9.12).
        audit.register(Absence, organisation="employee.organisation_id", exclude=("comment",))
        audit.register(Overtime, organisation="employee.organisation_id")
        audit.register(OnCallShift, organisation="site.organisation_id")
        audit.register(Skill, organisation="organisation_id")
        audit.register(EmployeeSkill, organisation="employee.organisation_id")
        audit.register(Training, organisation="organisation_id")
        audit.register(TrainingParticipation, organisation="training.organisation_id")
        audit.register(TrainingBudget, organisation="organisation_id")
        audit.register(TargetSkillLevel, organisation="job_title.organisation_id")
        audit.register(MachineQualification, organisation="employee.organisation_id")
        # Habilitations (lot 14.2) ; l'aptitude médicale passe par le journal des accès.
        audit.register(CertificationType, organisation="organisation_id")
        audit.register(Certification, organisation="employee.organisation_id")

        from apps.core import targets
        from apps.people.api.employees import register_search

        register_search()
        # Justificatif scanné d'une habilitation (lot 14.2) : droits de la fiche.
        targets.register(
            Certification,
            view_perm="people.view_certification",
            change_perm="people.change_certification",
            site="employee.site_id",
            organisation="employee.organisation_id",
        )
        # Photo, documents et commentaires sur une fiche du personnel.
        targets.register(
            Employee,
            view_perm="people.view_employee",
            change_perm="people.change_employee",
            site="site_id",
            organisation="organisation_id",
        )

        # Imports Excel/CSV (Administration › Imports).
        from apps.core import importers
        from apps.people.importers.employees import EmployeesImporter

        importers.register(EmployeesImporter())

        from apps.people.importers.employee_rates import EmployeeRatesImporter
        from apps.people.importers.labor_rates import LaborRatesImporter

        importers.register(LaborRatesImporter())
        importers.register(EmployeeRatesImporter())

        # Jeu de démonstration (après les machines et le catalogue).
        from apps.core.seed import register_seeder
        from apps.people.seed import seed_people, seed_rates

        register_seeder(seed_people)
        register_seeder(seed_rates)

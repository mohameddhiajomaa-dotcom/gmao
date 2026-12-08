from django.core.management.base import BaseCommand
from django.db import transaction

from apps.work.models import TimeEntry
from apps.work.services import labor


class Command(BaseCommand):
    help = (
        "Revalorise les pointages au taux applicable (individuel, sinon coût standard, E56) "
        "et recalcule les coûts des OT touchés. Sans effet au second passage."
    )

    def add_arguments(self, parser):
        parser.add_argument("--organisation", help="Code de l'organisation (toutes par défaut).")

    @transaction.atomic
    def handle(self, *args, organisation: str | None = None, **options):
        entries = TimeEntry.objects.all()
        if organisation:
            entries = entries.filter(work_order__organisation__code=organisation)
        result = labor.revalue(entries)
        self.stdout.write(f"{result.count} pointages revalorisés, écart {result.delta:.3f} TND")

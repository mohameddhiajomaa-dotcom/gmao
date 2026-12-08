from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.core.models import Organisation
from apps.core.seed import DEMO_USERS, run_seeders, seed_core


class Command(BaseCommand):
    help = "Crée ou complète le jeu de démonstration (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--if-empty",
            action="store_true",
            help="Ne rien faire si une organisation existe déjà.",
        )

    def handle(self, *args, if_empty: bool = False, **options):
        if if_empty and Organisation.all_objects.exists():
            self.stdout.write("Des données existent déjà : seed ignoré.")
            return
        if not settings.DEMO_PASSWORD:
            raise CommandError("Définissez DEMO_PASSWORD dans le fichier .env.")
        org = seed_core(settings.DEMO_PASSWORD)
        parts = [
            f"{org.sites.count()} sites",
            f"{len(DEMO_USERS)} comptes",
            f"{org.companies.count()} tiers",
            *run_seeders(org),
        ]
        self.stdout.write(
            self.style.SUCCESS(f"Jeu de démonstration prêt : {org.name}, {', '.join(parts)}.")
        )

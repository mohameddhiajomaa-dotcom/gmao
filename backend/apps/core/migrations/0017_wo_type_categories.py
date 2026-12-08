"""Types d'OT alignés sur SPEC 6 (E32) : « Préventif » devient « Préventif systématique »,
« Inspection » devient « Réglementaire ». Les valeurs manquantes (préventif conditionnel,
prédictif, sécurité) sont créées par `ensure_reference_data` au post_migrate."""

from django.db import migrations


def forward(apps, schema_editor):
    LookupValue = apps.get_model("core", "LookupValue")
    LookupValue.objects.filter(domain="wo_type", system_category="PREVENTIVE").update(
        system_category="PREVENTIVE_TIME",
        label_fr="Préventif systématique",
        label_en="Time-based preventive",
    )
    for value in LookupValue.objects.filter(domain="wo_type", system_category="INSPECTION"):
        taken = (
            LookupValue.objects.filter(
                organisation_id=value.organisation_id, domain="wo_type", code="REGL"
            )
            .exclude(pk=value.pk)
            .exists()
        )
        value.system_category = "REGULATORY"
        value.label_fr = "Réglementaire"
        value.label_en = "Regulatory"
        if not taken:
            value.code = "REGL"
        value.save(update_fields=["system_category", "label_fr", "label_en", "code"])


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0016_saved_view_employees"),
    ]

    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]

"""Champs du filtre sur mesure des machines (bloc 6.3, E62)."""

from django.utils.translation import gettext_lazy as _

from apps.common.conditions import Field, Schema, choices_of, organisation_of, register


def _site(rows, ctx):
    return rows.filter(site_id=ctx.site_id) if ctx.site_id else rows


def _assets(ctx, search):
    from apps.assets.models import Asset

    return _site(Asset.objects.filter(site__organisation_id=organisation_of(ctx)), ctx).order_by(
        "code"
    )


def _locations(ctx, search):
    from apps.locations.models import Location

    return _site(Location.objects.filter(site__organisation_id=organisation_of(ctx)), ctx).order_by(
        "code"
    )


def _classes(ctx, search):
    from apps.assets.models import AssetClass

    return AssetClass.objects.filter(organisation_id=organisation_of(ctx)).order_by("code")


def _companies(ctx, search):
    from apps.core.models import Company

    return Company.objects.filter(organisation_id=organisation_of(ctx)).order_by("name")


def _cost_centers(ctx, search):
    from apps.core.models import CostCenter

    return _site(
        CostCenter.objects.filter(site__organisation_id=organisation_of(ctx)), ctx
    ).order_by("code")


def register_conditions() -> None:
    from apps.assets.models.assets import AssetStatus, Criticality, NodeType

    machine = _("Machine")
    register(
        Schema(
            "assets",
            [
                Field(
                    "node_type",
                    _("Nature"),
                    machine,
                    "choice",
                    lookup="node_type",
                    choices=choices_of(NodeType),
                ),
                Field(
                    "asset_class",
                    _("Famille"),
                    machine,
                    "ref",
                    lookup="asset_class",
                    options=_classes,
                    suggest=True,
                ),
                Field(
                    "location",
                    _("Emplacement (et dessous)"),
                    machine,
                    "tree",
                    tree_paths=("location__path",),
                    options=_locations,
                    suggest=True,
                ),
                Field(
                    "tree",
                    _("Dans l'arbre de"),
                    machine,
                    "tree",
                    tree_paths=("path",),
                    options=_assets,
                    suggest=True,
                ),
                Field(
                    "criticality",
                    _("Criticité"),
                    machine,
                    "choice",
                    lookup="criticality",
                    choices=choices_of(Criticality),
                ),
                Field(
                    "status",
                    _("Statut"),
                    machine,
                    "choice",
                    lookup="status",
                    choices=choices_of(AssetStatus),
                ),
                Field(
                    "manufacturer",
                    _("Fabricant"),
                    machine,
                    "ref",
                    lookup="manufacturer",
                    options=_companies,
                ),
                Field("manufacture_year", _("Année"), machine, "number", lookup="manufacture_year"),
                Field(
                    "commissioning_date",
                    _("Mise en service"),
                    machine,
                    "date",
                    lookup="commissioning_date",
                ),
                Field("warranty_end", _("Fin de garantie"), machine, "date", lookup="warranty_end"),
                Field(
                    "cost_center",
                    _("Centre de coût"),
                    machine,
                    "ref",
                    lookup="cost_center",
                    options=_cost_centers,
                ),
                Field("name", _("Désignation"), machine, "text", lookup="name"),
            ],
        )
    )

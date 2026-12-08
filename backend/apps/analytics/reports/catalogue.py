"""Catalogue des rapports (lot 25.2, SPEC 14, E80).

Chaque rapport est construit **avec les droits du demandeur** : sites lisibles, masquage des coûts
de main-d'œuvre comme la page Indicateurs (E56). Les chiffres viennent des services existants
(KPI, coûts, fiabilité, analyses de stock, classement des fournisseurs) : aucun calcul refait."""

from dataclasses import dataclass
from datetime import date, timedelta

from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.analytics.reports.document import Column, Document, Section, to_pdf, to_xlsx
from apps.core.rbac import has_perm_somewhere, writable_sites

WO_READ = "work.view_workorder"
STOCK_READ = "inventory.view_stockmovement"
PURCHASE_READ = "purchasing.view_purchaseorder"
EMPTY = "—"


@dataclass(frozen=True)
class Report:
    code: str
    title: str
    description: str
    permission: str
    params: tuple[str, ...]
    formats: tuple[str, ...] = ("PDF", "XLSX")


REPORTS = {
    report.code: report
    for report in (
        Report(
            "maintenance_monthly",
            "Rapport de maintenance",
            "Indicateurs, préventif, coûts par mois et machines les plus en panne d'une période.",
            WO_READ,
            ("site", "from", "to"),
        ),
        Report(
            "machine_history",
            "Historique d'une machine",
            "OT, pannes, arrêts et coûts d'une machine sur une période.",
            WO_READ,
            ("asset", "from", "to"),
        ),
        Report(
            "costs_by_machine",
            "Coûts par machine",
            "Coûts, pannes et arrêts de chaque machine sur une période.",
            WO_READ,
            ("site", "from", "to"),
            ("XLSX", "PDF"),
        ),
        Report(
            "stock_analysis",
            "Analyse du stock",
            "Valeur, rotation, service, ruptures, importance × criticité, dormant, à revoir.",
            STOCK_READ,
            ("site",),
        ),
        Report(
            "supplier_performance",
            "Performance des fournisseurs",
            "Ponctualité, conformité, délais et prix des fournisseurs sur 12 mois, classement.",
            PURCHASE_READ,
            ("from", "to"),
        ),
    )
}


def available(user) -> list[Report]:
    return [report for report in REPORTS.values() if has_perm_somewhere(user, report.permission)]


# Paramètres -----------------------------------------------------------------------------------


def _kpi_context(user, params: dict) -> dict:
    from apps.analytics.api.serializers import KpiQuerySerializer

    sites = writable_sites(user, WO_READ).select_related("organisation")
    if not sites.exists():
        raise PermissionDenied
    serializer = KpiQuerySerializer(
        data={key: value for key, value in params.items() if value not in (None, "")},
        context={"sites": sites, "timezone": sites[0].organisation.timezone},
    )
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def validate(report: Report, user, params: dict) -> dict:
    """Paramètres nettoyés (chaînes ISO), refus si un paramètre est inconnu ou hors des droits."""
    if not has_perm_somewhere(user, report.permission):
        raise PermissionDenied
    params = {key: params.get(key) for key in report.params if params.get(key) not in (None, "")}
    if report.code == "machine_history" and not params.get("asset"):
        raise serializers.ValidationError({"asset": [_("Choisissez une machine.")]})
    if report.permission == WO_READ:
        _kpi_context(user, params)
    elif report.code == "stock_analysis":
        from apps.inventory.api.analyses import readable_site_ids

        readable_site_ids(user, params.get("site"))
    else:
        _period(params)
    return params


def _period(params: dict) -> tuple[date, date]:
    today = timezone.localdate()
    try:
        end = date.fromisoformat(params["to"]) if params.get("to") else today
        start = date.fromisoformat(params["from"]) if params.get("from") else end - timedelta(365)
    except ValueError as error:
        raise serializers.ValidationError({"from": [_("Date attendue (AAAA-MM-JJ).")]}) from error
    if start > end:
        raise serializers.ValidationError({"to": [_("La fin précède le début.")]})
    return start, end


# Construction ---------------------------------------------------------------------------------


def _masked(value, visible: bool):
    return value if visible else EMPTY


def _period_label(period: dict) -> str:
    return f"du {period['from']:%d/%m/%Y} au {period['to']:%d/%m/%Y}"


def _maintenance(user, params) -> Document:
    from apps.analytics.services import advanced, costs, reliability
    from apps.analytics.services.scope import labor_visible

    context = _kpi_context(user, params)
    scope = context["scope"]
    visible = labor_visible(user, scope)
    metrics = reliability.metrics(scope)
    totals = costs.totals(scope)
    extra = advanced.advanced(scope)
    pct = lambda value: EMPTY if value is None else f"{float(value) * 100:.1f} %"  # noqa: E731
    figures = [
        (_("MTBF"), f"{metrics['mtbf_hours']} h" if metrics["mtbf_hours"] is not None else EMPTY),
        (_("MTTR"), f"{metrics['mttr_hours']} h" if metrics["mttr_hours"] is not None else EMPTY),
        (_("Disponibilité"), pct(metrics["availability"])),
        (_("Défaillances"), str(metrics["failures"])),
        (_("Pertes de production"), f"{metrics['production_loss']} TND"),
        (
            _("Coût total") if visible else _("Coût hors main-d'œuvre"),
            f"{totals['total']} TND" if visible else f"{totals['parts'] + totals['services']} TND",
        ),
        (_("Part du préventif"), pct(extra["preventive"]["preventive_share"])),
        (_("Réalisation des PM"), pct(extra["pm"]["rate"])),
        (
            _("Backlog (site)"),
            EMPTY if extra["backlog"]["weeks"] is None else f"{extra['backlog']['weeks']} sem.",
        ),
    ]
    months = Section(
        _("Coûts par mois"),
        [
            Column(_("Mois")),
            Column(_("Main-d'œuvre"), True),
            Column(_("Pièces"), True),
            Column(_("Sous-traitance"), True),
            Column(_("Total"), True),
            Column(_("Pertes de production"), True),
        ],
        [
            [
                row["month"].strftime("%m/%Y"),
                _masked(row["labor"], visible),
                row["parts"],
                row["services"],
                _masked(row["total"], visible),
                row["production_loss"],
            ]
            for row in costs.by_month(scope)
        ],
        note="" if visible else _("Main-d'œuvre réservée (responsable maintenance, Direction)."),
    )
    top = Section(
        _("Machines les plus en panne"),
        [
            Column(_("Machine")),
            Column(_("Pannes"), True),
            Column(_("Arrêt (h)"), True),
            Column(_("Coût"), True),
        ],
        [
            [f"{row['code']} — {row['name']}", row["failures"], row["downtime_hours"], row["cost"]]
            for row in reliability.top_assets(scope, limit=10, by="failures", with_labor=visible)
        ],
        bar_column=1,
    )
    return Document(
        _("Rapport de maintenance"),
        _period_label(context["period"]),
        figures,
        [months, top],
    )


def _machine(user, params) -> Document:
    from apps.analytics.services import costs, failure_analysis, reliability
    from apps.analytics.services.scope import labor_visible, work_orders

    context = _kpi_context(user, params)
    scope = context["scope"]
    visible = labor_visible(user, scope)
    machine = scope.asset
    metrics = reliability.metrics(scope)
    totals = costs.totals(scope)
    orders = (
        work_orders(scope)
        .filter(created_at__gte=scope.start, created_at__lt=scope.end)
        .select_related("wo_type", "status")
        .order_by("-created_at")[:300]
    )
    return Document(
        _("Historique d'une machine"),
        f"{machine.code} — {machine.name}, {_period_label(context['period'])}",
        [
            (_("Défaillances"), str(metrics["failures"])),
            (_("Arrêt (h)"), str(metrics["downtime_hours"])),
            (_("MTBF"), EMPTY if metrics["mtbf_hours"] is None else f"{metrics['mtbf_hours']} h"),
            (
                _("Coût total") if visible else _("Coût hors main-d'œuvre"),
                f"{totals['total']} TND"
                if visible
                else f"{totals['parts'] + totals['services']} TND",
            ),
        ],
        [
            _orders_section(orders, visible),
            Section(
                _("Pannes"),
                [
                    Column(_("OT")),
                    Column(_("Titre")),
                    Column(_("Survenue")),
                    Column(_("Début d'arrêt")),
                    Column(_("Fin d'arrêt")),
                ],
                [
                    [row["code"], row["title"], row["occurred_at"], row["start"], row["end"]]
                    for row in failure_analysis.history(scope)
                ],
            ),
        ],
        landscape=True,
    )


def _orders_section(orders, visible: bool) -> Section:
    return Section(
        _("Ordres de travail"),
        [
            Column(_("OT")),
            Column(_("Titre")),
            Column(_("Type")),
            Column(_("État")),
            Column(_("Créé le")),
            Column(_("Fin réelle")),
            Column(_("Coût"), True),
        ],
        [
            [
                order.code,
                order.title,
                order.wo_type.label_fr if order.wo_type_id else "",
                order.status.label_fr if order.status_id else order.base_state,
                order.created_at,
                order.actual_end,
                order.total_cost
                if visible
                else (order.parts_cost or 0) + (order.service_cost or 0),
            ]
            for order in orders
        ],
        note="" if visible else _("Coûts hors main-d'œuvre."),
    )


def _costs(user, params) -> Document:
    from apps.analytics.services import costs, reliability
    from apps.analytics.services.scope import labor_visible

    context = _kpi_context(user, params)
    scope = context["scope"]
    visible = labor_visible(user, scope)
    rows = costs.by_machine(scope, with_labor=visible)
    failures = {
        row["asset_id"]: row
        for row in reliability.top_assets(scope, limit=10_000, by="failures", with_labor=visible)
    }
    return Document(
        _("Coûts par machine"),
        _period_label(context["period"]),
        [(_("Machines"), str(len(rows)))],
        [
            Section(
                _("Coûts par machine"),
                [
                    Column(_("Code")),
                    Column(_("Machine")),
                    Column(_("OT"), True),
                    Column(_("Main-d'œuvre"), True),
                    Column(_("Pièces"), True),
                    Column(_("Sous-traitance"), True),
                    Column(_("Total"), True),
                    Column(_("Pannes"), True),
                    Column(_("Arrêt (h)"), True),
                ],
                [
                    [
                        row["code"],
                        row["name"],
                        row["work_orders"],
                        _masked(row["labor"], visible),
                        row["parts"],
                        row["services"],
                        row["total"],
                        failures.get(row["asset_id"], {}).get("failures", 0),
                        failures.get(row["asset_id"], {}).get("downtime_hours", 0),
                    ]
                    for row in rows
                ],
                note="" if visible else _("Total hors main-d'œuvre (réservée)."),
                bar_column=6,
            )
        ],
        landscape=True,
    )


def _stock(user, params) -> Document:
    from apps.inventory.api.analyses import readable_site_ids
    from apps.inventory.services import analyses

    data = analyses.analyses(readable_site_ids(user, params.get("site")))
    pct = lambda value: EMPTY if value is None else f"{float(value) * 100:.1f} %"  # noqa: E731
    return Document(
        _("Analyse du stock"),
        _("12 derniers mois"),
        [
            (_("Valeur du stock"), f"{data['value']} TND"),
            (
                _("Rotation"),
                EMPTY if data["rotation"]["rate"] is None else str(data["rotation"]["rate"]),
            ),
            (_("Taux de service"), pct(data["service"]["rate"])),
            (_("Ruptures"), str(data["service"]["stockouts"])),
        ],
        [
            Section(
                _("Taux de service par criticité"),
                [Column(_("Criticité")), Column(_("Mesuré")), Column(_("Objectif"))],
                [
                    [row["criticality"], pct(row["rate"]), pct(row["target"])]
                    for row in data["service"]["by_criticality"]
                ],
            ),
            Section(
                _("Importance × criticité"),
                [
                    Column(_("Importance")),
                    Column(_("Criticité")),
                    Column(_("Articles"), True),
                    Column(_("Valeur"), True),
                ],
                [
                    [row["importance"], row["criticality"], row["items"], row["value"]]
                    for row in data["abc"]
                ],
            ),
            Section(
                _("Stock dormant (12 mois)"),
                [
                    Column(_("Article")),
                    Column(_("Désignation")),
                    Column(_("Dernière sortie")),
                    Column(_("Valeur"), True),
                ],
                [
                    [row["item_code"], row["item_name"], row["last_issue_at"], row["value"]]
                    for row in data["dormant"]
                ],
                bar_column=3,
            ),
            Section(
                _("Pièces à revoir"),
                [
                    Column(_("Article")),
                    Column(_("Désignation")),
                    Column(_("Motif")),
                    Column(_("Valeur"), True),
                ],
                [
                    [row["item_code"], row["item_name"], row["reason"], row["value"]]
                    for row in data["obsolete"]
                ],
            ),
            Section(
                _("Ruptures"),
                [
                    Column(_("Date")),
                    Column(_("Article")),
                    Column(_("OT")),
                    Column(_("Manquant"), True),
                    Column(_("Servie ensuite")),
                ],
                [
                    [
                        row["occurred_at"],
                        f"{row['item_code']} — {row['item_name']}",
                        row["work_order_code"],
                        row["requested_qty"] - row["available_qty"],
                        _("oui") if row["served_later"] else _("non"),
                    ]
                    for row in data["stockouts"]
                ],
            ),
        ],
    )


def _suppliers(user, params) -> Document:
    from apps.purchasing.services import ranking

    start, end = _period(params)
    rows = ranking.rank_suppliers(user.organisation, start=start, end=end)
    pct = lambda value: EMPTY if value is None else f"{float(value) * 100:.1f} %"  # noqa: E731
    return Document(
        _("Performance des fournisseurs"),
        f"du {start:%d/%m/%Y} au {end:%d/%m/%Y}",
        [(_("Fournisseurs livrés"), str(len(rows)))],
        [
            Section(
                _("Classement"),
                [
                    Column(_("Rang"), True),
                    Column(_("Fournisseur")),
                    Column(_("Lignes reçues"), True),
                    Column(_("À l'heure")),
                    Column(_("Conformité")),
                    Column(_("Délai respecté")),
                    Column(_("Prix respecté")),
                    Column(_("Retard moyen (j)"), True),
                    Column(_("Note"), True),
                ],
                [
                    [
                        row["rank"],
                        row["supplier_name"],
                        row["received_lines"],
                        pct(row.get("on_time_rate")),
                        pct(row.get("conformity_rate")),
                        pct(row.get("lead_time_compliance_rate")),
                        pct(row.get("price_compliance_rate")),
                        row.get("avg_delay_days"),
                        row.get("total"),
                    ]
                    for row in rows
                ],
            )
        ],
        landscape=True,
    )


BUILDERS = {
    "maintenance_monthly": _maintenance,
    "machine_history": _machine,
    "costs_by_machine": _costs,
    "stock_analysis": _stock,
    "supplier_performance": _suppliers,
}


def build(report: Report, user, params: dict, file_format: str) -> tuple[bytes, str]:
    document = BUILDERS[report.code](user, params)
    organisation = user.organisation.name if user.organisation_id else ""
    who = user.full_name or user.email
    stamp = timezone.localdate().strftime("%Y-%m-%d")
    if file_format == "PDF":
        return to_pdf(document, organisation=organisation, user=who), f"{report.code}-{stamp}.pdf"
    return to_xlsx(document, organisation=organisation, user=who), f"{report.code}-{stamp}.xlsx"

"""AMDEC (SPEC 12, lot 22.1, E77) : création, lignes notées C = G × F × D, validation, révisions.

Une AMDEC validée fige l'analyse (lignes, fonction, mode, effet, cause, détection, G, F, D, action
préconisée) ; le suivi des actions (responsable, échéance, état, G', F', D') reste modifiable.
« Nouvelle révision » copie la validée en brouillon ; valider ce brouillon archive la précédente.
Au plus un brouillon et une validée par cible (contraintes du modèle)."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models.numbering import ObjectType
from apps.core.rbac import has_site_perm, site_access
from apps.core.services.numbering import next_code
from apps.reliability.models import ActionStatus, Fmea, FmeaLine, FmeaStatus
from apps.reliability.services import grid as grids

S = FmeaStatus
ANALYSIS_FIELDS = (
    "function",
    "failure_code",
    "failure_mode",
    "effect",
    "cause",
    "detection_means",
    "severity",
    "occurrence",
    "detection",
    "recommended_action",
)
TRACKING_FIELDS = (
    "action_owner",
    "action_due_on",
    "action_status",
    "severity_after",
    "occurrence_after",
    "detection_after",
)
HEADER_FIELDS = ("title", "team", "analysed_on", "notes")
RATINGS = (
    ("severity", "severity_scale"),
    ("occurrence", "occurrence_scale"),
    ("detection", "detection_scale"),
)


def can_write(user, fmea, perm: str = "reliability.change_fmea") -> bool:
    """Équipement : la permission sur son site ; générique : un rôle valable sur tous les sites."""
    if fmea.organisation_id != user.organisation_id and not user.is_superuser:
        return False
    if fmea.site_id is not None:
        return has_site_perm(user, perm, fmea.site_id)
    return site_access(user, perm).all_sites


def can_access(user, fmea, write: bool) -> bool:
    """Accès aux pièces jointes et commentaires d'une AMDEC (cible commune du lot 2.2)."""
    if write:
        return can_write(user, fmea)
    perm = "reliability.view_fmea"
    if fmea.site_id is not None:
        return has_site_perm(user, perm, fmea.site_id)
    access = site_access(user, perm)
    return access.all_sites or bool(access.site_ids)


def _stamp(row, user) -> None:
    if user is None:
        return
    if row._state.adding:
        row.created_by = user
    row.updated_by = user


def _lock(fmea: Fmea) -> Fmea:
    return Fmea.objects.select_for_update(of=("self",)).get(pk=fmea.pk)


def _target_filter(fmea: Fmea) -> Q:
    return Q(asset_id=fmea.asset_id) if fmea.asset_id else Q(asset_class_id=fmea.asset_class_id)


@transaction.atomic
def create(
    *,
    user,
    title: str,
    asset=None,
    asset_class=None,
    team: str = "",
    analysed_on=None,
    notes: str = "",
) -> Fmea:
    if (asset is None) == (asset_class is None):
        raise ValidationError({"asset": [_("Choisissez un équipement ou un type.")]})
    organisation_id = (
        asset.site.organisation_id if asset is not None else asset_class.organisation_id
    )
    if not (title or "").strip():
        raise ValidationError({"title": [_("Ce champ est obligatoire.")]})
    target = Q(asset=asset) if asset is not None else Q(asset_class=asset_class)
    # Une seule lignée de révisions par cible : une AMDEC validée évolue par « Nouvelle
    # révision », pas par une seconde AMDEC (sinon la validation archiverait l'autre).
    live = Fmea.objects.filter(target, status__in=[S.DRAFT, S.VALIDATED]).first()
    if live is not None:
        message = (
            _("Une AMDEC en brouillon existe déjà pour cette cible (%(code)s).")
            if live.status == S.DRAFT
            else _("Cette cible a déjà l'AMDEC validée %(code)s : utilisez « Nouvelle révision ».")
        )
        raise BusinessRuleError(message % {"code": live.code}, code="fmea_exists")
    fmea = Fmea(
        organisation_id=organisation_id,
        site_id=asset.site_id if asset is not None else None,
        asset=asset,
        asset_class=asset_class,
        code=next_code(organisation_id, ObjectType.FMEA),
        title=title.strip(),
        team=team or "",
        analysed_on=analysed_on or timezone.localdate(),
        notes=notes or "",
    )
    _stamp(fmea, user)
    fmea.save()
    return fmea


@transaction.atomic
def update(fmea: Fmea, *, user, **fields) -> Fmea:
    unknown = set(fields) - set(HEADER_FIELDS)
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    fmea = _lock(fmea)
    if fmea.status != S.DRAFT:
        raise BusinessRuleError(
            _("Seule une AMDEC en brouillon se modifie : créez une nouvelle révision."),
            code="frozen",
        )
    for field, value in fields.items():
        setattr(fmea, field, value if value is not None or field == "analysed_on" else "")
    if not (fmea.title or "").strip():
        raise ValidationError({"title": [_("Ce champ est obligatoire.")]})
    _stamp(fmea, user)
    fmea.save()
    return fmea


def _product(*values) -> int | None:
    if any(value is None for value in values):
        return None
    result = 1
    for value in values:
        result *= value
    return result


def _check_ratings(grid, line: FmeaLine) -> dict[str, list[str]]:
    errors: dict[str, list[str]] = {}
    for name, scale in RATINGS:
        top = len(getattr(grid, scale))
        for field in (name, f"{name}_after"):
            value = getattr(line, field)
            if value is not None and not 1 <= value <= top:
                errors[field] = [_("Note de 1 à %(top)s attendue.") % {"top": top}]
    return errors


@transaction.atomic
def save_line(fmea: Fmea, *, user, line: FmeaLine | None = None, **fields) -> FmeaLine:
    """Crée (`line=None`) ou modifie une ligne. Analyse : brouillon seulement ; suivi des actions :
    brouillon ou validée ; rien sur une AMDEC archivée."""
    unknown = set(fields) - set(ANALYSIS_FIELDS) - set(TRACKING_FIELDS)
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    fmea = _lock(fmea)
    if fmea.status == S.ARCHIVED:
        raise BusinessRuleError(_("Une AMDEC archivée ne se modifie plus."), code="archived")
    if line is None or any(field in ANALYSIS_FIELDS for field in fields):
        if fmea.status != S.DRAFT:
            raise BusinessRuleError(
                _("L'analyse d'une AMDEC validée est figée : créez une nouvelle révision."),
                code="frozen",
            )
    if line is None:
        top = fmea.lines.aggregate(top=Max("sequence"))["top"] or 0
        line = FmeaLine(fmea=fmea, sequence=top + 1)
    elif line.fmea_id != fmea.pk:
        raise ValidationError({"line": [_("Ligne inconnue sur cette AMDEC.")]})
    for field, value in fields.items():
        if field in {"severity", "occurrence", "detection"} or field.endswith("_after"):
            value = None if value in (None, "") else int(value)
        elif field in {"action_owner", "failure_code", "action_due_on"}:
            pass
        elif field == "action_status":
            value = value or ActionStatus.TODO
        else:
            value = (value or "").strip()
        setattr(line, field, value)
    code = line.failure_code
    errors = _check_ratings(grids.for_organisation(fmea.organisation), line)
    if code is not None and (
        code.organisation_id != fmea.organisation_id or code.level != "PROBLEM"
    ):
        errors["failure_code"] = [_("Choisissez un mode de défaillance (niveau Problème).")]
    if line.action_status not in ActionStatus.values:
        errors["action_status"] = [_("État inconnu.")]
    if errors:
        raise ValidationError(errors)
    if code is not None and not line.failure_mode:
        line.failure_mode = code.label_fr
    line.criticality = _product(line.severity, line.occurrence, line.detection)
    line.criticality_after = _product(
        line.severity_after, line.occurrence_after, line.detection_after
    )
    _stamp(line, user)
    line.save()
    return line


@transaction.atomic
def delete_line(line: FmeaLine, *, user) -> None:
    fmea = _lock(line.fmea)
    if fmea.status != S.DRAFT:
        raise BusinessRuleError(
            _("L'analyse d'une AMDEC validée est figée : créez une nouvelle révision."),
            code="frozen",
        )
    line.delete()


@transaction.atomic
def validate(fmea: Fmea, *, user) -> Fmea:
    fmea = _lock(fmea)
    if fmea.status != S.DRAFT:
        raise BusinessRuleError(_("Seule une AMDEC en brouillon se valide."), code="not_draft")
    grid = grids.for_organisation(fmea.organisation)
    lines = list(fmea.lines.all())
    errors: list[str] = []
    if not lines:
        errors.append(_("Ajoutez au moins une ligne."))
    unrated = [line.sequence for line in lines if line.criticality is None]
    if unrated:
        errors.append(
            _("Notez G, F et D des lignes %(lines)s.")
            % {"lines": ", ".join(str(n) for n in unrated)}
        )
    missing = [
        line.sequence
        for line in lines
        if line.criticality is not None
        and line.criticality >= grid.acceptable_threshold
        and not line.recommended_action
    ]
    if missing:
        errors.append(
            _("Indiquez une action préconisée pour les lignes %(lines)s (C ≥ %(threshold)s).")
            % {"lines": ", ".join(str(n) for n in missing), "threshold": grid.acceptable_threshold}
        )
    if errors:
        raise ValidationError({"lines": errors})
    Fmea.objects.filter(_target_filter(fmea), status=S.VALIDATED).exclude(pk=fmea.pk).update(
        status=S.ARCHIVED, updated_at=timezone.now()
    )
    fmea.status = S.VALIDATED
    fmea.validated_at = timezone.now()
    fmea.validated_by = user
    _stamp(fmea, user)
    fmea.save()
    return fmea


@transaction.atomic
def new_revision(fmea: Fmea, *, user) -> Fmea:
    """Copie une AMDEC validée en brouillon (révision + 1), lignes et suivi compris."""
    fmea = _lock(fmea)
    if fmea.status != S.VALIDATED:
        raise BusinessRuleError(_("Une révision part de l'AMDEC validée."), code="not_validated")
    if Fmea.objects.filter(_target_filter(fmea), status=S.DRAFT).exists():
        raise BusinessRuleError(_("Une révision en brouillon existe déjà."), code="draft_exists")
    top = (
        Fmea.all_objects.filter(organisation_id=fmea.organisation_id, code=fmea.code).aggregate(
            top=Max("revision")
        )["top"]
        or fmea.revision
    )
    draft = Fmea(
        organisation_id=fmea.organisation_id,
        site_id=fmea.site_id,
        asset_id=fmea.asset_id,
        asset_class_id=fmea.asset_class_id,
        code=fmea.code,
        title=fmea.title,
        revision=top + 1,
        team=fmea.team,
        analysed_on=timezone.localdate(),
        notes=fmea.notes,
    )
    _stamp(draft, user)
    draft.save()
    copied = [
        "sequence",
        *ANALYSIS_FIELDS,
        *TRACKING_FIELDS,
        "criticality",
        "criticality_after",
        "pm_plan",
    ]
    for line in fmea.lines.all():
        copy = FmeaLine(fmea=draft, **{field: getattr(line, field) for field in copied})
        _stamp(copy, user)
        copy.save()
    return draft


def current_for(*, asset=None, asset_class=None, validated_only: bool = False) -> Fmea | None:
    """AMDEC vivante d'une cible : la validée, sinon (si permis) le brouillon."""
    target = Q(asset=asset) if asset is not None else Q(asset_class=asset_class)
    rows = Fmea.objects.filter(target, status=S.VALIDATED)
    found = rows.first()
    if found is None and not validated_only:
        found = Fmea.objects.filter(target, status=S.DRAFT).first()
    return found


def failure_modes(component) -> list[dict]:
    """Modes de défaillance d'un composant (SPEC 3.2) : lignes de son AMDEC (validée, sinon
    brouillon) puis de l'AMDEC générique validée de son type."""
    grid = grids.for_organisation(component.site.organisation)
    sources = [("OWN", current_for(asset=component))]
    if component.asset_class_id:
        sources.append(
            ("TYPE", current_for(asset_class=component.asset_class, validated_only=True))
        )
    rows = []
    for source, fmea in sources:
        if fmea is None:
            continue
        for line in fmea.lines.select_related("failure_code"):
            rows.append(
                {
                    "source": source,
                    "fmea": fmea.pk,
                    "fmea_code": fmea.code,
                    "revision": fmea.revision,
                    "line": line.pk,
                    "function": line.function,
                    "failure_mode": line.failure_mode,
                    "failure_code": line.failure_code.code if line.failure_code_id else None,
                    "effect": line.effect,
                    "cause": line.cause,
                    "criticality": line.criticality,
                    "band": grids.band(grid, line.criticality),
                    "recommended_action": line.recommended_action,
                }
            )
    return rows

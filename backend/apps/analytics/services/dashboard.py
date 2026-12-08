"""Disposition de l'accueil (E35) : modèles par rôle, puis personnalisation de chacun (ordre et
widgets masqués) ; vues nommées et filtre de chaque carte (E43)."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils.translation import gettext as _

from apps.analytics.models import DashboardLayout, DashboardView
from apps.analytics.services import filters as flt
from apps.analytics.widgets import REGISTRY, ROLE_DEFAULTS
from apps.common.exceptions import BusinessRuleError
from apps.core.models import SiteMembership

CUSTOM = "custom:"


def custom_widgets(user):
    """Widgets sur mesure visibles de l'utilisateur (les siens et ceux partagés), bloc 4.1."""
    from django.db.models import Q as _Q

    from apps.analytics.models import CustomWidget

    if getattr(user, "organisation_id", None) is None:
        return CustomWidget.objects.none()
    return CustomWidget.objects.filter(organisation_id=user.organisation_id).filter(
        _Q(owner=user) | _Q(is_shared=True)
    )


def available_codes(user) -> list[str]:
    """Widgets accessibles à l'utilisateur, dans l'ordre du catalogue, puis ses widgets sur
    mesure affichés sur l'accueil (`custom:<id>`)."""
    codes = [code for code, widget in REGISTRY.items() if widget.available(user)]
    mine = custom_widgets(user).filter(on_home=True).order_by("name").values_list("pk", flat=True)
    return codes + [f"{CUSTOM}{pk}" for pk in mine]


def _fields_of(code: str) -> tuple:
    return () if code.startswith(CUSTOM) else tuple(REGISTRY[code].fields)


def _role_codes(user) -> set[str]:
    return set(
        SiteMembership.objects.filter(user=user)
        .filter(Q(site__isnull=True) | Q(site__deleted_at__isnull=True))
        .values_list("role__code", flat=True)
    )


def default_codes(user, available: set[str]) -> list[str]:
    """Union des modèles des rôles de l'utilisateur, dans l'ordre des rôles, sans doublon."""
    roles = _role_codes(user)
    result: list[str] = []
    for role, codes in ROLE_DEFAULTS.items():
        if role not in roles:
            continue
        for code in codes:
            if code in available and code not in result:
                result.append(code)
    return result


def _entry(user, code: str, visible: bool, filters: dict | None) -> dict:
    if code.startswith(CUSTOM):
        from apps.analytics.models import CustomWidget

        row = CustomWidget.objects.filter(pk=code[len(CUSTOM) :]).first()
        return {
            "code": code,
            "title": row.name if row else code,
            "visible": visible,
            "fields": [],
            "filters": flt.sanitize({}, fields=(), user=user).as_dict(),
        }
    widget = REGISTRY[code]
    return {
        "code": code,
        "title": str(widget.title),
        "visible": visible,
        "fields": list(widget.fields),
        "filters": flt.sanitize(filters or {}, fields=widget.fields, user=user).as_dict(),
    }


def layout_for(user) -> list[dict]:
    """Cartes de la vue active (filtres périmés retirés, cartes nouvelles ajoutées masquées), sinon
    de la « Vue par défaut » : disposition personnelle, puis modèle des rôles."""
    available = available_codes(user)
    saved = DashboardLayout.objects.filter(user=user).select_related("active_view").first()
    view = saved.active_view if saved is not None else None
    rows: list[tuple[str, bool, dict | None]] = []
    seen: set[str] = set()
    source = view.widgets if view is not None else (saved.widgets if saved is not None else [])
    for item in source:
        code = item.get("code")
        if code in available and code not in seen:
            rows.append((code, bool(item.get("visible", True)), item.get("filters")))
            seen.add(code)
    if view is None:
        for code in default_codes(user, set(available)):
            if code not in seen:
                rows.append((code, True, None))
                seen.add(code)
    rows += [(code, False, None) for code in available if code not in seen]
    return [_entry(user, code, visible, filters) for code, visible, filters in rows]


def views_of(user) -> list[dict]:
    return [
        {"id": pk, "name": name, "is_home": is_home}
        for pk, name, is_home in DashboardView.objects.filter(user=user)
        .order_by("name")
        .values_list("pk", "name", "is_home")
    ]


def dashboard_for(user, *, arrive: bool = False) -> dict:
    """`arrive` (première ouverture de la session, bloc 4.2) : la vue d'arrivée devient active."""
    if arrive:
        home = DashboardView.objects.filter(user=user, is_home=True).first()
        if home is not None:
            activate(user, home)
    saved = DashboardLayout.objects.filter(user=user).first()
    return {
        "widgets": layout_for(user),
        "views": views_of(user),
        "active_view": saved.active_view_id if saved is not None else None,
        "role_view_hidden": bool(saved and saved.hide_role_view),
    }


@transaction.atomic
def set_role_view_hidden(user, hidden: bool) -> None:
    """Masquer la vue de mon rôle demande une vue nommée, qui devient active si besoin."""
    layout, _created = DashboardLayout.objects.get_or_create(user=user)
    if hidden:
        fallback = DashboardView.objects.filter(user=user).order_by("-is_home", "name").first()
        if fallback is None:
            raise ValidationError(
                {"hidden": [_("Créez d'abord une vue nommée : il faut une vue de repli.")]}
            )
        if layout.active_view_id is None:
            layout.active_view = fallback
    layout.hide_role_view = hidden
    layout.save(update_fields=["hide_role_view", "active_view", "updated_at"])


def save_layout(user, widgets: list[dict]) -> list[dict]:
    available = set(available_codes(user))
    errors: list[str] = []
    seen: set[str] = set()
    clean: list[dict] = []
    for item in widgets:
        code = item["code"]
        if code not in available:
            errors.append(_("Widget inconnu : %(code)s.") % {"code": code})
        elif code in seen:
            errors.append(_("Widget en double : %(code)s.") % {"code": code})
        else:
            seen.add(code)
            clean.append({"code": code, "visible": bool(item["visible"])})
    if errors:
        raise ValidationError({"widgets": errors})
    DashboardLayout.objects.update_or_create(user=user, defaults={"widgets": clean})
    return layout_for(user)


def reset_layout(user) -> None:
    DashboardLayout.objects.filter(user=user).delete()


# Vues nommées (E43)

MAX_VIEWS = 20
NAME_MAX = 80
DEFAULT_NAME = "Vue par défaut"


def _clean_name(user, name: str, *, exclude=None) -> str:
    name = (name or "").strip()
    errors = []
    if not name:
        errors.append(_("Donnez un nom à la vue."))
    elif len(name) > NAME_MAX:
        errors.append(_("Nom de 80 caractères au plus."))
    elif name.casefold() in {DEFAULT_NAME.casefold(), str(_(DEFAULT_NAME)).casefold()}:
        errors.append(_("Ce nom est réservé à la vue par défaut."))
    else:
        taken = DashboardView.objects.filter(user=user, name__iexact=name)
        if exclude is not None:
            taken = taken.exclude(pk=exclude.pk)
        if taken.exists():
            errors.append(_("Vous avez déjà une vue de ce nom."))
    if errors:
        raise ValidationError({"name": errors})
    return name


def _clean_widgets(user, widgets: list[dict]) -> list[dict]:
    """Cartes d'une vue : codes accessibles, sans doublon ; filtre contrôlé (valeur refusée)."""
    available = set(available_codes(user))
    errors: list[str] = []
    seen: set[str] = set()
    clean: list[dict] = []
    for item in widgets:
        code = item.get("code")
        if code not in available:
            errors.append(_("Widget inconnu : %(code)s.") % {"code": code})
            continue
        if code in seen:
            errors.append(_("Widget en double : %(code)s.") % {"code": code})
            continue
        seen.add(code)
        try:
            chosen = flt.parse(item.get("filters") or {}, fields=_fields_of(code), user=user)
        except ValidationError as error:
            errors.extend(f"{code} : {message}" for message in error.messages)
            continue
        clean.append(
            {"code": code, "visible": bool(item.get("visible", True)), "filters": chosen.as_dict()}
        )
    if errors:
        raise ValidationError({"widgets": errors})
    return clean


def get_view(user, pk) -> DashboardView:
    view = DashboardView.objects.filter(user=user, pk=pk).first()
    if view is None:
        raise Http404
    return view


@transaction.atomic
def activate(user, view: DashboardView | None) -> None:
    layout, _created = DashboardLayout.objects.get_or_create(user=user)
    layout.active_view = view
    layout.save(update_fields=["active_view", "updated_at"])


@transaction.atomic
def create_view(user, name: str, widgets: list[dict]) -> DashboardView:
    """« Enregistrer sous… » : nouvelle vue, aussitôt choisie."""
    if DashboardView.objects.filter(user=user).count() >= MAX_VIEWS:
        raise BusinessRuleError(
            _("Vingt vues au plus : supprimez-en une avant d'en créer une autre."),
            code="too_many_views",
        )
    view = DashboardView.objects.create(
        user=user,
        name=_clean_name(user, name),
        widgets=_clean_widgets(user, widgets),
        created_by=user,
        updated_by=user,
    )
    activate(user, view)
    return view


@transaction.atomic
def update_view(
    view: DashboardView,
    *,
    name: str | None = None,
    widgets: list | None = None,
    is_home: bool | None = None,
):
    """« Enregistrer la vue » (cartes), « Renommer » (nom) ou « Ouvrir à l'arrivée »."""
    if is_home is not None:
        if is_home:
            DashboardView.objects.filter(user=view.user, is_home=True).exclude(pk=view.pk).update(
                is_home=False
            )
        view.is_home = is_home
    if name is not None:
        view.name = _clean_name(view.user, name, exclude=view)
    if widgets is not None:
        view.widgets = _clean_widgets(view.user, widgets)
    view.updated_by = view.user
    view.save()
    return view


def delete_view(view: DashboardView) -> None:
    """La vue disparaît ; si elle était choisie, l'accueil revient à la « Vue par défaut ». Sans
    plus aucune vue nommée, la vue de mon rôle réapparaît (bloc 4.2)."""
    user = view.user
    view.delete()
    if not DashboardView.objects.filter(user=user).exists():
        DashboardLayout.objects.filter(user=user).update(hide_role_view=False)

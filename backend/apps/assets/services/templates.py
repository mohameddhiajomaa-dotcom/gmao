"""Modèles de machine : brouillon, activation, versions et arbre des nœuds (SPEC 2.2, D15)."""

import re
from collections.abc import Callable
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.db.models.functions import Upper
from django.utils.translation import gettext as _

from apps.assets.models import (
    TEMPLATE_DEFAULT_FIELDS,
    Asset,
    AssetClassKind,
    BomLine,
    BomSource,
    MachineTemplate,
    TemplateBomLine,
    TemplateNode,
    TemplateStatus,
)
from apps.assets.services import assets as asset_services
from apps.assets.services import bom
from apps.assets.services.attributes import clean_attributes
from apps.common.exceptions import BusinessRuleError

SUFFIX_PATTERN = re.compile(r"^[-A-Za-z0-9_.]{1,30}$")
TEMPLATE_FIELDS = {
    "name",
    "asset_class",
    "manufacturer",
    "model",
    "machine_defaults",
    "attributes",
    "description",
}
NODE_FIELDS = {
    "parent",
    "sequence",
    "code_suffix",
    "name",
    "node_type",
    "asset_class",
    "manufacturer",
    "manufacturer_ref",
    "expected_life_value",
    "expected_life_unit",
    "spare_item",
    "attributes",
}
BOM_LINE_FIELDS = {"node", "item", "installed_quantity", "position_ref"}


def _not_draft() -> BusinessRuleError:
    return BusinessRuleError(
        _("Seul un brouillon se modifie : créez une nouvelle version."), code="not_draft"
    )


def _require_draft(template: MachineTemplate) -> None:
    if template.status != TemplateStatus.DRAFT:
        raise _not_draft()


def clean_machine_defaults(values: dict | None) -> dict:
    """Caractéristiques par défaut, validées comme les champs de la machine et stockées en
    JSON : décimaux en chaîne à leur nombre de décimales (« 850.000 »), entiers, booléens."""
    cleaned: dict = {}
    errors: dict[str, list[str]] = {}
    for name in TEMPLATE_DEFAULT_FIELDS:
        value = (values or {}).get(name)
        if value is None or value == "":
            continue
        field = Asset._meta.get_field(name)
        try:
            converted = field.to_python(value)
            field.run_validators(converted)
        except ValidationError as error:
            errors[f"machine_defaults.{name}"] = list(error.messages)
            continue
        if isinstance(converted, Decimal):
            step = Decimal(1).scaleb(-field.decimal_places)
            cleaned[name] = format(converted.quantize(step), "f")
        else:
            cleaned[name] = converted
    if errors:
        raise ValidationError(errors)
    return cleaned


def _validate_template(template: MachineTemplate) -> None:
    errors: dict[str, list[str]] = {}
    family = template.asset_class
    if (
        family.kind != AssetClassKind.MACHINE_FAMILY
        or family.organisation_id != template.organisation_id
    ):
        errors["asset_class"] = [_("Choisissez une famille de machines.")]
    company = template.manufacturer
    if company is not None and company.organisation_id != template.organisation_id:
        errors["manufacturer"] = [_("Tiers inconnu.")]
    try:
        template.machine_defaults = clean_machine_defaults(template.machine_defaults)
    except ValidationError as error:
        errors.update(error.message_dict)
    if "asset_class" not in errors:
        try:
            template.attributes = clean_attributes(family, template.attributes, partial=True)
        except ValidationError as error:
            errors.update(error.message_dict)
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def create_template(
    *, organisation, asset_class, code: str, name: str, user=None, **fields
) -> MachineTemplate:
    code = code.strip()
    if MachineTemplate.objects.filter(organisation=organisation, code__iexact=code).exists():
        raise ValidationError({"code": [_("Un modèle porte déjà ce code.")]})
    template = MachineTemplate(
        organisation=organisation,
        asset_class=asset_class,
        code=code,
        name=name.strip(),
        created_by=user,
        updated_by=user,
        **fields,
    )
    _validate_template(template)
    template.save()
    return template


@transaction.atomic
def update_template(template: MachineTemplate, *, user=None, **changes) -> MachineTemplate:
    _require_draft(template)
    for field, value in changes.items():
        if field not in TEMPLATE_FIELDS:
            raise ValueError(f"Champ non modifiable : {field}")
        setattr(template, field, value)
    _validate_template(template)
    template.updated_by = user
    template.save()
    return template


@transaction.atomic
def activate(template: MachineTemplate, *, user=None) -> MachineTemplate:
    _require_draft(template)
    MachineTemplate.objects.filter(
        organisation_id=template.organisation_id,
        code__iexact=template.code,
        status=TemplateStatus.ACTIVE,
    ).exclude(pk=template.pk).update(status=TemplateStatus.OBSOLETE)
    template.status = TemplateStatus.ACTIVE
    template.updated_by = user
    template.save()
    return template


def versions_of(template: MachineTemplate):
    return MachineTemplate.objects.filter(
        organisation_id=template.organisation_id, code__iexact=template.code
    ).order_by("-version")


def _copy_nodes(source: MachineTemplate, target: MachineTemplate, user=None) -> None:
    mapping: dict = {}
    for node in tree_order(source):
        copy = TemplateNode(
            template=target,
            parent=mapping.get(node.parent_id),
            created_by=user,
            updated_by=user,
            **{field: getattr(node, field) for field in NODE_FIELDS - {"parent"}},
        )
        copy.save()
        mapping[node.pk] = copy
    for line in source.bom_lines.all():
        TemplateBomLine.objects.create(
            template=target,
            node=mapping.get(line.node_id),
            item_id=line.item_id,
            installed_quantity=line.installed_quantity,
            position_ref=line.position_ref,
            created_by=user,
            updated_by=user,
        )


@transaction.atomic
def new_version(template: MachineTemplate, *, user=None) -> MachineTemplate:
    family = versions_of(template)
    draft = family.filter(status=TemplateStatus.DRAFT).first()
    if draft is not None:
        raise BusinessRuleError(
            _("Un brouillon de ce modèle existe déjà (version %(version)s).")
            % {"version": draft.version},
            code="draft_exists",
        )
    copy = MachineTemplate(
        organisation_id=template.organisation_id,
        asset_class=template.asset_class,
        code=template.code,
        name=template.name,
        manufacturer=template.manufacturer,
        model=template.model,
        version=(family.aggregate(top=Max("version"))["top"] or 0) + 1,
        status=TemplateStatus.DRAFT,
        machine_defaults=dict(template.machine_defaults),
        attributes=dict(template.attributes),
        description=template.description,
        created_by=user,
        updated_by=user,
    )
    copy.save()
    _copy_nodes(template, copy, user)
    from apps.assets.services.parameters import copy_template_parameters

    copy_template_parameters(template, copy)  # lot 18
    for extension in _version_extensions:
        extension(template, copy, user)
    return copy


@transaction.atomic
def delete_template(template: MachineTemplate, *, user=None) -> None:
    count = template.assets.count()
    if count:
        raise BusinessRuleError(
            _("%(count)s machine(s) ont été créées depuis ce modèle.") % {"count": count},
            code="in_use",
        )
    template.delete(user=user)


def tree_order(template: MachineTemplate) -> list[TemplateNode]:
    """Nœuds dans l'ordre de l'arbre : chaque parent avant ses enfants, frères par ordre."""
    nodes = list(template.nodes.select_related("asset_class").all())
    children: dict = {}
    for node in nodes:
        children.setdefault(node.parent_id, []).append(node)
    ordered: list[TemplateNode] = []

    def visit(parent_id) -> None:
        for node in sorted(children.get(parent_id, []), key=lambda n: (n.sequence, n.code_suffix)):
            ordered.append(node)
            visit(node.pk)

    visit(None)
    return ordered


def _subtree_ids(node: TemplateNode) -> set:
    found, frontier = {node.pk}, {node.pk}
    while frontier:
        frontier = (
            set(TemplateNode.objects.filter(parent_id__in=frontier).values_list("id", flat=True))
            - found
        )
        found |= frontier
    return found


def _validate_node(node: TemplateNode) -> None:
    errors: dict[str, list[str]] = {}
    template = node.template
    parent = node.parent
    if parent is not None:
        if parent.template_id != template.pk:
            errors["parent"] = [_("Le parent doit appartenir au même modèle.")]
        elif node.pk and parent.pk in _subtree_ids(node):
            errors["parent"] = [
                _("Un nœud ne peut pas être placé sous lui-même ou sous l'un de ses descendants.")
            ]
        elif node.node_type == "SUB_ASSEMBLY" and parent.node_type == "COMPONENT":
            errors["parent"] = [_("Un sous-ensemble ne se place pas sous un composant.")]
    if not SUFFIX_PATTERN.match(node.code_suffix or ""):
        errors["code_suffix"] = [
            _("Lettres, chiffres, « - », « _ » et « . » uniquement (30 au maximum).")
        ]
    else:
        duplicate = TemplateNode.objects.filter(
            template_id=template.pk, code_suffix__iexact=node.code_suffix
        )
        if not node._state.adding:
            duplicate = duplicate.exclude(pk=node.pk)
        if duplicate.exists():
            errors["code_suffix"] = [_("Ce suffixe existe déjà dans le modèle.")]
    kind = node.asset_class
    if kind is None and node.node_type == "COMPONENT":
        errors["asset_class"] = [_("Choisissez un type de composant.")]
    elif kind is not None and (
        kind.kind != AssetClassKind.COMPONENT_TYPE
        or kind.organisation_id != template.organisation_id
    ):
        errors["asset_class"] = [_("Choisissez un type de composant.")]
    if node.expected_life_value is not None and not node.expected_life_unit:
        errors["expected_life_unit"] = [_("Précisez l'unité de durée de vie.")]
    spare = node.spare_item
    if spare is not None:
        if node.node_type != "COMPONENT":
            errors["spare_item"] = [_("La pièce de remplacement concerne un composant.")]
        elif spare.organisation_id != template.organisation_id:
            errors["spare_item"] = [_("Choisissez un article du catalogue.")]
    if "asset_class" not in errors:
        try:
            node.attributes = clean_attributes(kind, node.attributes)
        except ValidationError as error:
            errors.update(error.message_dict)
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def add_node(template: MachineTemplate, *, parent=None, user=None, **fields) -> TemplateNode:
    _require_draft(template)
    node = TemplateNode(
        template=template, parent=parent, created_by=user, updated_by=user, **fields
    )
    node.code_suffix = (node.code_suffix or "").strip()
    kind = node.asset_class
    if node.node_type == "COMPONENT" and kind is not None and node.expected_life_value is None:
        node.expected_life_value = kind.default_life_value
        node.expected_life_unit = kind.default_life_unit
    _validate_node(node)
    node.save()
    return node


@transaction.atomic
def update_node(node: TemplateNode, *, user=None, **changes) -> TemplateNode:
    _require_draft(node.template)
    for field, value in changes.items():
        if field not in NODE_FIELDS:
            raise ValueError(f"Champ non modifiable : {field}")
        setattr(node, field, value.strip() if field == "code_suffix" else value)
    _validate_node(node)
    node.updated_by = user
    node.save()
    return node


@transaction.atomic
def delete_node(node: TemplateNode) -> None:
    """Supprime le nœud et son sous-arbre (cascade)."""
    _require_draft(node.template)
    node.delete()


def _check_bom_line(line: TemplateBomLine) -> None:
    errors: dict[str, list[str]] = {}
    template = line.template
    line.position_ref = (line.position_ref or "").strip()
    if line.installed_quantity is None or line.installed_quantity <= 0:
        errors["installed_quantity"] = [_("La quantité installée doit être positive.")]
    if line.node is not None and line.node.template_id != template.pk:
        errors["node"] = [_("Le nœud doit appartenir au même modèle.")]
    item = line.item
    if item.organisation_id != template.organisation_id or item.deleted_at is not None:
        errors["item"] = [_("Choisissez un article du catalogue.")]
    else:
        duplicate = TemplateBomLine.objects.filter(
            template_id=template.pk,
            node_id=line.node_id,
            item_id=item.pk,
            position_ref__iexact=line.position_ref,
        )
        if not line._state.adding:
            duplicate = duplicate.exclude(pk=line.pk)
        if duplicate.exists():
            errors["item"] = [_("Cet article figure déjà à ce repère.")]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def add_bom_line(
    template: MachineTemplate,
    *,
    item,
    installed_quantity,
    node=None,
    position_ref: str = "",
    user=None,
) -> TemplateBomLine:
    _require_draft(template)
    line = TemplateBomLine(
        template=template,
        node=node,
        item=item,
        installed_quantity=installed_quantity,
        position_ref=position_ref,
        created_by=user,
        updated_by=user,
    )
    _check_bom_line(line)
    line.save()
    return line


@transaction.atomic
def update_bom_line(line: TemplateBomLine, *, user=None, **changes) -> TemplateBomLine:
    _require_draft(line.template)
    for field, value in changes.items():
        if field not in BOM_LINE_FIELDS:
            raise ValueError(f"Champ non modifiable : {field}")
        setattr(line, field, value)
    _check_bom_line(line)
    line.updated_by = user
    line.save()
    return line


@transaction.atomic
def delete_bom_line(line: TemplateBomLine) -> None:
    _require_draft(line.template)
    line.delete()


# Extensions appelées dans la transaction de création (plans PM en 2B, points de mesure en
# phase 4) : `assets` n'importe jamais ces apps (01-architecture § 2.3).
Extension = Callable[[MachineTemplate, Asset, dict], None]
_extensions: list[Extension] = []


# Copie d'une nouvelle version (plans PM du modèle, lot 16.2) : même principe.
VersionExtension = Callable[[MachineTemplate, MachineTemplate, object], None]
_version_extensions: list[VersionExtension] = []


def register_version_extension(extension: VersionExtension) -> None:
    if extension not in _version_extensions:
        _version_extensions.append(extension)


def register_instantiation_extension(extension: Extension) -> None:
    if extension not in _extensions:
        _extensions.append(extension)


def _machine_defaults(template: MachineTemplate) -> dict:
    """Caractéristiques du modèle converties au type des champs de la machine."""
    return {
        name: Asset._meta.get_field(name).to_python(value)
        for name, value in template.machine_defaults.items()
        if name in TEMPLATE_DEFAULT_FIELDS
    }


@transaction.atomic
def instantiate(
    template: MachineTemplate,
    *,
    site,
    code: str,
    location=None,
    name: str = "",
    serial_number: str = "",
    manufacture_year: int | None = None,
    commissioning_date=None,
    purchase_date=None,
    attributes: dict | None = None,
    user=None,
) -> Asset:
    """Crée la machine et tout son arbre depuis un modèle actif (copie figée, D15)."""
    if template.status != TemplateStatus.ACTIVE:
        raise BusinessRuleError(
            _("Seul un modèle actif sert à créer une machine."), code="not_active"
        )
    code = code.strip()
    nodes = tree_order(template)
    wanted = [code.upper()] + [f"{code}{node.code_suffix}".upper() for node in nodes]
    taken = sorted(
        Asset.objects.filter(site=site)
        .annotate(upper_code=Upper("code"))
        .filter(upper_code__in=wanted)
        .values_list("code", flat=True)
    )
    if taken:
        raise ValidationError(
            {
                "code": [
                    _("Ces codes existent déjà sur le site : %(codes)s.")
                    % {"codes": ", ".join(taken)}
                ]
            }
        )
    machine = asset_services.create_asset(
        user=user,
        site=site,
        node_type="MACHINE",
        location=location,
        asset_class=template.asset_class,
        code=code,
        name=(name or "").strip() or template.name,
        manufacturer=template.manufacturer,
        model=template.model,
        serial_number=serial_number,
        manufacture_year=manufacture_year,
        commissioning_date=commissioning_date,
        purchase_date=purchase_date,
        attributes={**template.attributes, **(attributes or {})},
        template=template,
        template_version=template.version,
        **_machine_defaults(template),
    )
    created: dict = {}
    for node in nodes:
        created[node.pk] = asset_services.create_asset(
            user=user,
            site=site,
            node_type=node.node_type,
            parent=created.get(node.parent_id, machine),
            asset_class=node.asset_class,
            code=f"{code}{node.code_suffix}",
            name=node.name,
            manufacturer=node.manufacturer,
            manufacturer_ref=node.manufacturer_ref,
            expected_life_value=node.expected_life_value,
            expected_life_unit=node.expected_life_unit,
            spare_item=node.spare_item,
            installed_on=commissioning_date,
            attributes=dict(node.attributes),
        )
    # Nomenclature du modèle : sur la machine (niveau machine) ou sur le nœud créé.
    for line in template.bom_lines.select_related("item"):
        bom.add_line(
            machine if line.node_id is None else created[line.node_id],
            item=line.item,
            installed_quantity=line.installed_quantity,
            position_ref=line.position_ref,
            source=BomSource.TEMPLATE,
            user=user,
        )
    from apps.assets.services.parameters import instantiate_parameters

    instantiate_parameters(template, machine, created)  # lot 18 : paramètres du modèle
    for extension in _extensions:
        extension(template, machine, created)
    return machine


INVALID_SUFFIX_CHARS = re.compile(r"[^-A-Za-z0-9_.]")


def _suffix_for(machine_code: str, code: str, taken: set[str]) -> str:
    """Code du nœud sans le code de la machine en tête (sinon « - » + code), rendu unique."""
    if code.upper().startswith(machine_code.upper()) and len(code) > len(machine_code):
        base = code[len(machine_code) :]
    else:
        base = f"-{code}"
    base = INVALID_SUFFIX_CHARS.sub("-", base)[:27]
    suffix, number = base, 2
    while suffix.upper() in taken:
        suffix = f"{base}-{number}"
        number += 1
    taken.add(suffix.upper())
    return suffix


@transaction.atomic
def save_as_template(machine: Asset, *, code: str, name: str, user=None) -> MachineTemplate:
    """Brouillon (version 1) copié d'une machine : famille, caractéristiques, attributs, arbre."""
    if machine.node_type != "MACHINE":
        raise BusinessRuleError(
            _("Seule une machine s'enregistre comme modèle."), code="not_a_machine"
        )
    template = create_template(
        organisation=machine.site.organisation,
        asset_class=machine.asset_class,
        code=code,
        name=name,
        manufacturer=machine.manufacturer,
        model=machine.model,
        machine_defaults={
            field: getattr(machine, field)
            for field in TEMPLATE_DEFAULT_FIELDS
            if getattr(machine, field) is not None
        },
        attributes=dict(machine.attributes),
        user=user,
    )
    descendants = sorted(machine.descendants(), key=lambda row: (row.path.count("/"), row.code))
    nodes: dict = {}
    taken: set[str] = set()
    siblings: dict = {}
    for row in descendants:
        position = siblings.get(row.parent_id, 0) + 1
        siblings[row.parent_id] = position
        nodes[row.pk] = add_node(
            template,
            parent=nodes.get(row.parent_id),
            user=user,
            code_suffix=_suffix_for(machine.code, row.code, taken),
            name=row.name,
            node_type=row.node_type,
            asset_class=row.asset_class,
            manufacturer=row.manufacturer,
            manufacturer_ref=row.manufacturer_ref,
            expected_life_value=row.expected_life_value,
            expected_life_unit=row.expected_life_unit,
            spare_item=row.spare_item if row.node_type == "COMPONENT" else None,
            attributes=dict(row.attributes),
            sequence=position,
        )
    tree = [machine.pk, *(row.pk for row in descendants)]
    for line in BomLine.objects.filter(asset_id__in=tree).select_related("item"):
        add_bom_line(
            template,
            node=nodes.get(line.asset_id),
            item=line.item,
            installed_quantity=line.installed_quantity,
            position_ref=line.position_ref,
            user=user,
        )
    return template

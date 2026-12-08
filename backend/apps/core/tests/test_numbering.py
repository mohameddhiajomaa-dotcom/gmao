from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.db import connection

from apps.common.exceptions import BusinessRuleError
from apps.core.models import NumberingSequence, ObjectType
from apps.core.services.numbering import format_code, next_code, validate_pattern
from apps.core.tests.factories import OrganisationFactory, SiteFactory

DAY = date(2026, 11, 8)
URL = "/api/v1/numbering-sequences/"


def test_format_code_fills_the_year_the_site_and_the_padded_number():
    assert format_code("OT-{YYYY}-{SEQ:5}", value=42, at=DAY) == "OT-2026-00042"
    assert format_code("{SITE}-{YY}-{SEQ:3}", value=7, at=DAY, site_code="SFX") == "SFX-26-007"
    tokens = {"FAM": "PNE", "SFAM": "VER"}
    assert format_code("{FAM}-{SFAM}-{SEQ:5}", value=1, at=DAY, tokens=tokens) == "PNE-VER-00001"


def test_a_number_wider_than_its_width_is_not_truncated():
    assert format_code("PM-{SEQ:2}", value=123, at=DAY) == "PM-123"


@pytest.mark.parametrize(
    "pattern", ["OT-{YYYY}", "{SEQ:3}-{SEQ:2}", "OT-{FOO}-{SEQ:3}", "OT-{SEQ:0}", "OT-{SEQ:3"]
)
def test_invalid_patterns_are_rejected(pattern):
    with pytest.raises(ValidationError):
        validate_pattern(pattern)


@pytest.mark.django_db
def test_next_code_hands_out_consecutive_numbers():
    org = OrganisationFactory()
    codes = [next_code(org.id, ObjectType.WO, at=DAY) for _ in range(2)]
    assert codes == ["OT-2026-00001", "OT-2026-00002"]


@pytest.mark.django_db
def test_yearly_sequences_restart_in_january():
    org = OrganisationFactory()
    next_code(org.id, ObjectType.WO, at=date(2026, 12, 31))
    assert next_code(org.id, ObjectType.WO, at=date(2027, 1, 1)) == "OT-2027-00001"


@pytest.mark.django_db
def test_scoped_sequences_count_separately_from_each_other():
    org = OrganisationFactory()

    def item(fam: str, sfam: str) -> str:
        tokens = {"FAM": fam, "SFAM": sfam}
        return next_code(org.id, ObjectType.ITEM, scope_key=f"{fam}-{sfam}", tokens=tokens, at=DAY)

    assert [item("PNE", "VER"), item("PNE", "JNT"), item("PNE", "VER")] == [
        "PNE-VER-00001",
        "PNE-JNT-00001",
        "PNE-VER-00002",
    ]


@pytest.mark.django_db
def test_a_site_sequence_takes_precedence_over_the_organisation_one():
    org = OrganisationFactory()
    site = SiteFactory(organisation=org, code="SFX")
    NumberingSequence.objects.create(
        organisation=org,
        site=site,
        object_type=ObjectType.WR,
        pattern="DI-{SITE}-{SEQ:4}",
        reset_policy="NEVER",
    )
    assert next_code(org.id, ObjectType.WR, site=site, at=DAY) == "DI-SFX-0001"
    assert next_code(org.id, ObjectType.WR, at=DAY) == "DI-2026-00001"


@pytest.mark.django_db
def test_a_missing_sequence_is_a_business_error():
    org = OrganisationFactory()
    NumberingSequence.objects.filter(organisation=org, object_type=ObjectType.PO).delete()
    with pytest.raises(BusinessRuleError) as error:
        next_code(org.id, ObjectType.PO, at=DAY)
    assert error.value.code == "numbering_missing"


@pytest.mark.django_db(transaction=True)
def test_concurrent_calls_never_hand_out_the_same_code():
    org = OrganisationFactory()

    def take(_):
        try:
            return next_code(org.id, ObjectType.WO, at=DAY)
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(take, range(8)))

    assert len(set(codes)) == 8


@pytest.mark.django_db
def test_admin_changes_a_pattern_and_sees_the_new_preview(api_client, org, admin):
    sequence = NumberingSequence.objects.get(organisation=org, object_type=ObjectType.WO)
    api_client.force_authenticate(admin)

    url = f"{URL}{sequence.id}/"
    body = api_client.patch(url, {"pattern": "MNT-{YY}-{SEQ:4}"}, format="json").json()

    assert body["preview"].startswith("MNT-")
    assert body["preview"].endswith("-0001")


@pytest.mark.django_db
def test_an_invalid_pattern_is_rejected_with_its_reason(api_client, org, admin):
    sequence = NumberingSequence.objects.get(organisation=org, object_type=ObjectType.WO)
    api_client.force_authenticate(admin)
    url = f"{URL}{sequence.id}/"
    errors = api_client.patch(url, {"pattern": "OT-{YYYY}"}, format="json").json()["errors"]
    assert errors["pattern"] == ["Le modèle doit contenir exactement un compteur {SEQ:n}."]


@pytest.mark.django_db
def test_the_next_number_cannot_go_down(api_client, org, admin):
    next_code(org.id, ObjectType.WO, at=DAY)
    next_code(org.id, ObjectType.WO, at=DAY)
    sequence = NumberingSequence.objects.get(organisation=org, object_type=ObjectType.WO)
    api_client.force_authenticate(admin)
    url = f"{URL}{sequence.id}/"
    errors = api_client.patch(url, {"next_value": 1}, format="json").json()["errors"]
    assert errors["next_value"] == ["Le prochain numéro ne peut pas descendre sous 3."]


@pytest.mark.django_db
def test_a_technician_cannot_read_the_numbering(api_client, org, make_member):
    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    assert api_client.get(URL).status_code == 403

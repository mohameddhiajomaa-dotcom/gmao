"""Lot 24.2 (E79) : API des feuilles de temps et widget « Feuilles de temps à valider »."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.analytics.widgets import REGISTRY, ROLE_DEFAULTS
from apps.work.models import TimeEntry

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")


def call(api_client, user, method, path, body=None):
    api_client.force_authenticate(user)
    return getattr(api_client, method)(path, body, format="json")


def last_monday():
    today = timezone.localdate()
    return today - timedelta(days=today.weekday() + 7)


def no_cost(payload) -> bool:
    text = str(payload)
    return all(word not in text for word in ("cost", "rate", "'amount"))


def test_technician_fills_and_submits_own_week(
    api_client, technician, technician_user, make_wo, day_shifts
):
    monday = last_monday()
    start = datetime.combine(monday, time(8), tzinfo=TUNIS)
    TimeEntry.objects.create(
        work_order=make_wo(),
        employee=technician,
        started_at=start,
        ended_at=start + timedelta(hours=6),
        hours=Decimal(6),
        cost=Decimal("90"),
        hourly_rate=Decimal("15"),
    )
    week = call(api_client, technician_user, "get", f"/api/v1/timesheets/week/?week={monday}")
    assert week.status_code == 200, week.data
    assert week.data["timesheet"] is None and week.data["can_fill"] is True
    assert week.data["week"]["wo_hours"] == "6.00" and no_cost(week.data)
    opened = call(
        api_client, technician_user, "post", "/api/v1/timesheets/open/", {"week": str(monday)}
    )
    assert opened.status_code == 200, opened.data
    url = f"/api/v1/timesheets/{opened.data['id']}/"
    line = call(
        api_client,
        technician_user,
        "post",
        url + "lines/",
        {"day": str(monday + timedelta(days=2)), "kind": "MEETING", "hours": "1.5"},
    )
    assert line.status_code == 201, line.data
    submitted = call(api_client, technician_user, "post", url + "submit/")
    assert submitted.status_code == 200, submitted.data
    assert (submitted.data["status"], submitted.data["total_hours"]) == ("SUBMITTED", "7.50")


def test_team_leader_validates_and_direction_is_refused(
    api_client, technician, technician_user, team_leader_user, make_member, day_shifts
):
    monday = last_monday()
    opened = call(
        api_client, technician_user, "post", "/api/v1/timesheets/open/", {"week": str(monday)}
    )
    url = f"/api/v1/timesheets/{opened.data['id']}/"
    call(api_client, technician_user, "post", url + "submit/")
    pending = call(api_client, team_leader_user, "get", "/api/v1/timesheets/?to_validate=true")
    assert [row["employee"] for row in pending.data["results"]] == [technician.pk]
    assert no_cost(pending.data)
    week = call(
        api_client,
        team_leader_user,
        "get",
        f"/api/v1/timesheets/week/?employee={technician.pk}&week={monday}",
    )
    assert week.data["can_validate"] is True and week.data["can_fill"] is False
    refused = call(api_client, team_leader_user, "post", url + "reject/", {"comment": ""})
    assert refused.status_code == 400
    assert (
        call(api_client, team_leader_user, "post", url + "validate/").data["status"] == "VALIDATED"
    )
    direction = make_member("management")
    assert call(api_client, direction, "get", "/api/v1/timesheets/").status_code == 403
    other = make_member("technician")
    assert call(api_client, other, "get", url).status_code == 404


def test_widget_timesheets_to_validate(
    api_client, technician, technician_user, team_leader_user, day_shifts
):
    monday = last_monday()
    opened = call(
        api_client, technician_user, "post", "/api/v1/timesheets/open/", {"week": str(monday)}
    )
    call(api_client, technician_user, "post", f"/api/v1/timesheets/{opened.data['id']}/submit/")
    data = REGISTRY["timesheets_to_validate"].render(team_leader_user)
    assert [item["title"] for item in data["items"]] == ["Amine Mansour"]
    assert data["items"][0]["kind"] == "timesheet"
    assert "timesheets_to_validate" in ROLE_DEFAULTS["team_leader"]
    assert not REGISTRY["timesheets_to_validate"].available(technician_user)

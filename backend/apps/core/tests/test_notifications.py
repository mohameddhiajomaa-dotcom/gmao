import pytest

from apps.core.models import EventType, Notification, Role
from apps.core.services.notifications import notify
from apps.core.tasks import send_notification_email
from apps.core.tests.factories import SiteFactory, UserFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/notifications/"
PREFS = "/api/v1/me/notification-preferences/"


def test_notify_creates_an_in_app_message_and_sends_one_email(
    org, mailoutbox, django_capture_on_commit_callbacks
):
    user = UserFactory(organisation=org, email="amine@demo.gmao")

    with django_capture_on_commit_callbacks(execute=True):
        [notification] = notify(
            [user], EventType.WO_ASSIGNED, title="OT-2026-00042 vous est affecté", link="/"
        )

    assert notification.in_app
    assert [m.subject for m in mailoutbox] == ["OT-2026-00042 vous est affecté"]


def test_sending_the_same_notification_twice_sends_a_single_email(org, mailoutbox):
    user = UserFactory(organisation=org)
    [notification] = notify([user], EventType.ALERT_RAISED, title="Alerte")

    send_notification_email(str(notification.id))
    send_notification_email(str(notification.id))

    assert len(mailoutbox) == 1


def test_preferences_can_switch_off_a_channel(
    api_client, org, mailoutbox, django_capture_on_commit_callbacks
):
    user = UserFactory(organisation=org)
    api_client.force_authenticate(user)
    api_client.put(
        PREFS, [{"event_type": "LOW_STOCK", "in_app": True, "email": False}], format="json"
    )

    with django_capture_on_commit_callbacks(execute=True):
        notify([user], EventType.LOW_STOCK, title="Stock bas")

    assert mailoutbox == []
    assert api_client.get(URL).json()["count"] == 1


def test_preferences_list_every_event_with_defaults(api_client, org):
    api_client.force_authenticate(UserFactory(organisation=org))
    prefs = {p["event_type"]: p for p in api_client.get(PREFS).json()}
    assert prefs["WO_ASSIGNED"] == {
        "event_type": "WO_ASSIGNED",
        "label": "OT affecté",
        "in_app": True,
        "email": True,
    }


def test_a_user_only_sees_their_own_notifications_and_counts_unread_ones(api_client, org):
    user, other = UserFactory(organisation=org), UserFactory(organisation=org)
    notify([user], EventType.PM_OVERDUE, title="PM en retard")
    notify([other], EventType.PM_OVERDUE, title="Pas pour vous")
    api_client.force_authenticate(user)

    assert [n["title"] for n in api_client.get(URL).json()["results"]] == ["PM en retard"]
    assert api_client.get(f"{URL}unread-count/").json() == {"count": 1}


def test_marking_read_one_then_all(api_client, org):
    user = UserFactory(organisation=org)
    (first,) = notify([user], EventType.PM_OVERDUE, title="A")
    notify([user], EventType.PM_OVERDUE, title="B")
    api_client.force_authenticate(user)

    api_client.post(f"{URL}{first.id}/read/")
    assert api_client.get(f"{URL}unread-count/").json() == {"count": 1}
    assert api_client.post(f"{URL}read-all/").json() == {"updated": 1}
    assert api_client.get(URL, {"unread": "true"}).json()["count"] == 0


def test_granting_a_role_notifies_the_user(
    api_client, org, admin, django_capture_on_commit_callbacks
):
    user, site = UserFactory(organisation=org), SiteFactory(organisation=org, code="SFX")
    role = Role.objects.get(code="technician", organisation__isnull=True)
    api_client.force_authenticate(admin)

    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            "/api/v1/site-memberships/",
            {"user": str(user.id), "site": str(site.id), "role": str(role.id)},
            format="json",
        )

    notification = Notification.objects.get(recipient=user)
    assert (notification.event_type, notification.title) == (
        "ACCESS_GRANTED",
        "Nouvel accès : Technicien — SFX",
    )

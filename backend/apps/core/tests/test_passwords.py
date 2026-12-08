import re
from urllib.parse import parse_qs, urlparse

import pytest
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.services.passwords import send_password_email
from apps.core.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

RESET = "/api/v1/auth/password/reset/"
CONFIRM = "/api/v1/auth/password/reset/confirm/"
CHANGE = "/api/v1/auth/password/change/"
LOGIN = "/api/v1/auth/login/"
NEW = "Maintenance-2026!"


def link_params(body: str) -> dict[str, str]:
    query = parse_qs(urlparse(re.search(r"https?://\S+", body).group(0)).query)
    return {"uid": query["uid"][0], "token": query["token"][0]}


@pytest.fixture
def request_reset(api_client, django_capture_on_commit_callbacks):
    def send(email: str):
        with django_capture_on_commit_callbacks(execute=True):
            return api_client.post(RESET, {"email": email}, format="json")

    return send


def test_a_reset_request_emails_a_one_time_link(request_reset, mailoutbox, settings):
    settings.FRONTEND_URL = "http://gmao.test"
    UserFactory(email="amine@demo.gmao")

    response = request_reset("Amine@Demo.GMAO")

    assert response.status_code == 204
    assert [m.to for m in mailoutbox] == [["amine@demo.gmao"]]
    assert mailoutbox[0].subject == "Réinitialisation de votre mot de passe"
    assert "http://gmao.test/password-reset/confirm?uid=" in mailoutbox[0].body


def test_an_unknown_address_gets_the_same_answer_and_no_email(request_reset, mailoutbox):
    assert request_reset("inconnu@demo.gmao").status_code == 204
    assert mailoutbox == []


def test_a_deactivated_user_receives_no_reset_email(request_reset, mailoutbox):
    UserFactory(email="parti@demo.gmao", is_active=False)
    assert request_reset("parti@demo.gmao").status_code == 204
    assert mailoutbox == []


def test_reset_requests_are_limited_to_three_per_hour(request_reset):
    statuses = [request_reset("amine@demo.gmao").status_code for _ in range(4)]
    assert statuses == [204, 204, 204, 429]


def test_confirming_sets_the_password_and_revokes_open_sessions(
    api_client, request_reset, mailoutbox
):
    user = UserFactory(email="amine@demo.gmao")
    session = RefreshToken.for_user(user)
    request_reset(user.email)

    body = {**link_params(mailoutbox[0].body), "new_password": NEW}
    response = api_client.post(CONFIRM, body, format="json")

    assert response.status_code == 204
    assert BlacklistedToken.objects.filter(token__jti=session["jti"]).exists()
    login = api_client.post(LOGIN, {"email": user.email, "password": NEW}, format="json")
    assert login.status_code == 200


def test_a_reset_link_works_only_once(api_client, request_reset, mailoutbox):
    user = UserFactory(email="amine@demo.gmao")
    request_reset(user.email)
    params = link_params(mailoutbox[0].body)
    api_client.post(CONFIRM, {**params, "new_password": NEW}, format="json")

    second = {**params, "new_password": "Autre-mot-2026!"}
    body = api_client.post(CONFIRM, second, format="json").json()

    assert body["code"] == "invalid_token"
    assert body["detail"] == "Ce lien n'est plus valide. Demandez-en un nouveau."


def test_a_weak_new_password_is_rejected(api_client, request_reset, mailoutbox):
    user = UserFactory(email="amine@demo.gmao")
    request_reset(user.email)
    weak = {**link_params(mailoutbox[0].body), "new_password": "123"}
    body = api_client.post(CONFIRM, weak, format="json").json()
    assert "new_password" in body["errors"]


def test_changing_the_password_requires_the_current_one(api_client):
    api_client.force_authenticate(UserFactory())
    attempt = {"current_password": "faux", "new_password": NEW}
    body = api_client.post(CHANGE, attempt, format="json").json()
    assert body["errors"]["current_password"] == ["Mot de passe actuel incorrect."]


def test_a_user_changes_their_password(api_client):
    user = UserFactory(password="Ancien-mot-2026")
    api_client.force_authenticate(user)

    change = {"current_password": "Ancien-mot-2026", "new_password": NEW}
    response = api_client.post(CHANGE, change, format="json")

    assert response.status_code == 204
    user.refresh_from_db()
    assert user.check_password(NEW)


def test_the_invitation_uses_the_activation_wording(mailoutbox):
    send_password_email(UserFactory(email="nouveau@demo.gmao"), "invite")
    assert mailoutbox[0].subject == "Activez votre compte GMAO Project"

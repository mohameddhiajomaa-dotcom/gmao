import pytest

from apps.people.models import Department, Employee, Team
from apps.people.services import employees, teams
from apps.people.services import organisation as organisation_services
from apps.people.services.org_chart import org_chart

pytestmark = pytest.mark.django_db

URL = "/api/v1/org-chart/"


@pytest.fixture
def tree(org, site, make_employee, manager, titles, make_member):
    """Responsable › 2 chefs › techniciens ; un technicien d'un autre service."""
    other_dept = organisation_services.save_department(
        Department(organisation=org, code="MAG", name="Magasin")
    )
    chief_account = make_member("team_leader", site=site)
    chief_a = make_employee(
        "M0010", "Sami", "Gharbi", job_title=titles["CHEF"], manager=manager, user=chief_account
    )
    chief_b = make_employee("M0011", "Hela", "Karray", job_title=titles["CHEF"], manager=manager)
    team = teams.save_team(Team(site=site, code="EQ-A", name="Équipe A", leader=chief_a))
    tech_a = make_employee("M0020", "Amine", "Ben Ali", manager=chief_a, team=team)
    make_employee("M0021", "Yassine", "Jaziri", manager=chief_b)
    gone = make_employee("M0022", "Nizar", "Hamdi", manager=chief_b)
    employees.deactivate(gone)
    store = make_employee("M0030", "Rania", "Mansouri", manager=chief_b, department=other_dept)
    return {"chief_account": chief_account, "tech_a": tech_a, "store": store, "dept": other_dept}


def names(nodes):
    return [(node["full_name"], names(node["reports"])) for node in nodes]


def test_the_chart_follows_the_reporting_lines(tree):
    nodes = org_chart(Employee.objects.filter(status="ACTIVE"))
    assert names(nodes) == [
        (
            "Karim Trabelsi",
            [
                ("Hela Karray", [("Rania Mansouri", []), ("Yassine Jaziri", [])]),
                ("Sami Gharbi", [("Amine Ben Ali", [])]),
            ],
        )
    ]


def test_people_whose_manager_is_filtered_out_become_roots(api_client, admin, tree):
    api_client.force_authenticate(admin)
    body = api_client.get(URL, {"department": str(tree["dept"].id)}).json()
    assert names(body) == [("Rania Mansouri", [])]


def test_inactive_people_are_hidden_unless_asked(api_client, admin, tree):
    api_client.force_authenticate(admin)
    assert "Nizar Hamdi" not in str(api_client.get(URL).json())
    assert "Nizar Hamdi" in str(api_client.get(URL, {"include_inactive": "true"}).json())


def test_a_team_leader_gets_the_chart_of_their_team(api_client, tree):
    api_client.force_authenticate(tree["chief_account"])
    assert names(api_client.get(URL).json()) == [("Sami Gharbi", [("Amine Ben Ali", [])])]


def test_a_reporting_loop_does_not_hang_the_chart(tree):
    tech = tree["tech_a"]
    # Boucle écrite sans passer par le service (qui l'interdit) : la construction s'arrête.
    Employee.objects.filter(pk=tech.manager_id).update(manager=tech)
    nodes = org_chart(Employee.objects.filter(pk__in=[tech.pk, tech.manager_id]))
    assert len(nodes) == 1


def test_a_storekeeper_cannot_read_the_chart(api_client, make_member, tree):
    api_client.force_authenticate(make_member("storekeeper"))
    assert api_client.get(URL).status_code == 403

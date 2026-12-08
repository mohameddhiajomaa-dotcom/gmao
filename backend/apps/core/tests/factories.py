import factory
from factory.django import DjangoModelFactory

from apps.core.models import Organisation, Role, Site, User

DEFAULT_PASSWORD = "Mot-de-passe-1"


class OrganisationFactory(DjangoModelFactory):
    class Meta:
        model = Organisation

    code = factory.Sequence(lambda n: f"ORG{n}")
    name = factory.Sequence(lambda n: f"Organisation {n}")


class SiteFactory(DjangoModelFactory):
    class Meta:
        model = Site

    organisation = factory.SubFactory(OrganisationFactory)
    code = factory.Sequence(lambda n: f"S{n:02d}")
    name = factory.Sequence(lambda n: f"Site {n}")


class UserFactory(DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    organisation = factory.SubFactory(OrganisationFactory)
    email = factory.Sequence(lambda n: f"user{n}@example.com")
    first_name = "Amira"
    last_name = factory.Sequence(lambda n: f"Test{n}")

    @factory.post_generation
    def password(obj, create, extracted, **kwargs):  # noqa: N805 - convention factory_boy
        obj.set_password(extracted or DEFAULT_PASSWORD)
        if create:
            obj.save(update_fields=["password"])


class RoleFactory(DjangoModelFactory):
    class Meta:
        model = Role

    code = factory.Sequence(lambda n: f"role_{n}")
    name = factory.Sequence(lambda n: f"Rôle {n}")


def grant(user, role_code: str, site=None):
    """Donne à `user` le rôle système `role_code` sur `site` (None = tous les sites)."""
    from apps.core.models import SiteMembership

    role = Role.objects.get(code=role_code, organisation__isnull=True)
    return SiteMembership.objects.create(user=user, site=site, role=role)

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.utils.translation import gettext_lazy as _

from apps.core.models import (
    AuditLogEntry,
    Company,
    CompanyContact,
    CostCenter,
    LookupValue,
    NumberingSequence,
    Organisation,
    Role,
    Site,
    SiteMembership,
    UnitOfMeasure,
    User,
)


@admin.register(Organisation)
class OrganisationAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "country", "currency", "timezone")
    search_fields = ("code", "name")


@admin.register(Site)
class SiteAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "site_type",
        "organisation",
        "country",
        "governorate",
        "is_active",
    )
    list_filter = ("organisation", "site_type", "country", "governorate", "is_active")
    search_fields = ("code", "name")


class SiteMembershipInline(admin.TabularInline):
    model = SiteMembership
    fk_name = "user"
    extra = 0


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    ordering = ("email",)
    list_display = ("email", "full_name", "organisation", "is_active", "is_superuser")
    list_filter = ("organisation", "is_active", "is_superuser")
    search_fields = ("email", "first_name", "last_name")
    inlines = [SiteMembershipInline]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (_("Identité"), {"fields": ("first_name", "last_name", "language")}),
        (_("Organisation"), {"fields": ("organisation", "default_site")}),
        (_("Droits"), {"fields": ("is_active", "is_staff", "is_superuser")}),
        (_("Dates"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {"classes": ("wide",), "fields": ("email", "organisation", "password1", "password2")},
        ),
    )


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "organisation", "is_system")
    list_filter = ("is_system",)
    filter_horizontal = ("permissions",)


@admin.register(AuditLogEntry)
class AuditLogEntryAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "action", "object_repr", "actor", "organisation")
    list_filter = ("action", "content_type")
    search_fields = ("object_repr", "object_pk")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(LookupValue)
class LookupValueAdmin(admin.ModelAdmin):
    list_display = ("domain", "code", "label_fr", "system_category", "rank", "is_active")
    list_filter = ("organisation", "domain", "is_active")
    search_fields = ("code", "label_fr", "label_en")


@admin.register(UnitOfMeasure)
class UnitOfMeasureAdmin(admin.ModelAdmin):
    list_display = ("code", "label", "quantity_kind", "organisation")
    list_filter = ("organisation", "quantity_kind")
    search_fields = ("code", "label")


@admin.register(CostCenter)
class CostCenterAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "site", "is_active")
    list_filter = ("site", "is_active")
    search_fields = ("code", "name")


@admin.register(NumberingSequence)
class NumberingSequenceAdmin(admin.ModelAdmin):
    list_display = ("object_type", "scope_key", "site", "pattern", "reset_policy", "next_value")
    list_filter = ("organisation", "object_type")


class CompanyContactInline(admin.TabularInline):
    model = CompanyContact
    extra = 0


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "country", "status", "organisation")
    list_filter = ("organisation", "status", "country")
    search_fields = ("code", "name", "tax_id")
    inlines = [CompanyContactInline]

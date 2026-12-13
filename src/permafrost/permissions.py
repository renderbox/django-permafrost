"""
This is a permission class that will only work for Django Rest Framework.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from .context import get_context_filter, get_request_context_object
from .models import PermafrostRole, get_categories


def can_assign_role(actor, role, context=None):
    """Check whether an actor can change membership of a role in its context."""
    if not actor.is_authenticated or not actor.is_active:
        return False
    context = context if context is not None else role.get_context_object()
    if context is None or context.pk is None:
        return False
    scope = get_context_filter(context)
    if any(getattr(role, field) != value for field, value in scope.items()):
        return False
    if actor.is_superuser:
        return True

    categories = get_categories()
    rules = {
        key: data["can_assign"]
        for key, data in categories.items()
        if isinstance(data, dict) and "can_assign" in data
    }
    actor_roles = PermafrostRole.objects.filter(group__in=actor.groups.all(), **scope)
    if rules:
        actor_roles = actor_roles.filter(deleted=False)
    if not actor_roles.filter(
        group__permissions__content_type__app_label="permafrost",
        group__permissions__codename="add_user_to_role",
    ).exists():
        return False
    if not rules:
        return True
    for category in actor_roles.values_list("category", flat=True).distinct():
        targets = rules.get(category)
        if targets == "__all__" or (
            isinstance(targets, (list, tuple)) and role.category in targets
        ):
            return True
    return False


try:
    from rest_framework.permissions import BasePermission
except ImportError:
    # If django rest framework is not installed, make it a useless object
    BasePermission = object

# --------------
# DJANGO REST PERMS
# --------------


class PermafrostRESTPermission(BasePermission):

    def has_permission(self, request, view):
        perms = getattr(view, "permission_required", set())
        method_perms = getattr(
            view, "permission_required_" + request.method.lower(), set()
        )

        check_list = list(perms) + list(method_perms)
        user_perms = list(request.user.get_all_permissions())

        # Get the user's perms and check that all the itms in the list are present
        for perm in check_list:
            if perm not in user_perms:
                return False

        return True


class PermafrostRESTSitePermission(BasePermission):
    """
    This is a permission class that will only work for Django Rest Framework.
    This class is expecting a middleware that adds the current site to the request.
    """

    def has_permission(self, request, view):
        perms = getattr(view, "permission_required", set())
        method_perms = getattr(
            view, "permission_required_" + request.method.lower(), set()
        )

        check_list = list(perms) + list(method_perms)

        return has_all_permissions(request, check_list)


# --------------
# PERMS HELPER
# --------------


def has_all_permissions(request, check_list=[]):
    """
    Checks if request.user the given list of permission on the current request.site
    """
    if not check_list or request.user.is_superuser:
        return True

    if not request.user.is_authenticated:
        return False

    has_permission = False

    user_groups_field = get_user_model()._meta.get_field("groups")
    user_groups_query = "group__%s" % user_groups_field.related_query_name()

    user_permissions = Permission.objects.filter(
        **{user_groups_query: request.user},
        **{
            f"group__permafrost_role__{key}": value
            for key, value in get_context_filter(
                get_request_context_object(request)
            ).items()
        },
    )

    for perm in check_list:
        app_label, codename = perm.split(".")
        qry = {}
        qry["content_type__app_label"] = app_label
        if codename:
            qry["codename"] = codename

        if user_permissions.filter(**qry):
            has_permission = True
        else:
            return False

    return has_permission

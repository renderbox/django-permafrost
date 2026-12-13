# from pprint import pprint
# import json

from django.contrib import admin
from django.contrib.auth import get_user_model
from django import forms
from django.shortcuts import render

from .api import services
from .models import PermafrostRole, get_categories
from .permissions import can_assign_role

################
# ADMIN ACTIONS
################


def perms_to_code(modeladmin, request, queryset):

    data = {}

    for role in queryset.all():

        if hasattr(role.category, "name"):
            key = role.category.name.lower()
            label = role.category.name
        else:
            key = role.category
            label = role.get_category_display()

        if (
            key not in data
        ):  # First time though, assume everything available is required
            data[key] = {
                "req": list(role.group.permissions.all()),
                "opt": [],
                "label": label,
            }
        else:
            new_perms = list(role.group.permissions.all())

            for perm in new_perms:
                if perm.pk not in [
                    p.pk for p in data[key]["req"]
                ]:  # If the perm not shared with the previous, make it optional
                    data[key]["opt"].append(perm)

            new_req = []  # Check previous required against the current
            for perm in data[key]["req"]:
                if perm not in new_perms:  # If it's not shared, it's optional
                    data[key]["opt"].append(perm)
                else:  # if it is shared, it's required
                    new_req.append(perm)

            data[key]["req"] = new_req

    # pprint(data, indent=4)

    key_order = list(data.keys())
    key_order.sort()

    result = [
        "from django.utils.translation import gettext_lazy as _\n",
        "PERMAFROST_CATEGORIES = {",
    ]

    for key in key_order:
        result.append("    '{}': {{".format(key))
        result.append("        'label': _('{}'),".format(data[key]["label"]))

        if data[key]["opt"]:
            result.append("        'optional': [")
            for perm in data[key]["opt"]:
                result.append(
                    "            {{'label': _('{}'), 'permission': {} }},".format(
                        perm.name, perm.natural_key()
                    )
                )
            result.append("        ],")
        else:
            result.append("        'optional': [],")

        if data[key]["req"]:
            result.append("        'required': [")
            for perm in data[key]["req"]:
                result.append(
                    "            {{'label': _('{}'), 'permission': {} }},".format(
                        perm.name, perm.natural_key()
                    )
                )
            result.append("        ],")
        else:
            result.append("        'required': [],")

        result.append("    },")
    result.append("}\n")

    # data[key]['optional'] = [{'label':perm.name, 'permission':perm.natural_key()} for perm in data[key].pop('opt')]
    # data[key]['required'] = [{'label':perm.name, 'permission':perm.natural_key()} for perm in data[key].pop('req')]

    return render(
        request,
        "permafrost/admin/perms_to_code.html",
        context={"data": "\n".join(result)},
    )
    # return render(request, 'permafrost/admin/perms_to_code.html', context={'json_data':"PERMAFROST_CATEGORIES = {}".format(json.dumps(data, indent=4))})


perms_to_code.short_description = "Convert Model Permissions to Code"


def create_missing_groups(modeladmin, request, queryset):

    for item in queryset.all():
        # Make sure group exists and create if not after model is saved.
        item.ensure_group()


create_missing_groups.short_description = "Create a Django Group if missing"


###############
# MODEL ADMINS
###############


class RoleAdminForm(forms.ModelForm):
    add_members = forms.ModelMultipleChoiceField(
        queryset=get_user_model().objects.none(), required=False
    )
    remove_members = forms.ModelMultipleChoiceField(
        queryset=get_user_model().objects.none(), required=False
    )

    class Meta:
        model = PermafrostRole
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "add_members" in self.fields:
            self.fields["add_members"].queryset = get_user_model().objects.exclude(
                groups=self.instance.group_id
            )
            self.fields["remove_members"].queryset = services.list_role_users(
                self.instance
            )


class PermafrostRoleAdmin(admin.ModelAdmin):
    form = RoleAdminForm
    readonly_fields = ("slug",)
    list_display = ("name", "category", "group", "context_object", "deleted")
    list_filter = ("category", "deleted", "locked")
    ordering = ("name",)
    actions = [create_missing_groups, perms_to_code]

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if obj is None or not can_assign_role(request.user, obj):
            form.base_fields.pop("add_members", None)
            form.base_fields.pop("remove_members", None)
        return form

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if not request.user.is_superuser and any(
            isinstance(data, dict) and "can_assign" in data
            for data in get_categories().values()
        ):
            fields = (*fields, "group", "site")
            if obj is not None:
                fields = (*fields, "category")
        return fields

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if users := form.cleaned_data.get("remove_members"):
            services.remove_role_users(form.instance, users, actor=request.user)
        if users := form.cleaned_data.get("add_members"):
            services.add_role_users(form.instance, users, actor=request.user)

    @admin.display(description="Context")
    def context_object(self, obj):
        return obj.get_context_object()


# class PermafrostCategoryAdmin(admin.ModelAdmin):
#     readonly_fields = ('slug',)
#     list_display = ('name',)
#     ordering = ('name',)
#     readonly_fields=('slug',)

###############
# REGISTRATION
###############

admin.site.register(PermafrostRole, PermafrostRoleAdmin)
# admin.site.register(PermafrostCategory, PermafrostCategoryAdmin)

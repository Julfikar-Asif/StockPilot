from rest_framework.permissions import BasePermission

MANAGER_GROUP = "manager"
STAFF_GROUP = "staff"


def has_role(user, role):
    return user.is_authenticated and (
        user.is_superuser or user.groups.filter(name=role).exists()
    )


class IsManager(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, MANAGER_GROUP)


class IsStaff(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, STAFF_GROUP)


class IsManagerOrStaff(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, MANAGER_GROUP) or has_role(request.user, STAFF_GROUP)

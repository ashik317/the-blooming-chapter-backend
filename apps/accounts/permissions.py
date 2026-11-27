from rest_framework.permissions import SAFE_METHODS, BasePermission
from apps.accounts.choices import UserRoleChoices


class HasRole(BasePermission):
    """Base class: allow only the roles listed in `allowed_roles`."""

    allowed_roles: tuple = ()

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and (user.is_superuser or user.role in self.allowed_roles)
        )


class IsDirector(HasRole):
    """Full control: users, staff, payments, settings, reports."""
    allowed_roles = (UserRoleChoices.DIRECTOR,)


class IsShopStaff(HasRole):
    """Director or Admin: products, stock, orders, cafe, flowers."""
    allowed_roles = (UserRoleChoices.DIRECTOR, UserRoleChoices.ADMIN)


class IsCustomer(HasRole):
    allowed_roles = (UserRoleChoices.CUSTOMER,)


class IsShopStaffOrReadOnly(BasePermission):
    """Anyone can view (e.g. book list); only Director/Admin can change."""
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return IsShopStaff().has_permission(request, view)


class IsAdminReadOnlyDirectorWrite(BasePermission):
    """Admin can view, only Director can change (e.g. payment settings, reports)."""
    def has_permission(self, request, view):
        if not IsShopStaff().has_permission(request, view):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.is_superuser or request.user.is_director


class IsOwnerOrShopStaff(BasePermission):
    """Customers can only touch their own objects (obj.user); staff can touch all."""
    owner_field = "user"

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.is_superuser or user.is_shop_staff:
            return True
        return getattr(obj, self.owner_field, None) == user
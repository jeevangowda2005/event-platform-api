from rest_framework.permissions import BasePermission
from apps.accounts.permissions import IsFacilitator


class IsEventOwner(BasePermission):
    """
    Object-level permission allowing access only to the Facilitator who created the event.
    """
    def has_object_permission(self, request, view, obj):
        return bool(
            request.user and
            request.user.is_authenticated and
            hasattr(request.user, 'profile') and
            request.user.profile.is_verified and
            obj.created_by == request.user
        )

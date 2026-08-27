from rest_framework.permissions import BasePermission
from apps.accounts.models import Role


class IsVerified(BasePermission):
    """
    Allows access only to authenticated users whose profile is verified.
    """
    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            hasattr(request.user, 'profile') and
            request.user.profile.is_verified
        )


class IsSeeker(BasePermission):
    """
    Allows access only to verified Seekers.
    """
    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            hasattr(request.user, 'profile') and
            request.user.profile.is_verified and
            request.user.profile.role == Role.SEEKER
        )


class IsFacilitator(BasePermission):
    """
    Allows access only to verified Facilitators.
    """
    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            hasattr(request.user, 'profile') and
            request.user.profile.is_verified and
            request.user.profile.role == Role.FACILITATOR
        )

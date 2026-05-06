from rest_framework.permissions import BasePermission


class IsOwnerOrAdmin(BasePermission):
    def has_object_permission(self, request, view, obj):
        return (
            getattr(obj, 'created_by_id', None) == request.user.id
            or request.user.role == 'admin'
        )


class IsAdminRole(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and request.user.role == 'admin'
        )


class IsAnalystOrAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in ('analyst', 'admin')
        )


class IsSurveyOwnerOrAdmin(BasePermission):
    def has_object_permission(self, request, view, obj):
        survey = obj if hasattr(obj, 'created_by_id') else getattr(obj, 'survey', None)
        if survey is None:
            return False
        return (
            getattr(survey, 'created_by_id', None) == request.user.id
            or request.user.role == 'admin'
        )


class IsSectionSurveyOwnerOrAdmin(BasePermission):
    def has_object_permission(self, request, view, obj):
        section = getattr(obj, 'section', None)
        survey = getattr(section, 'survey', None) if section else None
        if survey is None:
            return False
        return (
            getattr(survey, 'created_by_id', None) == request.user.id
            or request.user.role == 'admin'
        )

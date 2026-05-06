from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.permissions import IsAuthenticated

from ..models import AuditLog
from ..permissions import IsAdminRole

_401 = OpenApiResponse(description='Unauthorized.')
_403 = OpenApiResponse(description='Admin role required.')


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ['id', 'user', 'action', 'model_name', 'object_id', 'changes', 'timestamp']
        read_only_fields = fields


@extend_schema_view(
    list=extend_schema(tags=['audit'], summary='List audit log entries', responses={200: AuditLogSerializer(many=True), 401: _401, 403: _403}),
    retrieve=extend_schema(tags=['audit'], summary='Retrieve an audit log entry', responses={200: AuditLogSerializer, 401: _401, 403: _403}),
)
class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer
    queryset = AuditLog.objects.select_related('user').order_by('-timestamp')
    permission_classes = [IsAuthenticated, IsAdminRole]

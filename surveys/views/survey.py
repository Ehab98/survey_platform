from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from ..filters import SurveyFilter
from ..models import Survey, SurveyResponse
from ..permissions import IsAnalystOrAdmin, IsOwnerOrAdmin
from ..serializers import SurveyResponseSerializer, SurveySerializer

_401 = OpenApiResponse(description='Unauthorized.')
_403 = OpenApiResponse(description='Forbidden.')
_404 = OpenApiResponse(description='Not found.')
_400 = OpenApiResponse(description='Validation error.')


@extend_schema_view(
    list=extend_schema(tags=['surveys'], summary='List surveys', responses={200: SurveySerializer(many=True)}, auth=[]),
    retrieve=extend_schema(tags=['surveys'], summary='Retrieve a survey', responses={200: SurveySerializer, 404: _404}, auth=[]),
    create=extend_schema(tags=['surveys'], summary='Create a survey', responses={201: SurveySerializer, 400: _400, 401: _401}),
    update=extend_schema(tags=['surveys'], summary='Replace a survey', responses={200: SurveySerializer, 400: _400, 401: _401, 403: _403, 404: _404}),
    partial_update=extend_schema(tags=['surveys'], summary='Partially update a survey', responses={200: SurveySerializer, 400: _400, 401: _401, 403: _403, 404: _404}),
    destroy=extend_schema(tags=['surveys'], summary='Delete a survey', responses={204: None, 401: _401, 403: _403, 404: _404}),
)
class SurveyViewSet(viewsets.ModelViewSet):
    serializer_class = SurveySerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = SurveyFilter
    search_fields = ['title', 'description']
    ordering_fields = ['created_at', 'updated_at', 'title']
    ordering = ['-created_at']

    def get_queryset(self):
        return Survey.objects.select_related('created_by').prefetch_related(
            'sections__fields__options',
            'sections__fields__triggered_logic',
        )

    def get_permissions(self):
        if self.action in ('list', 'retrieve', 'start'):
            return [AllowAny()]
        if self.action == 'create':
            return [IsAuthenticated(), IsAnalystOrAdmin()]
        return [IsAuthenticated(), IsOwnerOrAdmin()]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    @extend_schema(
        tags=['surveys'],
        summary='Start a survey response',
        request=None,
        responses={
            201: OpenApiResponse(description='Response session created.'),
            400: _400,
            404: _404,
        },
        auth=[],
    )
    @action(detail=True, methods=['post'])
    def start(self, request, pk=None):
        survey = get_object_or_404(Survey, pk=pk, is_active=True)
        data = {
            'survey': str(survey.id),
            'status': SurveyResponse.Status.IN_PROGRESS,
            'ip_address': request.META.get('REMOTE_ADDR'),
        }
        serializer = SurveyResponseSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save(
            respondent=request.user if request.user.is_authenticated else None
        )
        return Response(
            {'id': str(instance.id), 'session_token': instance.session_token},
            status=status.HTTP_201_CREATED,
        )

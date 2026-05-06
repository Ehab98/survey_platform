from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from ..models import Section, Survey
from ..permissions import IsSurveyOwnerOrAdmin
from ..serializers import SectionSerializer

_401 = OpenApiResponse(description='Unauthorized.')
_403 = OpenApiResponse(description='Forbidden.')
_404_survey = OpenApiResponse(description='Survey not found.')
_404_section = OpenApiResponse(description='Section not found.')
_400 = OpenApiResponse(description='Validation error.')

_SURVEY_PK_PARAM = OpenApiParameter('survey_pk', location=OpenApiParameter.PATH, description='UUID of the parent survey.')


@extend_schema_view(
    list=extend_schema(tags=['sections'], summary='List sections', parameters=[_SURVEY_PK_PARAM], responses={200: SectionSerializer(many=True), 401: _401, 404: _404_survey}),
    retrieve=extend_schema(tags=['sections'], summary='Retrieve a section', parameters=[_SURVEY_PK_PARAM], responses={200: SectionSerializer, 401: _401, 404: _404_section}),
    create=extend_schema(tags=['sections'], summary='Create a section', parameters=[_SURVEY_PK_PARAM], responses={201: SectionSerializer, 400: _400, 401: _401, 403: _403, 404: _404_survey}),
    update=extend_schema(tags=['sections'], summary='Replace a section', parameters=[_SURVEY_PK_PARAM], responses={200: SectionSerializer, 400: _400, 401: _401, 403: _403, 404: _404_section}),
    partial_update=extend_schema(tags=['sections'], summary='Partially update a section', parameters=[_SURVEY_PK_PARAM], responses={200: SectionSerializer, 400: _400, 401: _401, 403: _403, 404: _404_section}),
    destroy=extend_schema(tags=['sections'], summary='Delete a section', parameters=[_SURVEY_PK_PARAM], responses={204: None, 401: _401, 403: _403, 404: _404_section}),
)
class SectionViewSet(viewsets.ModelViewSet):
    serializer_class = SectionSerializer
    queryset = Section.objects.none()

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Section.objects.none()
        return (
            Section.objects.filter(survey_id=self.kwargs['survey_pk'])
            .prefetch_related('fields__options', 'fields__triggered_logic')
        )

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsSurveyOwnerOrAdmin()]

    def get_object(self):
        obj = get_object_or_404(
            Section,
            pk=self.kwargs['pk'],
            survey_id=self.kwargs['survey_pk'],
        )
        self.check_object_permissions(self.request, obj)
        return obj

    def perform_create(self, serializer):
        survey = get_object_or_404(Survey, pk=self.kwargs['survey_pk'])
        serializer.save(survey=survey)

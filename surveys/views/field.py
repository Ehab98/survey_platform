from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from ..models import ConditionalLogic, Field, FieldDependency, FieldOption, Section
from ..permissions import IsSectionSurveyOwnerOrAdmin
from ..serializers import (
    ConditionalLogicSerializer,
    FieldDependencySerializer,
    FieldOptionSerializer,
    FieldSerializer,
)

_401 = OpenApiResponse(description='Unauthorized.')
_403 = OpenApiResponse(description='Forbidden.')
_400 = OpenApiResponse(description='Validation error.')

_SECTION_PK = OpenApiParameter('section_pk', location=OpenApiParameter.PATH, description='UUID of the parent section.')
_FIELD_PK = OpenApiParameter('field_pk', location=OpenApiParameter.PATH, description='UUID of the parent field.')


@extend_schema_view(
    list=extend_schema(tags=['fields'], summary='List fields', parameters=[_SECTION_PK], responses={200: FieldSerializer(many=True), 401: _401}),
    retrieve=extend_schema(tags=['fields'], summary='Retrieve a field', parameters=[_SECTION_PK], responses={200: FieldSerializer, 401: _401}),
    create=extend_schema(tags=['fields'], summary='Create a field', parameters=[_SECTION_PK], responses={201: FieldSerializer, 400: _400, 401: _401, 403: _403}),
    update=extend_schema(tags=['fields'], summary='Replace a field', parameters=[_SECTION_PK], responses={200: FieldSerializer, 400: _400, 401: _401, 403: _403}),
    partial_update=extend_schema(tags=['fields'], summary='Partially update a field', parameters=[_SECTION_PK], responses={200: FieldSerializer, 400: _400, 401: _401, 403: _403}),
    destroy=extend_schema(tags=['fields'], summary='Delete a field', parameters=[_SECTION_PK], responses={204: None, 401: _401, 403: _403}),
)
class FieldViewSet(viewsets.ModelViewSet):
    serializer_class = FieldSerializer
    queryset = Field.objects.none()

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Field.objects.none()
        return (
            Field.objects.filter(section_id=self.kwargs['section_pk'])
            .prefetch_related('options', 'triggered_logic')
        )

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsSectionSurveyOwnerOrAdmin()]

    def get_object(self):
        obj = get_object_or_404(
            Field,
            pk=self.kwargs['pk'],
            section_id=self.kwargs['section_pk'],
        )
        self.check_object_permissions(self.request, obj)
        return obj

    def perform_create(self, serializer):
        section = get_object_or_404(Section, pk=self.kwargs['section_pk'])
        serializer.save(section=section)


@extend_schema_view(
    list=extend_schema(tags=['field-options'], summary='List field options', parameters=[_FIELD_PK], responses={200: FieldOptionSerializer(many=True), 401: _401}),
    retrieve=extend_schema(tags=['field-options'], summary='Retrieve a field option', parameters=[_FIELD_PK], responses={200: FieldOptionSerializer, 401: _401}),
    create=extend_schema(tags=['field-options'], summary='Create a field option', parameters=[_FIELD_PK], responses={201: FieldOptionSerializer, 400: _400, 401: _401, 403: _403}),
    update=extend_schema(tags=['field-options'], summary='Replace a field option', parameters=[_FIELD_PK], responses={200: FieldOptionSerializer, 400: _400, 401: _401, 403: _403}),
    partial_update=extend_schema(tags=['field-options'], summary='Partially update a field option', parameters=[_FIELD_PK], responses={200: FieldOptionSerializer, 400: _400, 401: _401, 403: _403}),
    destroy=extend_schema(tags=['field-options'], summary='Delete a field option', parameters=[_FIELD_PK], responses={204: None, 401: _401, 403: _403}),
)
class FieldOptionViewSet(viewsets.ModelViewSet):
    serializer_class = FieldOptionSerializer
    queryset = FieldOption.objects.none()

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return FieldOption.objects.none()
        return FieldOption.objects.filter(field_id=self.kwargs['field_pk'])

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsSectionSurveyOwnerOrAdmin()]

    def get_object(self):
        obj = get_object_or_404(
            FieldOption,
            pk=self.kwargs['pk'],
            field_id=self.kwargs['field_pk'],
        )
        self.check_object_permissions(self.request, obj.field)
        return obj

    def perform_create(self, serializer):
        field = get_object_or_404(Field, pk=self.kwargs['field_pk'])
        serializer.save(field=field)


@extend_schema_view(
    list=extend_schema(tags=['conditional-logic'], summary='List conditional logic rules', parameters=[_FIELD_PK], responses={200: ConditionalLogicSerializer(many=True), 401: _401}),
    retrieve=extend_schema(tags=['conditional-logic'], summary='Retrieve a conditional logic rule', parameters=[_FIELD_PK], responses={200: ConditionalLogicSerializer, 401: _401}),
    create=extend_schema(tags=['conditional-logic'], summary='Create a conditional logic rule', parameters=[_FIELD_PK], responses={201: ConditionalLogicSerializer, 400: _400, 401: _401, 403: _403}),
    update=extend_schema(tags=['conditional-logic'], summary='Replace a conditional logic rule', parameters=[_FIELD_PK], responses={200: ConditionalLogicSerializer, 400: _400, 401: _401, 403: _403}),
    partial_update=extend_schema(tags=['conditional-logic'], summary='Partially update a conditional logic rule', parameters=[_FIELD_PK], responses={200: ConditionalLogicSerializer, 400: _400, 401: _401, 403: _403}),
    destroy=extend_schema(tags=['conditional-logic'], summary='Delete a conditional logic rule', parameters=[_FIELD_PK], responses={204: None, 401: _401, 403: _403}),
)
class ConditionalLogicViewSet(viewsets.ModelViewSet):
    serializer_class = ConditionalLogicSerializer
    queryset = ConditionalLogic.objects.none()

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ConditionalLogic.objects.none()
        return ConditionalLogic.objects.filter(trigger_field_id=self.kwargs['field_pk'])

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsSectionSurveyOwnerOrAdmin()]

    def get_object(self):
        obj = get_object_or_404(
            ConditionalLogic,
            pk=self.kwargs['pk'],
            trigger_field_id=self.kwargs['field_pk'],
        )
        self.check_object_permissions(self.request, obj.trigger_field)
        return obj

    def perform_create(self, serializer):
        field = get_object_or_404(Field, pk=self.kwargs['field_pk'])
        serializer.save(trigger_field=field)


@extend_schema_view(
    list=extend_schema(tags=['field-dependencies'], summary='List field dependencies', parameters=[_FIELD_PK], responses={200: FieldDependencySerializer(many=True), 401: _401}),
    retrieve=extend_schema(tags=['field-dependencies'], summary='Retrieve a field dependency', parameters=[_FIELD_PK], responses={200: FieldDependencySerializer, 401: _401}),
    create=extend_schema(tags=['field-dependencies'], summary='Create a field dependency', parameters=[_FIELD_PK], responses={201: FieldDependencySerializer, 400: _400, 401: _401, 403: _403}),
    update=extend_schema(tags=['field-dependencies'], summary='Replace a field dependency', parameters=[_FIELD_PK], responses={200: FieldDependencySerializer, 400: _400, 401: _401, 403: _403}),
    partial_update=extend_schema(tags=['field-dependencies'], summary='Partially update a field dependency', parameters=[_FIELD_PK], responses={200: FieldDependencySerializer, 400: _400, 401: _401, 403: _403}),
    destroy=extend_schema(tags=['field-dependencies'], summary='Delete a field dependency', parameters=[_FIELD_PK], responses={204: None, 401: _401, 403: _403}),
)
class FieldDependencyViewSet(viewsets.ModelViewSet):
    serializer_class = FieldDependencySerializer
    queryset = FieldDependency.objects.none()

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return FieldDependency.objects.none()
        return FieldDependency.objects.filter(source_field_id=self.kwargs['field_pk'])

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsSectionSurveyOwnerOrAdmin()]

    def get_object(self):
        obj = get_object_or_404(
            FieldDependency,
            pk=self.kwargs['pk'],
            source_field_id=self.kwargs['field_pk'],
        )
        self.check_object_permissions(self.request, obj.source_field)
        return obj

    def perform_create(self, serializer):
        field = get_object_or_404(Field, pk=self.kwargs['field_pk'])
        serializer.save(source_field=field)

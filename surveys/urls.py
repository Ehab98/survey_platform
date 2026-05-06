from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AuditLogViewSet,
    ConditionalLogicViewSet,
    FieldDependencyViewSet,
    FieldOptionViewSet,
    FieldViewSet,
    SectionViewSet,
    SurveyResponseViewSet,
    SurveyViewSet,
)

router = DefaultRouter()
router.register('surveys', SurveyViewSet, basename='survey')
router.register('responses', SurveyResponseViewSet, basename='response')
router.register('audit-logs', AuditLogViewSet, basename='audit-log')

urlpatterns = [
    path('', include(router.urls)),

    # Sections nested under survey
    path(
        'surveys/<uuid:survey_pk>/sections/',
        SectionViewSet.as_view({'get': 'list', 'post': 'create'}),
        name='survey-sections-list',
    ),
    path(
        'surveys/<uuid:survey_pk>/sections/<uuid:pk>/',
        SectionViewSet.as_view({'get': 'retrieve', 'put': 'update', 'patch': 'partial_update', 'delete': 'destroy'}),
        name='survey-sections-detail',
    ),

    # Fields nested under section
    path(
        'sections/<uuid:section_pk>/fields/',
        FieldViewSet.as_view({'get': 'list', 'post': 'create'}),
        name='section-fields-list',
    ),
    path(
        'sections/<uuid:section_pk>/fields/<uuid:pk>/',
        FieldViewSet.as_view({'get': 'retrieve', 'put': 'update', 'patch': 'partial_update', 'delete': 'destroy'}),
        name='section-fields-detail',
    ),

    # Field options nested under field
    path(
        'fields/<uuid:field_pk>/options/',
        FieldOptionViewSet.as_view({'get': 'list', 'post': 'create'}),
        name='field-options-list',
    ),
    path(
        'fields/<uuid:field_pk>/options/<uuid:pk>/',
        FieldOptionViewSet.as_view({'get': 'retrieve', 'put': 'update', 'patch': 'partial_update', 'delete': 'destroy'}),
        name='field-options-detail',
    ),

    # Conditional logic nested under field
    path(
        'fields/<uuid:field_pk>/logic/',
        ConditionalLogicViewSet.as_view({'get': 'list', 'post': 'create'}),
        name='field-logic-list',
    ),
    path(
        'fields/<uuid:field_pk>/logic/<uuid:pk>/',
        ConditionalLogicViewSet.as_view({'get': 'retrieve', 'put': 'update', 'patch': 'partial_update', 'delete': 'destroy'}),
        name='field-logic-detail',
    ),

    # Field dependencies nested under field
    path(
        'fields/<uuid:field_pk>/dependencies/',
        FieldDependencyViewSet.as_view({'get': 'list', 'post': 'create'}),
        name='field-dependencies-list',
    ),
    path(
        'fields/<uuid:field_pk>/dependencies/<uuid:pk>/',
        FieldDependencyViewSet.as_view({'get': 'retrieve', 'put': 'update', 'patch': 'partial_update', 'delete': 'destroy'}),
        name='field-dependencies-detail',
    ),
]

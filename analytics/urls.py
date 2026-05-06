from django.urls import path

from .views import GlobalAnalyticsDashboardView, SurveyLiveAnalyticsView, SurveySnapshotView

urlpatterns = [
    path('analytics/', GlobalAnalyticsDashboardView.as_view(), name='analytics-dashboard'),
    path(
        'analytics/surveys/<uuid:survey_pk>/',
        SurveyLiveAnalyticsView.as_view(),
        name='analytics-survey-live',
    ),
    path(
        'analytics/surveys/<uuid:survey_pk>/snapshot/',
        SurveySnapshotView.as_view(),
        name='analytics-survey-snapshot',
    ),
]

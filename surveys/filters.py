from django_filters import rest_framework as django_filters

from .models import Survey, SurveyResponse


class SurveyFilter(django_filters.FilterSet):
    title = django_filters.CharFilter(lookup_expr='icontains')
    created_after = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='gte')
    created_before = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='lte')
    version_min = django_filters.NumberFilter(field_name='version', lookup_expr='gte')
    version_max = django_filters.NumberFilter(field_name='version', lookup_expr='lte')

    class Meta:
        model = Survey
        fields = {
            'is_active': ['exact'],
            'created_by': ['exact'],
            'version': ['exact'],
        }


class SurveyResponseFilter(django_filters.FilterSet):
    started_after = django_filters.DateTimeFilter(field_name='started_at', lookup_expr='gte')
    started_before = django_filters.DateTimeFilter(field_name='started_at', lookup_expr='lte')
    completed_after = django_filters.DateTimeFilter(field_name='completed_at', lookup_expr='gte')
    completed_before = django_filters.DateTimeFilter(field_name='completed_at', lookup_expr='lte')

    class Meta:
        model = SurveyResponse
        fields = {
            'survey': ['exact'],
            'status': ['exact'],
            'respondent': ['exact'],
        }

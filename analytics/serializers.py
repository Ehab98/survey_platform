from rest_framework import serializers

from .models import SurveyAnalyticsSnapshot


class SurveyAnalyticsSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = SurveyAnalyticsSnapshot
        fields = [
            'id', 'survey', 'total_responses', 'completed_count',
            'in_progress_count', 'abandoned_count', 'completion_rate',
            'field_stats', 'captured_at',
        ]
        read_only_fields = fields

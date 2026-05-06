import uuid

from django.db import models

from surveys.models import Survey


class SurveyAnalyticsSnapshot(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    survey = models.ForeignKey(Survey, on_delete=models.CASCADE, related_name='snapshots')
    total_responses = models.PositiveIntegerField(default=0)
    completed_count = models.PositiveIntegerField(default=0)
    in_progress_count = models.PositiveIntegerField(default=0)
    abandoned_count = models.PositiveIntegerField(default=0)
    completion_rate = models.FloatField(default=0.0)
    field_stats = models.JSONField(default=list)
    captured_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'survey_analytics_snapshots'
        ordering = ['-captured_at']

    def __str__(self):
        return f'{self.survey.title} @ {self.captured_at:%Y-%m-%d %H:%M}'

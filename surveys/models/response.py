import uuid

from django.conf import settings
from django.db import models

from .field import Field
from .survey import Survey


class SurveyResponse(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        IN_PROGRESS = 'in_progress', 'In Progress'
        COMPLETED = 'completed', 'Completed'
        ABANDONED = 'abandoned', 'Abandoned'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    survey = models.ForeignKey(Survey, on_delete=models.CASCADE, related_name='responses')
    respondent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='survey_responses',
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    session_token = models.CharField(max_length=255, unique=True)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = 'survey_responses'
        ordering = ['-started_at']

    def __str__(self):
        return f'{self.survey.title} — {self.status}'


class Answer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    response = models.ForeignKey(
        SurveyResponse, on_delete=models.CASCADE, related_name='answers'
    )
    field = models.ForeignKey(Field, on_delete=models.CASCADE, related_name='answers')
    value_text = models.TextField(blank=True, null=True)
    value_number = models.FloatField(null=True, blank=True)
    value_date = models.DateField(null=True, blank=True)
    value_choices = models.JSONField(null=True, blank=True)
    encrypted_value = models.TextField(blank=True, null=True)
    is_encrypted = models.BooleanField(default=False)

    class Meta:
        db_table = 'answers'
        unique_together = [('response', 'field')]

    def __str__(self):
        return f'{self.response_id} — {self.field.label}'


class AuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='audit_logs',
    )
    action = models.CharField(max_length=50)
    model_name = models.CharField(max_length=100)
    object_id = models.CharField(max_length=255)
    changes = models.JSONField(default=dict)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'audit_logs'
        ordering = ['-timestamp']

    def __str__(self):
        return f'{self.action} on {self.model_name}({self.object_id}) by {self.user_id}'

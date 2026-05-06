import uuid

from django.db import models

from .survey import Section


class Field(models.Model):
    class FieldType(models.TextChoices):
        TEXT = 'text', 'Text'
        TEXTAREA = 'textarea', 'Textarea'
        NUMBER = 'number', 'Number'
        EMAIL = 'email', 'Email'
        DATE = 'date', 'Date'
        TIME = 'time', 'Time'
        DATETIME = 'datetime', 'Datetime'
        RADIO = 'radio', 'Radio'
        CHECKBOX = 'checkbox', 'Checkbox'
        DROPDOWN = 'dropdown', 'Dropdown'
        FILE = 'file', 'File'
        RATING = 'rating', 'Rating'
        SCALE = 'scale', 'Scale'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name='fields')
    label = models.CharField(max_length=255)
    field_type = models.CharField(max_length=20, choices=FieldType.choices)
    is_required = models.BooleanField(default=False)
    is_encrypted = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)
    placeholder = models.CharField(max_length=255, blank=True)
    help_text = models.CharField(max_length=512, blank=True)
    condition = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'fields'
        ordering = ['order']

    def __str__(self):
        return f'{self.section.title} — {self.label}'


class FieldOption(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    field = models.ForeignKey(Field, on_delete=models.CASCADE, related_name='options')
    label = models.CharField(max_length=255)
    value = models.CharField(max_length=255)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'field_options'
        ordering = ['order']

    def __str__(self):
        return f'{self.field.label} — {self.label}'


class ConditionalLogic(models.Model):
    class Operator(models.TextChoices):
        EQUALS = 'equals', 'Equals'
        NOT_EQUALS = 'not_equals', 'Not Equals'
        CONTAINS = 'contains', 'Contains'
        NOT_CONTAINS = 'not_contains', 'Not Contains'
        GREATER_THAN = 'greater_than', 'Greater Than'
        LESS_THAN = 'less_than', 'Less Than'
        IS_EMPTY = 'is_empty', 'Is Empty'
        IS_NOT_EMPTY = 'is_not_empty', 'Is Not Empty'

    class Action(models.TextChoices):
        SHOW = 'show', 'Show'
        HIDE = 'hide', 'Hide'
        REQUIRE = 'require', 'Require'
        SKIP_TO = 'skip_to', 'Skip To'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    trigger_field = models.ForeignKey(
        Field, on_delete=models.CASCADE, related_name='triggered_logic'
    )
    operator = models.CharField(max_length=20, choices=Operator.choices)
    value = models.CharField(max_length=255, blank=True)
    target_field = models.ForeignKey(
        Field,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='targeted_by_logic',
    )
    target_section = models.ForeignKey(
        Section,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='targeted_by_logic',
    )
    action = models.CharField(max_length=20, choices=Action.choices)

    class Meta:
        db_table = 'conditional_logic'

    def __str__(self):
        return f'{self.trigger_field.label} {self.operator}  {self.action}'


class FieldDependency(models.Model):
    class DepType(models.TextChoices):
        CALCULATE = 'calculate', 'Calculate'
        VALIDATE = 'validate', 'Validate'
        PREFILL = 'prefill', 'Prefill'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_field = models.ForeignKey(
        Field, on_delete=models.CASCADE, related_name='outgoing_dependencies'
    )
    target_field = models.ForeignKey(
        Field, on_delete=models.CASCADE, related_name='incoming_dependencies'
    )
    dep_type = models.CharField(max_length=20, choices=DepType.choices)
    rule = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'field_dependencies'

    def __str__(self):
        return f'{self.source_field.label} → {self.target_field.label} ({self.dep_type})'

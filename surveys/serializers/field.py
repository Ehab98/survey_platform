import base64
import hashlib

from cryptography.fernet import Fernet
from django.conf import settings
from rest_framework import serializers

from ..models import ConditionalLogic, Field, FieldDependency, FieldOption

_CHOICE_TYPES = {Field.FieldType.CHECKBOX}
_NUMBER_TYPES = {Field.FieldType.NUMBER, Field.FieldType.RATING, Field.FieldType.SCALE}
_DATE_TYPES = {Field.FieldType.DATE, Field.FieldType.DATETIME}


def _get_fernet():
    key = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


class FieldOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = FieldOption
        fields = ['id', 'field', 'label', 'value', 'order']
        read_only_fields = ['id', 'field']


class ConditionalLogicSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConditionalLogic
        fields = [
            'id', 'trigger_field', 'operator', 'value',
            'target_field', 'target_section', 'action',
        ]
        read_only_fields = ['id', 'trigger_field']

    def validate_operator(self, value):
        valid = [c[0] for c in ConditionalLogic.Operator.choices]
        if value not in valid:
            raise serializers.ValidationError(f"Must be one of: {valid}")
        return value

    def validate_action(self, value):
        valid = [c[0] for c in ConditionalLogic.Action.choices]
        if value not in valid:
            raise serializers.ValidationError(f"Must be one of: {valid}")
        return value

    def validate(self, data):
        if not data.get('target_field') and not data.get('target_section'):
            raise serializers.ValidationError(
                "At least one of target_field or target_section is required."
            )
        return data


class FieldDependencySerializer(serializers.ModelSerializer):
    class Meta:
        model = FieldDependency
        fields = ['id', 'source_field', 'target_field', 'dep_type', 'rule']
        read_only_fields = ['id']

    def validate(self, data):
        source = data.get('source_field')
        target = data.get('target_field')
        if source and target:
            if source == target:
                raise serializers.ValidationError(
                    "source_field and target_field must be different fields."
                )
            if source.section.survey_id != target.section.survey_id:
                raise serializers.ValidationError(
                    "source_field and target_field must belong to the same survey."
                )
        return data


class FieldSerializer(serializers.ModelSerializer):
    options = FieldOptionSerializer(many=True, read_only=True)
    conditional_logic = ConditionalLogicSerializer(
        many=True, read_only=True, source='triggered_logic'
    )

    class Meta:
        model = Field
        fields = [
            'id', 'section', 'label', 'field_type', 'is_required', 'is_encrypted',
            'order', 'placeholder', 'help_text', 'condition',
            'options', 'conditional_logic',
        ]
        read_only_fields = ['id', 'section', 'options', 'conditional_logic']

    def validate_condition(self, value):
        if value is not None and not isinstance(value, dict):
            raise serializers.ValidationError('condition must be a JSON object.')
        return value

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        if self.context.get('_nested_in_section'):
            ret.pop('section', None)
        return ret

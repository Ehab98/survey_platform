import secrets

from rest_framework import serializers

from ..models import Answer, Field, SurveyResponse
from .field import _CHOICE_TYPES, _DATE_TYPES, _NUMBER_TYPES, _get_fernet


class AnswerSerializer(serializers.ModelSerializer):
    value = serializers.JSONField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = Answer
        fields = [
            'id', 'response', 'field', 'value',
            'value_text', 'value_number', 'value_date', 'value_choices',
            'encrypted_value', 'is_encrypted',
        ]
        read_only_fields = [
            'id', 'value_text', 'value_number', 'value_date', 'value_choices', 'is_encrypted'
        ]
        validators = []
        extra_kwargs = {
            'response': {'required': False, 'allow_null': True},
            'encrypted_value': {'write_only': True},
        }

    def validate(self, data):
        data.pop('encrypted_value', None)

        raw_value = data.pop('value', None)
        field: Field | None = data.get('field')

        if raw_value is not None and field is None:
            raise serializers.ValidationError(
                {'field': 'This field is required when a value is provided.'}
            )

        if raw_value is None or field is None:
            return data

        field_type = field.field_type

        if field_type in _CHOICE_TYPES and not isinstance(raw_value, list):
            raise serializers.ValidationError({'value': 'Checkbox fields require a list.'})

        if field.is_encrypted:
            str_value = str(raw_value) if not isinstance(raw_value, str) else raw_value
            data['encrypted_value'] = _get_fernet().encrypt(str_value.encode()).decode()
            data['is_encrypted'] = True
            return data

        if field_type in _CHOICE_TYPES:
            data['value_choices'] = raw_value
        elif field_type in _NUMBER_TYPES:
            try:
                data['value_number'] = float(raw_value)
            except (TypeError, ValueError):
                raise serializers.ValidationError({'value': 'Expected a numeric value.'})
        elif field_type in _DATE_TYPES:
            data['value_date'] = raw_value
        else:
            data['value_text'] = str(raw_value)

        return data

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        if instance.is_encrypted:
            ret['value_text'] = '***'
            ret['value_number'] = None
            ret['value_date'] = None
            ret['value_choices'] = None
        return ret


class SurveyResponseSerializer(serializers.ModelSerializer):
    answers = AnswerSerializer(many=True, required=False)

    class Meta:
        model = SurveyResponse
        fields = [
            'id', 'survey', 'respondent', 'status', 'session_token',
            'started_at', 'completed_at', 'ip_address', 'answers',
        ]
        read_only_fields = ['id', 'respondent', 'started_at']
        extra_kwargs = {
            'session_token': {'required': False},
        }

    def validate(self, data):
        if not data.get('session_token') and not (
            self.instance and self.instance.session_token
        ):
            data['session_token'] = secrets.token_urlsafe(32)

        status = data.get(
            'status', getattr(self.instance, 'status', SurveyResponse.Status.DRAFT)
        )
        if status == SurveyResponse.Status.COMPLETED:
            self._validate_completion(data)

        return data

    def _validate_completion(self, data):
        survey = data.get('survey', getattr(self.instance, 'survey', None))
        if not survey:
            return

        required_ids = set(
            Field.objects.filter(section__survey=survey, is_required=True)
            .values_list('id', flat=True)
        )
        answered_ids = {
            answer_data['field'].id
            for answer_data in data.get('answers', [])
            if answer_data.get('field')
        }
        if self.instance:
            answered_ids |= set(
                self.instance.answers.values_list('field_id', flat=True)
            )

        missing = required_ids - answered_ids
        if missing:
            raise serializers.ValidationError(
                f"Cannot mark as completed: {len(missing)} required field(s) unanswered."
            )

    def create(self, validated_data):
        answers_data = validated_data.pop('answers', [])
        response = SurveyResponse.objects.create(**validated_data)
        self._save_answers(answers_data, response)
        return response

    def update(self, instance, validated_data):
        answers_data = validated_data.pop('answers', [])
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        self._save_answers(answers_data, instance)
        return instance

    @staticmethod
    def _save_answers(answers_data, response):
        for answer_data in answers_data:
            field = answer_data.pop('field', None)
            if field is None:
                continue
            answer_data.pop('response', None)
            Answer.objects.update_or_create(
                response=response,
                field=field,
                defaults=answer_data,
            )

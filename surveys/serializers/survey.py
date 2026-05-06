from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from ..models import Section, Survey
from .field import FieldSerializer


class SectionSerializer(serializers.ModelSerializer):
    fields = FieldSerializer(many=True, read_only=True)

    class Meta:
        model = Section
        fields = [
            'id', 'survey', 'title', 'description',
            'order', 'is_visible', 'condition', 'fields',
        ]
        read_only_fields = ['id', 'survey', 'fields']

    def get_fields(self):
        declared = super().get_fields()
        declared['fields'].context.update({'_nested_in_section': True})
        return declared

    def validate_condition(self, value):
        if value is not None and not isinstance(value, dict):
            raise serializers.ValidationError('condition must be a JSON object.')
        return value

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        if self.context.get('_nested_in_survey'):
            ret.pop('survey', None)
        return ret


class SurveySerializer(serializers.ModelSerializer):
    sections = SectionSerializer(many=True, read_only=True)
    created_by = serializers.SerializerMethodField()

    class Meta:
        model = Survey
        fields = [
            'id', 'title', 'description', 'created_by', 'is_active',
            'version', 'created_at', 'updated_at', 'sections',
        ]
        read_only_fields = [
            'id', 'created_by', 'version', 'created_at', 'updated_at', 'sections'
        ]

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_created_by(self, obj):
        return str(obj.created_by_id) if obj.created_by_id else None

    def get_fields(self):
        declared = super().get_fields()
        declared['sections'].context.update({'_nested_in_survey': True})
        return declared

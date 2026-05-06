from collections import Counter, defaultdict

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ReadOnlyModelViewSet

from surveys.models import Answer, Field, Survey, SurveyResponse
from surveys.permissions import IsAnalystOrAdmin, IsSurveyOwnerOrAdmin

from .models import SurveyAnalyticsSnapshot
from .serializers import SurveyAnalyticsSnapshotSerializer

_TEXT_TYPES = frozenset({'text', 'textarea', 'email'})
_NUMBER_TYPES = frozenset({'number', 'rating', 'scale'})
_CHOICE_TYPES = frozenset({'radio', 'checkbox', 'dropdown'})

_SurveyStatsSchema = inline_serializer(
    name='SurveyStats',
    fields={
        'survey_id': serializers.UUIDField(),
        'title': serializers.CharField(),
        'total_responses': serializers.IntegerField(),
        'completed': serializers.IntegerField(),
        'in_progress': serializers.IntegerField(),
        'abandoned': serializers.IntegerField(),
        'completion_rate': serializers.FloatField(),
        'field_stats': serializers.ListField(child=serializers.DictField()),
    },
)

_DashboardSchema = inline_serializer(
    name='GlobalDashboard',
    fields={
        'total_surveys': serializers.IntegerField(),
        'active_surveys': serializers.IntegerField(),
        'total_responses': serializers.IntegerField(),
        'completed_responses': serializers.IntegerField(),
        'overall_completion_rate': serializers.FloatField(),
        'top_recent_surveys': serializers.ListField(child=serializers.DictField()),
        'generated_at': serializers.DateTimeField(),
    },
)


def _build_field_stats(survey: Survey) -> list[dict]:
    completed_ids = (
        SurveyResponse.objects.filter(survey=survey, status=SurveyResponse.Status.COMPLETED)
        .values_list('id', flat=True)
    )
    answers = (
        Answer.objects.filter(response_id__in=completed_ids)
        .select_related('field')
        .order_by('field__order')
    )

    field_answers: dict[str, list] = defaultdict(list)
    field_meta: dict[str, Field] = {}
    for answer in answers:
        fid = str(answer.field_id)
        field_answers[fid].append(answer)
        field_meta[fid] = answer.field

    stats = []
    for fid, field in field_meta.items():
        ans_list = field_answers[fid]
        entry: dict = {
            'field_id': fid,
            'label': field.label,
            'type': field.field_type,
            'response_count': len(ans_list),
        }
        if field.field_type in _TEXT_TYPES:
            entry['values'] = [a.value_text for a in ans_list if a.value_text and not a.is_encrypted]
        elif field.field_type in _NUMBER_TYPES:
            nums = [a.value_number for a in ans_list if a.value_number is not None]
            if nums:
                entry.update(avg=round(sum(nums) / len(nums), 2), min=min(nums), max=max(nums))
        elif field.field_type in _CHOICE_TYPES:
            counts: Counter = Counter()
            for a in ans_list:
                choices = a.value_choices or []
                counts.update(choices if isinstance(choices, list) else [str(choices)])
            entry['option_counts'] = dict(counts)
        stats.append(entry)
    return stats


@extend_schema(tags=['analytics'])
class SurveyLiveAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=_SurveyStatsSchema)
    def get(self, request, survey_pk):
        survey = get_object_or_404(Survey, pk=survey_pk)
        responses = SurveyResponse.objects.filter(survey=survey)
        total = responses.count()
        completed = responses.filter(status=SurveyResponse.Status.COMPLETED).count()
        in_progress = responses.filter(status=SurveyResponse.Status.IN_PROGRESS).count()
        abandoned = responses.filter(status=SurveyResponse.Status.ABANDONED).count()

        return Response({
            'survey_id': str(survey.id),
            'title': survey.title,
            'total_responses': total,
            'completed': completed,
            'in_progress': in_progress,
            'abandoned': abandoned,
            'completion_rate': round(completed / total * 100, 1) if total else 0.0,
            'field_stats': _build_field_stats(survey),
        })


@extend_schema(tags=['analytics'])
class SurveySnapshotView(APIView):
    permission_classes = [IsAuthenticated, IsAnalystOrAdmin]

    @extend_schema(request=None, responses={201: SurveyAnalyticsSnapshotSerializer})
    def post(self, request, survey_pk):
        survey = get_object_or_404(Survey, pk=survey_pk)
        self.check_object_permissions(request, survey)

        responses = SurveyResponse.objects.filter(survey=survey)
        total = responses.count()
        completed = responses.filter(status=SurveyResponse.Status.COMPLETED).count()
        in_progress = responses.filter(status=SurveyResponse.Status.IN_PROGRESS).count()
        abandoned = responses.filter(status=SurveyResponse.Status.ABANDONED).count()

        snapshot = SurveyAnalyticsSnapshot.objects.create(
            survey=survey,
            total_responses=total,
            completed_count=completed,
            in_progress_count=in_progress,
            abandoned_count=abandoned,
            completion_rate=round(completed / total * 100, 1) if total else 0.0,
            field_stats=_build_field_stats(survey),
        )
        return Response(
            SurveyAnalyticsSnapshotSerializer(snapshot).data,
            status=status.HTTP_201_CREATED,
        )


class SurveySnapshotListView(ReadOnlyModelViewSet):
    serializer_class = SurveyAnalyticsSnapshotSerializer
    permission_classes = [IsAuthenticated]
    queryset = SurveyAnalyticsSnapshot.objects.none()

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return SurveyAnalyticsSnapshot.objects.none()
        return SurveyAnalyticsSnapshot.objects.filter(survey_id=self.kwargs['survey_pk'])


@extend_schema(tags=['analytics'])
class GlobalAnalyticsDashboardView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=_DashboardSchema)
    def get(self, request):
        total_surveys = Survey.objects.count()
        active_surveys = Survey.objects.filter(is_active=True).count()
        total_responses = SurveyResponse.objects.count()
        completed_responses = SurveyResponse.objects.filter(
            status=SurveyResponse.Status.COMPLETED
        ).count()

        top_surveys = list(
            Survey.objects.filter(is_active=True)
            .order_by('-created_at')[:5]
            .values('id', 'title', 'created_at')
        )

        return Response({
            'total_surveys': total_surveys,
            'active_surveys': active_surveys,
            'total_responses': total_responses,
            'completed_responses': completed_responses,
            'overall_completion_rate': (
                round(completed_responses / total_responses * 100, 1)
                if total_responses else 0.0
            ),
            'top_recent_surveys': top_surveys,
            'generated_at': timezone.now(),
        })

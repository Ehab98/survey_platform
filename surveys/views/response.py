from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view, inline_serializer
from rest_framework import filters, mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .. import logic
from ..filters import SurveyResponseFilter
from ..models import SurveyResponse
from ..serializers import SurveyResponseSerializer

_403 = OpenApiResponse(description='Forbidden.')
_404 = OpenApiResponse(description='Not found.')
_400 = OpenApiResponse(description='Validation error.')

_SubmitResponseSchema = inline_serializer(
    name='SubmitResponse',
    fields={
        'id': serializers.UUIDField(),
        'survey': serializers.UUIDField(),
        'status': serializers.CharField(),
        'session_token': serializers.CharField(),
        'started_at': serializers.DateTimeField(),
        'completed_at': serializers.DateTimeField(allow_null=True),
        'answers': serializers.ListField(child=serializers.DictField()),
        'visibility': serializers.DictField(child=serializers.BooleanField()),
        'resolved_options': serializers.DictField(child=serializers.ListField(child=serializers.CharField())),
    },
)


@extend_schema_view(
    retrieve=extend_schema(tags=['responses'], summary='Retrieve a survey response', responses={200: SurveyResponseSerializer, 403: _403, 404: _404}),
)
class SurveyResponseViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = SurveyResponseSerializer
    permission_classes = [AllowAny]
    queryset = SurveyResponse.objects.select_related('survey').prefetch_related('answers')
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_class = SurveyResponseFilter
    ordering_fields = ['started_at', 'completed_at', 'status']

    def _check_access(self, request, response):
        if request.user.is_authenticated:
            if (
                response.respondent_id == request.user.id
                or response.survey.created_by_id == request.user.id
                or request.user.role == 'admin'
            ):
                return
        token = request.headers.get('X-Session-Token') or request.query_params.get('session_token')
        if token and token == response.session_token:
            return
        raise PermissionDenied("You do not have access to this response.")

    def retrieve(self, request, *args, **kwargs):
        response = self.get_object()
        self._check_access(request, response)
        return Response(self.get_serializer(response).data)

    @extend_schema(
        tags=['responses'],
        summary='Submit answers',
        request=SurveyResponseSerializer,
        responses={200: _SubmitResponseSchema, 400: _400, 403: _403, 404: _404},
    )
    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        response = self.get_object()
        self._check_access(request, response)
        if response.status == SurveyResponse.Status.COMPLETED:
            return Response(
                {'detail': 'This response is already completed.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = self.get_serializer(response, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        incoming = serializer.validated_data.get('answers', [])
        visibility = logic.evaluate_conditions(response, incoming)
        resolved = logic.resolve_dependencies(response, incoming)

        serializer.save()
        return Response({
            **serializer.data,
            'visibility': visibility,
            'resolved_options': resolved,
        })

    @extend_schema(
        tags=['responses'],
        summary='Complete a response',
        request=None,
        responses={200: SurveyResponseSerializer, 400: _400, 403: _403, 404: _404},
    )
    @action(detail=True, methods=['patch'])
    def complete(self, request, pk=None):
        response = self.get_object()
        self._check_access(request, response)
        serializer = self.get_serializer(
            response,
            data={'status': SurveyResponse.Status.COMPLETED},
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save(completed_at=timezone.now())
        return Response(serializer.data)

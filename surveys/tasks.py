import csv
import json
import logging
import os
from collections import Counter, defaultdict
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.utils import timezone

from surveys.models import Answer, Field, Survey, SurveyResponse

logger = logging.getLogger(__name__)

_TEXT_TYPES = {'text', 'textarea', 'email'}
_NUMBER_TYPES = {'number', 'rating', 'scale'}
_CHOICE_TYPES = {'radio', 'checkbox', 'dropdown'}


def _get_answer_value(answer):
    if answer.is_encrypted:
        return '[encrypted]'
    if answer.value_choices is not None:
        return answer.value_choices
    if answer.value_number is not None:
        return answer.value_number
    if answer.value_date is not None:
        return str(answer.value_date)
    return answer.value_text


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def generate_survey_report(self, survey_id: str) -> dict:
    try:
        survey = Survey.objects.get(pk=survey_id)
    except Survey.DoesNotExist:
        logger.error('generate_survey_report: survey %s not found', survey_id)
        return {}

    responses = SurveyResponse.objects.filter(survey=survey)
    by_status = dict(Counter(responses.values_list('status', flat=True)))

    completed_ids = responses.filter(
        status=SurveyResponse.Status.COMPLETED
    ).values_list('id', flat=True)

    answers = (
        Answer.objects.filter(response_id__in=completed_ids)
        .select_related('field')
        .order_by('field__order')
    )

    field_answers: dict[str, list] = defaultdict(list)
    field_meta: dict[str, Field] = {}
    for answer in answers:
        field_answers[str(answer.field_id)].append(answer)
        field_meta[str(answer.field_id)] = answer.field

    fields_summary = []
    for field_id, field in field_meta.items():
        ans_list = field_answers[field_id]
        summary: dict = {
            'field_id': field_id,
            'label': field.label,
            'type': field.field_type,
            'response_count': len(ans_list),
        }

        if field.field_type in _TEXT_TYPES:
            summary['values'] = [
                a.value_text for a in ans_list if a.value_text and not a.is_encrypted
            ]
        elif field.field_type in _NUMBER_TYPES:
            numbers = [a.value_number for a in ans_list if a.value_number is not None]
            if numbers:
                summary['avg'] = round(sum(numbers) / len(numbers), 2)
                summary['min'] = min(numbers)
                summary['max'] = max(numbers)
        elif field.field_type in _CHOICE_TYPES:
            counts: Counter = Counter()
            for a in ans_list:
                choices = a.value_choices or []
                if isinstance(choices, list):
                    counts.update(choices)
                else:
                    counts[str(choices)] += 1
            summary['option_counts'] = dict(counts)

        fields_summary.append(summary)

    report = {
        'survey_id': survey_id,
        'title': survey.title,
        'total_responses': responses.count(),
        'by_status': by_status,
        'fields': fields_summary,
    }

    cache.set(f'survey_report:{survey_id}', report, timeout=60 * 60 * 24)
    logger.info('generate_survey_report: cached report for survey %s', survey_id)
    return report


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def export_survey_data(self, survey_id: str, format: str = 'csv') -> str:
    if format not in ('csv', 'json'):
        raise ValueError(f'Unsupported export format: {format}')

    try:
        survey = Survey.objects.get(pk=survey_id)
    except Survey.DoesNotExist:
        logger.error('export_survey_data: survey %s not found', survey_id)
        return ''

    exports_dir = os.path.join(settings.MEDIA_ROOT, 'exports')
    os.makedirs(exports_dir, exist_ok=True)

    filepath = os.path.join(exports_dir, f'survey_{survey_id}.{format}')

    responses = (
        SurveyResponse.objects.filter(
            survey=survey, status=SurveyResponse.Status.COMPLETED
        )
        .prefetch_related('answers__field')
        .order_by('started_at')
    )

    fields = (
        Field.objects.filter(section__survey=survey)
        .order_by('section__order', 'order')
    )
    field_map = {str(f.id): f.label for f in fields}
    field_ids = [str(f.id) for f in fields]

    if format == 'csv':
        with open(filepath, 'w', newline='', encoding='utf-8') as fh:
            writer = csv.writer(fh)
            writer.writerow(
                ['response_id', 'respondent', 'started_at', 'completed_at']
                + [field_map[fid] for fid in field_ids]
            )
            for resp in responses:
                answer_by_field = {
                    str(a.field_id): _get_answer_value(a) for a in resp.answers.all()
                }
                row = [
                    str(resp.id),
                    str(resp.respondent_id or ''),
                    resp.started_at.isoformat(),
                    resp.completed_at.isoformat() if resp.completed_at else '',
                ] + [str(answer_by_field.get(fid, '')) for fid in field_ids]
                writer.writerow(row)
    else:
        data = []
        for resp in responses:
            answer_by_field = {
                str(a.field_id): _get_answer_value(a) for a in resp.answers.all()
            }
            data.append({
                'response_id': str(resp.id),
                'respondent': str(resp.respondent_id or ''),
                'started_at': resp.started_at.isoformat(),
                'completed_at': resp.completed_at.isoformat() if resp.completed_at else None,
                'answers': {field_map[fid]: answer_by_field.get(fid) for fid in field_ids},
            })
        with open(filepath, 'w', encoding='utf-8') as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)

    logger.info('export_survey_data: wrote %s export to %s', format, filepath)
    return filepath


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def send_survey_invitations(self, survey_id: str, email_list: list[str]) -> dict:
    try:
        survey = Survey.objects.get(pk=survey_id)
    except Survey.DoesNotExist:
        logger.error('send_survey_invitations: survey %s not found', survey_id)
        return {'sent': 0, 'failed': 0}

    subject = f"You're invited to complete: {survey.title}"
    base_url = getattr(settings, 'SURVEY_BASE_URL', 'http://localhost:8000')
    survey_url = f'{base_url}/surveys/{survey_id}/'

    sent = failed = 0
    for email in email_list:
        body = (
            f'Hello,\n\n'
            f'You have been invited to participate in the survey "{survey.title}".\n\n'
            f'Click the link below to begin:\n{survey_url}\n\n'
            f'Thank you!'
        )
        try:
            send_mail(
                subject=subject,
                message=body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email],
                fail_silently=False,
            )
            sent += 1
        except Exception as exc:
            logger.warning('send_survey_invitations: failed to send to %s: %s', email, exc)
            failed += 1

    logger.info(
        'send_survey_invitations: survey=%s sent=%d failed=%d', survey_id, sent, failed
    )
    return {'sent': sent, 'failed': failed}


@shared_task
def cleanup_partial_responses(days: int = 7) -> dict:
    from surveys.models import SurveyResponse

    cutoff = timezone.now() - timedelta(days=days)
    qs = SurveyResponse.objects.filter(
        status__in=[SurveyResponse.Status.DRAFT, SurveyResponse.Status.IN_PROGRESS],
        started_at__lt=cutoff,
    )
    count, _ = qs.delete()
    logger.info('cleanup_partial_responses: deleted %d stale responses (cutoff=%s)', count, cutoff)
    return {'deleted': count}

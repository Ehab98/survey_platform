import os
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from surveys.models import Answer, SurveyResponse
from surveys.tasks import (
    cleanup_partial_responses,
    export_survey_data,
    generate_survey_report,
    send_survey_invitations,
)

from .factories import (
    AnswerFactory,
    FieldFactory,
    SectionFactory,
    SurveyFactory,
    SurveyResponseFactory,
)


def _make_completed_response(survey, **field_kwargs):
    """Helper: create a COMPLETED response with one answered field."""
    section = SectionFactory(survey=survey)
    field = FieldFactory(section=section, **field_kwargs)
    response = SurveyResponseFactory(
        survey=survey,
        status=SurveyResponse.Status.COMPLETED,
        completed_at=timezone.now(),
    )
    return response, field

class TestGenerateSurveyReport(TestCase):
    def setUp(self):
        cache.clear()

    def test_returns_report_dict(self):
        survey = SurveyFactory()
        result = generate_survey_report.apply(args=[str(survey.id)]).get()
        self.assertIsInstance(result, dict)
        self.assertEqual(result['survey_id'], str(survey.id))
        self.assertEqual(result['title'], survey.title)

    def test_total_responses_counted(self):
        survey = SurveyFactory()
        SurveyResponseFactory.create_batch(3, survey=survey, status=SurveyResponse.Status.COMPLETED)
        result = generate_survey_report.apply(args=[str(survey.id)]).get()
        self.assertEqual(result['total_responses'], 3)

    def test_by_status_aggregation(self):
        survey = SurveyFactory()
        SurveyResponseFactory(survey=survey, status=SurveyResponse.Status.COMPLETED)
        SurveyResponseFactory(survey=survey, status=SurveyResponse.Status.DRAFT)
        result = generate_survey_report.apply(args=[str(survey.id)]).get()
        self.assertIn('completed', result['by_status'])
        self.assertIn('draft', result['by_status'])

    def test_text_field_includes_values_list(self):
        from surveys.models import Field as F
        survey = SurveyFactory()
        response, field = _make_completed_response(survey, field_type=F.FieldType.TEXT)
        Answer.objects.create(response=response, field=field, value_text='great product')
        result = generate_survey_report.apply(args=[str(survey.id)]).get()
        field_summary = next(f for f in result['fields'] if f['field_id'] == str(field.id))
        self.assertIn('values', field_summary)
        self.assertIn('great product', field_summary['values'])

    def test_number_field_computes_avg_min_max(self):
        from surveys.models import Field as F
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        field = FieldFactory(section=section, field_type=F.FieldType.NUMBER)
        for n in [10.0, 20.0, 30.0]:
            resp = SurveyResponseFactory(
                survey=survey, status=SurveyResponse.Status.COMPLETED,
                completed_at=timezone.now(),
            )
            Answer.objects.create(response=resp, field=field, value_number=n)
        result = generate_survey_report.apply(args=[str(survey.id)]).get()
        field_summary = next(f for f in result['fields'] if f['field_id'] == str(field.id))
        self.assertAlmostEqual(field_summary['avg'], 20.0)
        self.assertAlmostEqual(field_summary['min'], 10.0)
        self.assertAlmostEqual(field_summary['max'], 30.0)

    def test_radio_field_computes_option_counts(self):
        from surveys.models import Field as F
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        field = FieldFactory(section=section, field_type=F.FieldType.RADIO)
        for choice in ['yes', 'yes', 'no']:
            resp = SurveyResponseFactory(
                survey=survey, status=SurveyResponse.Status.COMPLETED,
                completed_at=timezone.now(),
            )
            Answer.objects.create(response=resp, field=field, value_text=choice)
        result = generate_survey_report.apply(args=[str(survey.id)]).get()
        field_summary = next(f for f in result['fields'] if f['field_id'] == str(field.id))
        self.assertEqual(field_summary['response_count'], 3)

    def test_report_cached_after_generation(self):
        survey = SurveyFactory()
        generate_survey_report.apply(args=[str(survey.id)]).get()
        cached = cache.get(f'survey_report:{survey.id}')
        self.assertIsNotNone(cached)
        self.assertEqual(cached['survey_id'], str(survey.id))

    def test_nonexistent_survey_returns_empty_dict(self):
        import uuid
        result = generate_survey_report.apply(args=[str(uuid.uuid4())]).get()
        self.assertEqual(result, {})

class TestExportSurveyData(TestCase):
    def test_csv_export_creates_file(self):
        from surveys.models import Field as F
        survey = SurveyFactory()
        response, field = _make_completed_response(survey)
        Answer.objects.create(response=response, field=field, value_text='export me')
        filepath = export_survey_data.apply(args=[str(survey.id), 'csv']).get()
        self.assertTrue(filepath)
        self.assertTrue(os.path.exists(filepath))
        with open(filepath) as f:
            content = f.read()
        self.assertIn('export me', content)

    def test_csv_export_has_headers(self):
        survey = SurveyFactory()
        _make_completed_response(survey)
        filepath = export_survey_data.apply(args=[str(survey.id), 'csv']).get()
        with open(filepath) as f:
            first_line = f.readline()
        self.assertIn('response_id', first_line)
        self.assertIn('started_at', first_line)

    def test_json_export_creates_file(self):
        survey = SurveyFactory()
        response, field = _make_completed_response(survey)
        Answer.objects.create(response=response, field=field, value_text='json val')
        filepath = export_survey_data.apply(args=[str(survey.id), 'json']).get()
        self.assertTrue(os.path.exists(filepath))
        import json
        with open(filepath) as f:
            data = json.load(f)
        self.assertIsInstance(data, list)
        self.assertEqual(str(data[0]['response_id']), str(response.id))

    def test_invalid_format_raises_value_error(self):
        survey = SurveyFactory()
        with self.assertRaises(ValueError):
            export_survey_data.apply(args=[str(survey.id), 'xml']).get()

    def test_nonexistent_survey_returns_empty_string(self):
        import uuid
        filepath = export_survey_data.apply(args=[str(uuid.uuid4()), 'csv']).get()
        self.assertEqual(filepath, '')

    def test_export_omits_incomplete_responses(self):
        survey = SurveyFactory()
        SurveyResponseFactory(survey=survey, status=SurveyResponse.Status.IN_PROGRESS)
        filepath = export_survey_data.apply(args=[str(survey.id), 'json']).get()
        import json
        with open(filepath) as f:
            data = json.load(f)
        self.assertEqual(len(data), 0)

class TestSendSurveyInvitations(TestCase):
    @patch('surveys.tasks.send_mail')
    def test_sends_email_to_each_recipient(self, mock_mail):
        mock_mail.return_value = 1
        survey = SurveyFactory()
        emails = ['a@example.com', 'b@example.com', 'c@example.com']
        result = send_survey_invitations.apply(args=[str(survey.id), emails]).get()
        self.assertEqual(result['sent'], 3)
        self.assertEqual(result['failed'], 0)
        self.assertEqual(mock_mail.call_count, 3)

    @patch('surveys.tasks.send_mail', side_effect=Exception('SMTP error'))
    def test_counts_failures_without_crashing(self, mock_mail):
        survey = SurveyFactory()
        result = send_survey_invitations.apply(
            args=[str(survey.id), ['x@example.com', 'y@example.com']]
        ).get()
        self.assertEqual(result['failed'], 2)
        self.assertEqual(result['sent'], 0)

    @patch('surveys.tasks.send_mail')
    def test_partial_failure_isolated(self, mock_mail):
        mock_mail.side_effect = [None, Exception('bounce'), None]
        survey = SurveyFactory()
        result = send_survey_invitations.apply(
            args=[str(survey.id), ['a@x.com', 'b@x.com', 'c@x.com']]
        ).get()
        self.assertEqual(result['sent'], 2)
        self.assertEqual(result['failed'], 1)

    @patch('surveys.tasks.send_mail')
    def test_email_body_contains_survey_url(self, mock_mail):
        survey = SurveyFactory()
        send_survey_invitations.apply(args=[str(survey.id), ['t@example.com']]).get()
        _, kwargs = mock_mail.call_args
        body = kwargs.get('message', mock_mail.call_args[0][1] if mock_mail.call_args[0] else '')
        # send_mail(subject, message, ...) — positional
        call_args = mock_mail.call_args
        message_arg = call_args[1].get('message') or call_args[0][1]
        self.assertIn(str(survey.id), message_arg)

    def test_nonexistent_survey_returns_zero_counts(self):
        import uuid
        result = send_survey_invitations.apply(
            args=[str(uuid.uuid4()), ['t@example.com']]
        ).get()
        self.assertEqual(result, {'sent': 0, 'failed': 0})

class TestCleanupPartialResponses(TestCase):
    def test_deletes_old_draft_responses(self):
        from datetime import timedelta
        from django.utils import timezone
        survey = SurveyFactory()
        old = SurveyResponseFactory(survey=survey, status=SurveyResponse.Status.DRAFT)
        SurveyResponse.objects.filter(pk=old.pk).update(
            started_at=timezone.now() - timedelta(days=10)
        )
        result = cleanup_partial_responses.apply(kwargs={'days': 7}).get()
        self.assertGreaterEqual(result['deleted'], 1)
        self.assertFalse(SurveyResponse.objects.filter(pk=old.pk).exists())

    def test_deletes_old_in_progress_responses(self):
        from datetime import timedelta
        from django.utils import timezone
        survey = SurveyFactory()
        old = SurveyResponseFactory(survey=survey, status=SurveyResponse.Status.IN_PROGRESS)
        SurveyResponse.objects.filter(pk=old.pk).update(
            started_at=timezone.now() - timedelta(days=8)
        )
        result = cleanup_partial_responses.apply(kwargs={'days': 7}).get()
        self.assertGreaterEqual(result['deleted'], 1)

    def test_preserves_recent_responses(self):
        survey = SurveyFactory()
        recent = SurveyResponseFactory(survey=survey, status=SurveyResponse.Status.DRAFT)
        cleanup_partial_responses.apply(kwargs={'days': 7}).get()
        self.assertTrue(SurveyResponse.objects.filter(pk=recent.pk).exists())

    def test_preserves_completed_responses(self):
        from datetime import timedelta
        from django.utils import timezone
        survey = SurveyFactory()
        completed = SurveyResponseFactory(survey=survey, status=SurveyResponse.Status.COMPLETED)
        SurveyResponse.objects.filter(pk=completed.pk).update(
            started_at=timezone.now() - timedelta(days=30)
        )
        cleanup_partial_responses.apply(kwargs={'days': 7}).get()
        self.assertTrue(SurveyResponse.objects.filter(pk=completed.pk).exists())

    def test_returns_deleted_count(self):
        from datetime import timedelta
        from django.utils import timezone
        survey = SurveyFactory()
        old_responses = SurveyResponseFactory.create_batch(
            3, survey=survey, status=SurveyResponse.Status.DRAFT
        )
        SurveyResponse.objects.filter(pk__in=[r.pk for r in old_responses]).update(
            started_at=timezone.now() - timedelta(days=14)
        )
        result = cleanup_partial_responses.apply(kwargs={'days': 7}).get()
        self.assertGreaterEqual(result['deleted'], 3)

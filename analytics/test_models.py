from django.test import TestCase

from analytics.models import SurveyAnalyticsSnapshot
from surveys.tests.factories import SurveyFactory


class TestSurveyAnalyticsSnapshotModel(TestCase):
    def setUp(self):
        self.survey = SurveyFactory()

    def test_str(self):
        snapshot = SurveyAnalyticsSnapshot.objects.create(survey=self.survey)
        expected = f"{self.survey.title} @ {snapshot.captured_at:%Y-%m-%d %H:%M}"
        self.assertEqual(str(snapshot), expected)

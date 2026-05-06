from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

try:
    from simple_history.middleware import HistoryRequestMiddleware
except ImportError:
    HistoryRequestMiddleware = None

from .models import AuditLog, Field, FieldOption, Section, Survey, SurveyResponse

_TRACKED_MODELS = frozenset({Survey, Section, Field, FieldOption, SurveyResponse})


def _current_user():
    try:
        return HistoryRequestMiddleware.get_current_user()
    except Exception:
        return None


def _write_log(action: str, instance) -> None:
    AuditLog.objects.create(
        user=_current_user(),
        action=action,
        model_name=instance.__class__.__name__,
        object_id=str(instance.pk),
        changes={},
    )


@receiver(post_save)
def _on_save(sender, instance, created, **kwargs):
    if sender not in _TRACKED_MODELS:
        return
    _write_log('create' if created else 'update', instance)


@receiver(post_delete)
def _on_delete(sender, instance, **kwargs):
    if sender not in _TRACKED_MODELS:
        return
    _write_log('delete', instance)

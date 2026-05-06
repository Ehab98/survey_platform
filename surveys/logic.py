from __future__ import annotations

from typing import Any

from rest_framework.exceptions import ValidationError

from .models import Field, FieldDependency, SurveyResponse


def _op_eq(actual, expected) -> bool:
    return str(actual) == str(expected)

def _op_neq(actual, expected) -> bool:
    return str(actual) != str(expected)

def _op_gt(actual, expected) -> bool:
    return float(actual) > float(expected)

def _op_lt(actual, expected) -> bool:
    return float(actual) < float(expected)

def _op_contains(actual, expected) -> bool:
    return str(expected).lower() in str(actual).lower()

def _op_in(actual, expected) -> bool:
    haystack = expected if isinstance(expected, list) else [expected]
    return str(actual) in [str(h) for h in haystack]


_OPERATORS: dict[str, Any] = {
    'eq':       _op_eq,
    'neq':      _op_neq,
    'gt':       _op_gt,
    'lt':       _op_lt,
    'contains': _op_contains,
    'in':       _op_in,
}


def _extract_value(typed: dict | object, is_model: bool = False) -> Any:
    for key in ('value_choices', 'value_number', 'value_date', 'value_text'):
        v = getattr(typed, key) if is_model else typed.get(key)
        if v is not None:
            return v
    return None


def _build_answer_map(response: SurveyResponse, incoming: list[dict]) -> dict[str, Any]:
    answer_map: dict[str, Any] = {}

    for answer in response.answers.all():
        if not answer.is_encrypted:
            val = _extract_value(answer, is_model=True)
            if val is not None:
                answer_map[str(answer.field_id)] = val

    for answer_data in incoming:
        field = answer_data.get('field')
        if field is None:
            continue
        val = _extract_value(answer_data)
        if val is not None:
            answer_map[str(field.id)] = val

    return answer_map


def _eval_condition(condition: dict, answer_map: dict[str, Any]) -> bool:
    if not condition or not isinstance(condition, dict):
        return True

    field_id = str(condition.get('field_id', ''))
    if not field_id:
        return True

    operator = condition.get('operator', 'eq')
    expected = condition.get('value')
    actual = answer_map.get(field_id)

    if actual is None:
        return False

    fn = _OPERATORS.get(operator)
    if fn is None:
        return True

    try:
        return fn(actual, expected)
    except (TypeError, ValueError):
        return False


def evaluate_conditions(
    response: SurveyResponse,
    incoming: list[dict],
) -> dict[str, bool]:
    answer_map = _build_answer_map(response, incoming)
    visibility: dict[str, bool] = {}

    sections = (
        response.survey.sections
        .prefetch_related('fields')
        .all()
    )

    for section in sections:
        section_visible = _eval_condition(section.condition, answer_map)
        visibility[str(section.id)] = section_visible

        for field in section.fields.all():
            field_visible = section_visible and _eval_condition(field.condition, answer_map)
            visibility[str(field.id)] = field_visible

    return visibility


def resolve_dependencies(
    response: SurveyResponse,
    incoming: list[dict],
) -> dict[str, list[str]]:
    answer_map = _build_answer_map(response, incoming)
    resolved: dict[str, list[str]] = {}

    deps = (
        FieldDependency.objects
        .filter(
            source_field__section__survey=response.survey,
            dep_type=FieldDependency.DepType.PREFILL,
        )
        .select_related('source_field', 'target_field')
        .prefetch_related('target_field__options')
    )

    for dep in deps:
        source_value = answer_map.get(str(dep.source_field_id))
        if source_value is None:
            continue

        match_field = (dep.rule or {}).get('match_field', 'value')
        valid_ids = [
            str(opt.id)
            for opt in dep.target_field.options.all()
            if str(getattr(opt, match_field, '')) == str(source_value)
        ]
        resolved[str(dep.target_field_id)] = valid_ids

    return resolved


def validate_required_fields(
    response: SurveyResponse,
    incoming: list[dict],
    visibility: dict[str, bool],
) -> None:
    answer_map = _build_answer_map(response, incoming)
    missing: list[str] = []

    required_fields = (
        Field.objects
        .filter(section__survey=response.survey, is_required=True)
        .select_related('section')
    )

    for field in required_fields:
        if not visibility.get(str(field.id), True):
            continue
        if answer_map.get(str(field.id)) is None:
            missing.append(field.label)

    if missing:
        raise ValidationError(
            {'answers': f"Required fields unanswered: {', '.join(missing)}"}
        )

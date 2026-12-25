from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from src.modules.work_items.schemas import (
    AssigneeFilter,
    CommentCreate,
    ItemKey,
    LabelUpdate,
    StateCreate,
    StateOrder,
    WorkItemCreate,
    WorkItemLinkCreate,
    WorkItemUpdate,
)


def test_title_is_one_line_of_1_to_255_characters():
    assert WorkItemCreate(title="  Fix login  ").title == "Fix login"
    assert len(WorkItemCreate(title="a" * 255).title) == 255

    for bad in ("", "   ", "a" * 256, "two\nlines", "nul\x00"):
        with pytest.raises(ValidationError):
            WorkItemCreate(title=bad)


def test_description_allows_newlines_but_not_other_controls():
    assert WorkItemCreate(title="T", description="line\none").description
    assert (
        len(WorkItemCreate(title="T", description="a" * 50_000).description) == 50_000
    )

    with pytest.raises(ValidationError):
        WorkItemCreate(title="T", description="a" * 50_001)
    with pytest.raises(ValidationError):
        WorkItemCreate(title="T", description="bad\x00")


def test_state_name_is_one_line_of_1_to_50_characters():
    assert StateCreate(name=" Todo ", category="unstarted").name == "Todo"
    with pytest.raises(ValidationError):
        StateCreate(name="a" * 51, category="unstarted")
    with pytest.raises(ValidationError):
        StateCreate(name="   ", category="unstarted")
    with pytest.raises(ValidationError):
        StateCreate(name="two\nlines", category="unstarted")


def test_state_category_and_label_color_are_closed_lists():
    with pytest.raises(ValidationError):
        StateCreate(name="Todo", category="done")
    with pytest.raises(ValidationError):
        LabelUpdate(color="teal")


def test_state_order_is_non_empty_unique_and_bounded():
    one = uuid4()
    assert StateOrder(state_ids=[one]).state_ids == [one]

    with pytest.raises(ValidationError):
        StateOrder(state_ids=[])
    with pytest.raises(ValidationError):
        StateOrder(state_ids=[one, one])
    with pytest.raises(ValidationError):
        StateOrder(state_ids=[uuid4() for _ in range(201)])


def test_estimate_has_two_decimals_and_stays_within_range():
    assert WorkItemCreate(title="T", estimate=Decimal("0")).estimate == 0
    assert WorkItemCreate(title="T", estimate=Decimal("999999.99")).estimate

    for bad in (Decimal("-0.01"), Decimal("1000000"), Decimal("1.234")):
        with pytest.raises(ValidationError):
            WorkItemCreate(title="T", estimate=bad)


def test_due_date_before_start_date_is_rejected_only_when_both_are_sent():
    start, due = date(2026, 5, 2), date(2026, 5, 1)
    assert WorkItemCreate(title="T", start_date=start, due_date=start).due_date

    with pytest.raises(ValidationError):
        WorkItemCreate(title="T", start_date=start, due_date=due)
    with pytest.raises(ValidationError):
        WorkItemUpdate(start_date=start, due_date=due)

    # One date alone is checked by the service against the stored item.
    assert WorkItemUpdate(due_date=due).due_date == due


def test_required_update_fields_reject_null_but_optional_ones_clear():
    for field in ("title", "state_id", "priority", "label_ids"):
        with pytest.raises(ValidationError):
            WorkItemUpdate(**{field: None})

    cleared = WorkItemUpdate(description=None, estimate=None, assignee_id=None)
    assert cleared.description is None
    assert cleared.estimate is None


def test_create_label_ids_are_capped_at_fifty():
    fifty = [uuid4() for _ in range(50)]
    assert len(WorkItemCreate(title="T", label_ids=fifty).label_ids) == 50
    with pytest.raises(ValidationError):
        WorkItemCreate(title="T", label_ids=[*fifty, uuid4()])


def test_parent_key_uses_the_item_key_shape():
    assert WorkItemCreate(title="T", parent_key="KIN-12").parent_key == "KIN-12"
    for bad in ("kin-12", "KIN-0", "KIN12", "KIN-012"):
        with pytest.raises(ValidationError):
            WorkItemCreate(title="T", parent_key=bad)


def test_link_type_is_one_of_the_three_views():
    assert (
        WorkItemLinkCreate(type="blocked_by", target_key="KIN-2").type == "blocked_by"
    )
    with pytest.raises(ValidationError):
        WorkItemLinkCreate(type="duplicates", target_key="KIN-2")


def test_comment_body_must_contain_text():
    assert CommentCreate(body="  hi  ").body == "  hi  "
    assert CommentCreate(body="line\nline").body

    for bad in ("", "   \n\t  ", "a" * 20_001, "nul\x00"):
        with pytest.raises(ValidationError):
            CommentCreate(body=bad)


def test_label_update_rejects_null_for_name_and_color():
    assert LabelUpdate().model_dump(exclude_unset=True) == {}
    for field in ("name", "color"):
        with pytest.raises(ValidationError):
            LabelUpdate(**{field: None})


def test_item_key_number_has_at_most_nine_digits():
    key = TypeAdapter(ItemKey)
    assert key.validate_python("KIN-999999999") == "KIN-999999999"
    with pytest.raises(ValidationError):
        key.validate_python("KIN-1000000000")


def test_parent_key_rejects_a_ten_digit_number():
    with pytest.raises(ValidationError):
        WorkItemCreate(title="T", parent_key="KIN-1234567890")


def test_assignee_filter_accepts_uuid_or_none_only():
    adapter = TypeAdapter(AssigneeFilter)
    one = uuid4()
    assert adapter.validate_python(str(one)) == one
    assert adapter.validate_python("none") == "none"
    for bad in ("nobody", "", "NONE"):
        with pytest.raises(ValidationError):
            adapter.validate_python(bad)


def test_label_ids_reject_duplicates_on_create_and_update():
    one, two = uuid4(), uuid4()
    assert WorkItemCreate(title="T", label_ids=[one, two]).label_ids == [one, two]
    with pytest.raises(ValidationError):
        WorkItemCreate(title="T", label_ids=[one, one])
    with pytest.raises(ValidationError):
        WorkItemUpdate(label_ids=[one, one])
    assert WorkItemUpdate(label_ids=[]).label_ids == []

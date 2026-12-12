import pytest
from pydantic import ValidationError

from src.core.errors import AppError, ErrorCode
from src.modules.access.schemas import RoleUpdate
from src.modules.audit.router import instance_audit_filters
from src.modules.identity.schemas import (
    LoginRequest,
    ProfileUpdate,
    SetupCreate,
    UserPatch,
)
from src.modules.instance.schemas import SmtpSettingsUpdate
from src.modules.workspaces.schemas import MemberUpdate, ProjectUpdate

_SMTP = {
    "host": "smtp.example.com",
    "port": 587,
    "from_address": "from@example.com",
    "from_name": "Kinet",
}


def test_member_update_requires_the_role_field():
    with pytest.raises(ValidationError):
        MemberUpdate()

    assert MemberUpdate(role_id=None).role_id is None


@pytest.mark.parametrize("model", [ProjectUpdate, ProfileUpdate, RoleUpdate])
def test_patch_rejects_explicit_null_for_a_not_null_name(model):
    with pytest.raises(ValidationError):
        model(name=None)


def test_profile_update_rejects_null_locale():
    with pytest.raises(ValidationError):
        ProfileUpdate(locale=None)


def test_smtp_password_absent_keeps_and_null_clears():
    kept = SmtpSettingsUpdate(**_SMTP)
    assert "password" not in kept.model_fields_set

    cleared = SmtpSettingsUpdate(**_SMTP, password=None)
    assert "password" in cleared.model_fields_set
    assert cleared.password is None


def test_instance_audit_filter_requires_workspace_for_a_project():
    with pytest.raises(AppError) as excinfo:
        instance_audit_filters(project="KIN")

    assert excinfo.value.code is ErrorCode.VALIDATION_FAILED
    assert excinfo.value.status == 422

    filters = instance_audit_filters(project="KIN", workspace="acme")
    assert (filters.workspace, filters.project) == ("acme", "KIN")


def test_email_is_normalized_in_python():
    request = LoginRequest(email="  User@Example.COM  ", password="not-checked")

    assert request.email == "user@example.com"


@pytest.mark.parametrize(
    "email", ["a\x00b@example.com", "a\nb@example.com", "a\x7fb@example.com"]
)
def test_email_rejects_control_characters(email):
    with pytest.raises(ValidationError):
        LoginRequest(email=email, password="x")


@pytest.mark.parametrize("name", ["bad\x00name", "line\nbreak", "tab\tname"])
def test_name_rejects_control_characters(name):
    with pytest.raises(ValidationError):
        SetupCreate(email="a@example.com", name=name, password="a" * 10)

    with pytest.raises(ValidationError):
        ProfileUpdate(name=name)


def test_user_patch_allows_exactly_one_change():
    with pytest.raises(ValidationError):
        UserPatch()
    with pytest.raises(ValidationError):
        UserPatch(email="a@example.com", disabled=True)

    assert UserPatch(disabled=False).disabled is False
    assert UserPatch(email=" A@Example.COM ").email == "a@example.com"


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "a@example.com", "disabled": None},
        {"email": "a@example.com", "is_godmode": None},
        {"disabled": None},
    ],
)
def test_user_patch_rejects_an_explicit_null(payload):
    with pytest.raises(ValidationError):
        UserPatch(**payload)

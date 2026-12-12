from src.modules.access.catalog import (
    DEFAULT_ROLE_GRANTS,
    PERMISSION_CATALOG,
)

_CATALOG = {(entry.resource, entry.action): entry for entry in PERMISSION_CATALOG}
_EXPECTED_COUNTS = {
    "Owner": 33,
    "Member": 19,
    "Viewer": 10,
    "External-Client": 7,
}


def test_catalog_has_every_pair_from_spec_2_1_once():
    assert len(PERMISSION_CATALOG) == 33
    assert len(_CATALOG) == 33


def test_seed_roles_match_spec_2_2():
    assert {
        name: len(grants) for name, grants in DEFAULT_ROLE_GRANTS.items()
    } == _EXPECTED_COUNTS


def test_every_seed_grant_is_valid_against_the_catalog():
    for role, grants in DEFAULT_ROLE_GRANTS.items():
        seen = set()
        for grant in grants:
            key = (grant.resource, grant.action)
            assert key in _CATALOG, f"{role} grants unknown {key}"
            assert key not in seen, f"{role} grants {key} twice"
            seen.add(key)
            assert grant.scope in _CATALOG[key].scopes, f"{role} bad scope {key}"
            assert not grant.field_groups or key == ("work_item", "update")


def test_member_comment_scope_is_own_and_viewer_has_no_audit():
    member = {(g.resource, g.action): g for g in DEFAULT_ROLE_GRANTS["Member"]}
    assert member[("comment", "update")].scope == "own"
    assert member[("comment", "delete")].scope == "own"
    assert member[("comment", "read")].scope == "all"

    for role in ("Viewer", "External-Client"):
        assert all(g.resource != "audit_log" for g in DEFAULT_ROLE_GRANTS[role]), role


def test_owner_covers_the_whole_catalog_with_scope_all():
    owner = {
        (grant.resource, grant.action): grant for grant in DEFAULT_ROLE_GRANTS["Owner"]
    }
    assert set(owner) == set(_CATALOG)
    assert all(grant.scope == "all" for grant in owner.values())

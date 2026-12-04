import pytest
from ams_core.enums import WorkspaceRole
from ams_core.permissions import Permission, can, permissions_for

ALL_ROLES = [role.value for role in WorkspaceRole]


def test_owner_has_every_permission():
    assert permissions_for("OWNER") == set(Permission)


@pytest.mark.parametrize("role", ALL_ROLES)
def test_every_role_can_read(role):
    assert can(role, Permission.READ)


def test_viewer_is_read_only():
    assert permissions_for("VIEWER") == {Permission.READ}


@pytest.mark.parametrize("role", ALL_ROLES)
def test_only_owner_and_reviewer_can_review_rights(role):
    assert can(role, Permission.REVIEW_RIGHTS) == (role in {"OWNER", "REVIEWER"})


@pytest.mark.parametrize("role", ALL_ROLES)
def test_only_owner_and_producer_can_edit_content(role):
    assert can(role, Permission.EDIT_CONTENT) == (role in {"OWNER", "PRODUCER"})


@pytest.mark.parametrize("role", ALL_ROLES)
def test_only_owner_and_publisher_can_publish(role):
    assert can(role, Permission.PUBLISH) == (role in {"OWNER", "PUBLISHER"})


@pytest.mark.parametrize("role", ALL_ROLES)
def test_render_requests_are_for_owner_producer_and_publisher(role):
    assert can(role, Permission.REQUEST_RENDER) == (
        role in {"OWNER", "PRODUCER", "PUBLISHER"}
    )


def test_unknown_role_gets_nothing():
    assert permissions_for("ADMIN") == frozenset()
    assert not can("", Permission.READ)

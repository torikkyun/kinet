from src.core.db import SessionDep, get_session


def test_session_dependency_runs_before_the_response_is_sent():
    dependency = SessionDep.__metadata__[0]

    assert dependency.dependency is get_session
    assert dependency.scope == "function"

from src.core.db import SessionDep, engine, get_session


def test_session_dependency_runs_before_the_response_is_sent():
    dependency = SessionDep.__metadata__[0]

    assert dependency.dependency is get_session
    assert dependency.scope == "function"


def test_engine_hides_sql_parameters_in_logs():
    assert engine.hide_parameters is True

from apps.core.tasks import ping


def test_ping_task_answers_pong():
    assert ping.delay().get(timeout=5) == "pong"

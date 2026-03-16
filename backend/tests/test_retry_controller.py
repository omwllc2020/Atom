from backend.orchestrator.retry_controller import RetryController


def test_retry_controller_stops_on_duplicate_failures():
    controller = RetryController(max_retries=5, duplicate_failure_limit=2)

    parsed_error = {
        "primary_category": "runtime_exception",
        "summary": "Python traceback detected.",
        "errors": [
            {
                "location": "app.py:10",
                "excerpt": "ValueError: boom",
            }
        ],
    }

    first = controller.evaluate_retry(
        attempt=0,
        parsed_error=parsed_error,
        stderr="ValueError: boom",
        return_code=1,
    )
    assert first.should_retry is True
    assert first.reason == "retry_allowed"

    second = controller.evaluate_retry(
        attempt=1,
        parsed_error=parsed_error,
        stderr="ValueError: boom",
        return_code=1,
    )
    assert second.should_retry is False
    assert second.reason == "duplicate_failure_detected"
    assert second.duplicate_count >= 2


def test_retry_controller_stops_at_max_retries():
    controller = RetryController(max_retries=1)

    first = controller.evaluate_retry(
        attempt=0,
        parsed_error=None,
        stderr="temporary error",
        return_code=1,
    )
    assert first.should_retry is True

    second = controller.evaluate_retry(
        attempt=1,
        parsed_error=None,
        stderr="different error",
        return_code=2,
    )
    assert second.should_retry is False
    assert second.reason == "max_retries_reached"

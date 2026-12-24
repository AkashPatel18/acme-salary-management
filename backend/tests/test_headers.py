from fastapi.testclient import TestClient


def test_no_answer_can_be_framed_or_read_as_another_type(client: TestClient) -> None:
    """Another site could otherwise put the app in a hidden frame and steal clicks."""
    for path in ("/api/health", "/api/employees", "/api/no-such-path"):
        headers = client.get(path).headers
        assert headers["x-frame-options"] == "DENY"
        assert headers["x-content-type-options"] == "nosniff"

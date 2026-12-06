import pytest
from pydantic import ValidationError
from starlette.requests import Request

from src.core.config import BACKEND_ROOT, Settings, get_settings
from src.core.exceptions import ForbiddenError
from src.modules.access.dependencies import require_origin
from src.modules.access.schemas import ServiceInput, ServiceResponse
from src.modules.federation.service import callback_url


@pytest.mark.parametrize(
    ("address", "normalized"),
    [
        ("localhost:3000/hrm", "http://localhost:3000/hrm"),
        ("localhost:3410", "http://localhost:3410"),
        ("127.0.0.1:3410/people", "http://127.0.0.1:3410/people"),
        ("[::1]:3410", "http://[::1]:3410"),
        ("http://localhost:3410", "http://localhost:3410"),
        ("https://hrm.example.com", "https://hrm.example.com"),
        (" /hrm ", "/hrm"),
    ],
)
def test_accepts_and_normalizes_development_app_addresses(address, normalized):
    assert ServiceInput(name="HRM", launch_url=address).launch_url == normalized


@pytest.mark.parametrize(
    "address",
    [
        "http://hrm.example.com",
        "http://localhost.evil.test",
        "localhost.evil.test:3410",
        "//evil.example",
        "/\\evil.example",
        "javascript:alert(1)",
        "https://user:password@example.com",
        "https://example.com:99999",
        "https://",
        "http://localhost:invalid",
        "https://example.com/a b",
        "/\t/evil.example",
    ],
)
def test_rejects_unsafe_or_invalid_addresses(address):
    with pytest.raises(ValidationError):
        ServiceInput(name="HRM", launch_url=address)


def test_production_rejects_local_http_including_shorthand(monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    for address in ("http://localhost:3410", "localhost:3410", "127.0.0.1:3410"):
        with pytest.raises(ValidationError, match="only available in development"):
            ServiceInput(name="HRM", launch_url=address)


def test_production_still_lists_a_service_registered_for_local_development(monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    service = ServiceResponse(
        service_id="vpinsights-local", name="VPInsights", launch_url="http://localhost:3000"
    )
    assert service.launch_url == "http://localhost:3000"


def test_backend_environment_file_does_not_depend_on_launch_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert Settings.model_config["env_file"] == BACKEND_ROOT / ".env"


def _request_from(origin: str) -> Request:
    return Request({"type": "http", "headers": [(b"origin", origin.encode())]})


def test_origin_check_accepts_the_host_of_a_ui_served_under_a_path(monkeypatch):
    monkeypatch.setattr(get_settings(), "frontend_url", "https://portal.example/auth")
    require_origin(_request_from("https://portal.example"))
    with pytest.raises(ForbiddenError):
        require_origin(_request_from("https://evil.example"))


@pytest.mark.parametrize(
    ("launch_url", "callback"),
    [
        ("https://dlcns.vn", "https://dlcns.vn/api/auth/shared/callback"),
        ("https://dlcns.vn/", "https://dlcns.vn/api/auth/shared/callback"),
        ("http://localhost:3000", "http://localhost:3000/api/auth/shared/callback"),
        ("https://dlcns.vn/hrm", "https://dlcns.vn/hrm/api/auth/shared/callback"),
        ("https://dlcns.vn/hrm/?tab=1#top", "https://dlcns.vn/hrm/api/auth/shared/callback"),
        ("https://hrm.dlcns.vn/hrm", "https://hrm.dlcns.vn/hrm/api/auth/shared/callback"),
    ],
)
def test_the_callback_keeps_the_app_path_and_drops_query_and_fragment(launch_url, callback):
    assert callback_url(launch_url) == callback

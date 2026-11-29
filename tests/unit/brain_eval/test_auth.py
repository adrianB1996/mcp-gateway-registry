"""Unit tests for scripts/brain_eval/auth.py."""

import json

import httpx
import pytest
from brain_eval import auth

pytestmark = pytest.mark.unit


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def _credentials():
    return auth.ClientCredentials(
        client_id="admin-bot",
        client_secret="YOUR_TEST_SECRET",
        keycloak_url="http://localhost:8080",
    )


def _token_client(requests, expires_in=300, status=200, body=None):
    def handler(request):
        requests.append(request)
        payload = (
            body
            if body is not None
            else {
                "access_token": f"token-{len(requests)}",
                "expires_in": expires_in,
            }
        )
        return httpx.Response(status, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler))


class TestTokenSource:
    def test_mints_with_client_credentials_at_the_realm_endpoint(self):
        requests = []
        source = auth.TokenSource(_credentials(), _token_client(requests), FakeClock())

        assert source.token(min_seconds=60) == "token-1"
        [request] = requests
        assert str(request.url) == (
            "http://localhost:8080/realms/mcp-gateway/protocol/openid-connect/token"
        )
        assert b"grant_type=client_credentials" in request.content

    def test_reuses_a_token_that_outlives_the_next_task(self):
        requests = []
        clock = FakeClock()
        source = auth.TokenSource(_credentials(), _token_client(requests), clock)

        source.token(min_seconds=60)
        clock.now += 200
        assert source.token(min_seconds=60) == "token-1"
        assert len(requests) == 1

    def test_mints_again_when_the_token_would_expire_mid_task(self):
        requests = []
        clock = FakeClock()
        source = auth.TokenSource(_credentials(), _token_client(requests), clock)

        source.token(min_seconds=60)
        clock.now += 250
        assert source.token(min_seconds=60) == "token-2"

    def test_refused_request_names_the_endpoint_not_the_secret(self):
        source = auth.TokenSource(
            _credentials(), _token_client([], status=401, body={"error": "unauthorized"})
        )

        with pytest.raises(auth.HarnessError) as error:
            source.token(min_seconds=60)
        assert "openid-connect/token" in str(error.value)
        assert "YOUR_TEST_SECRET" not in str(error.value)

    def test_response_without_a_token_is_an_error(self):
        source = auth.TokenSource(_credentials(), _token_client([], body={"expires_in": 300}))

        with pytest.raises(auth.HarnessError, match="no access_token"):
            source.token(min_seconds=60)


class TestLoadClientCredentials:
    def test_reads_the_bootstrap_file_shape(self, tmp_path):
        path = tmp_path / "admin-bot.json"
        path.write_text(
            json.dumps(
                {
                    "client_id": "admin-bot",
                    "client_secret": "YOUR_TEST_SECRET",
                    "gateway_url": "http://localhost:8000",
                    "keycloak_url": "http://localhost:8080",
                    "keycloak_realm": "mcp-gateway",
                    "auth_provider": "keycloak",
                }
            )
        )

        credentials = auth.load_client_credentials(path)

        assert credentials.token_url.startswith("http://localhost:8080/realms/mcp-gateway/")

    def test_missing_file_says_how_to_create_it(self, tmp_path):
        with pytest.raises(auth.HarnessError, match="bootstrap_user_and_m2m_setup"):
            auth.load_client_credentials(tmp_path / "nope.json")

    def test_missing_secret_is_named(self, tmp_path):
        path = tmp_path / "admin-bot.json"
        path.write_text(json.dumps({"client_id": "x", "keycloak_url": "http://k"}))

        with pytest.raises(auth.HarnessError, match="client_secret"):
            auth.load_client_credentials(path)

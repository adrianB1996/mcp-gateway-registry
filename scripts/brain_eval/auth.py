"""Mint registry tokens with the OAuth client credentials grant.

Keycloak's default access token lives five minutes, shorter than most eval
runs, so the runners mint their own from a service account's client
credentials instead of reading a token file. The credentials come from a
JSON file, never from argv, and error messages never include the secret.
"""

import json
import logging
import time
from collections.abc import Callable
from pathlib import Path

import httpx
from pydantic import BaseModel, ValidationError

from brain_eval.harness import HarnessError

logger = logging.getLogger(__name__)

DEFAULT_REALM: str = "mcp-gateway"
TOKEN_REQUEST_TIMEOUT_SECONDS: float = 10.0


class ClientCredentials(BaseModel):
    """An OAuth client for the client credentials grant.

    Matches the files ``cli/bootstrap_user_and_m2m_setup.sh`` writes to
    ``.oauth-tokens/<name>.json``.
    """

    client_id: str
    client_secret: str
    keycloak_url: str
    keycloak_realm: str = DEFAULT_REALM

    @property
    def token_url(self) -> str:
        """Keycloak's token endpoint for the realm."""
        base = self.keycloak_url.rstrip("/").split("/realms/")[0]
        return f"{base}/realms/{self.keycloak_realm}/protocol/openid-connect/token"


class TokenSource:
    """Mint a token with the client credentials grant and reuse it while it lasts.

    Keycloak's default access token lives five minutes, shorter than a full run,
    so the runner asks for a token before each task and gets a new one when the
    current one would expire before the task can finish.
    """

    def __init__(
        self,
        credentials: ClientCredentials,
        client: httpx.Client | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._credentials = credentials
        self._client = client or httpx.Client(timeout=TOKEN_REQUEST_TIMEOUT_SECONDS)
        self._clock = clock
        self._token: str | None = None
        self._expires_at = 0.0
        self._warned = False

    def token(
        self,
        min_seconds: float,
    ) -> str:
        """Return a token valid for at least ``min_seconds``, minting one if needed.

        Raises:
            HarnessError: Keycloak refused the request or sent no token.
        """
        if self._token and self._expires_at - self._clock() >= min_seconds:
            return self._token
        token, lifetime = self._mint()
        if lifetime < min_seconds and not self._warned:
            self._warned = True
            logger.warning(
                f"Tokens live {lifetime:.0f}s, less than the {min_seconds:.0f}s a task may "
                "take, so a new one is minted before every task. A task that runs longer "
                "than the token lives can fail with 401; lower --timeout to rule that out."
            )
        return token

    def _mint(self) -> tuple[str, float]:
        """Request a token and return it with its lifetime in seconds."""
        data = {
            "grant_type": "client_credentials",
            "client_id": self._credentials.client_id,
            "client_secret": self._credentials.client_secret,
        }
        try:
            response = self._client.post(self._credentials.token_url, data=data)
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as error:
            # The message names the endpoint and the error only, never the secret.
            raise HarnessError(
                f"Token request to {self._credentials.token_url} failed: {error}"
            ) from error
        token = body.get("access_token")
        if not token:
            raise HarnessError(f"{self._credentials.token_url} returned no access_token")
        lifetime = float(body.get("expires_in", 0))
        self._token = token
        self._expires_at = self._clock() + lifetime
        logger.info(f"Minted a token for {self._credentials.client_id}, valid {lifetime:.0f}s")
        return token, lifetime


def load_client_credentials(
    path: Path,
) -> ClientCredentials:
    """Read client credentials from a JSON file, never from argv.

    Raises:
        HarnessError: The file is missing or lacks a field.
    """
    if not path.exists():
        raise HarnessError(
            f"No client credentials at {path}. Run cli/bootstrap_user_and_m2m_setup.sh, "
            "which writes .oauth-tokens/admin-bot.json."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("keycloak_url", data.get("gateway_url", ""))
    try:
        return ClientCredentials.model_validate(data)
    except ValidationError as error:
        fields = ", ".join(str(item["loc"][0]) for item in error.errors())
        raise HarnessError(f"{path} is missing or has invalid fields: {fields}") from error

"""
Databricks REST API Connector — pkona / restapi example
========================================================

ISV: pkona
Product alias: restapi
User-Agent: pkona_restapi/1.0.0  (connector-level constant, NOT user-configurable)

What this module does
---------------------
Provides a PWAF-compliant HTTP REST interface to Databricks.  Supports four
authentication types, selectable via APP_AUTH_TYPE.  Exposes two operations:
  - list_schemas(catalog) — GET /api/2.1/unity-catalog/schemas
  - verify_connectivity() — GET /api/2.0/preview/scim/v2/Me

User-Agent
----------
``pkona_restapi/1.0.0`` is added to every outgoing HTTP request as the
``User-Agent`` header.  This is a connector-level constant and is NOT
configurable by end users.

Supported auth types (APP_AUTH_TYPE)
--------------------------------------
  pat                   Personal Access Token — DATABRICKS_TOKEN
  oauth_m2m             OAuth M2M (service principal) — RECOMMENDED for production
  u2m_token_env         Pre-obtained OAuth U2M access token — DATABRICKS_ACCESS_TOKEN
  u2m_custom_oauth_app  PKCE browser flow with a custom OAuth app — DATABRICKS_U2M_CLIENT_ID

Common env vars (required for all auth types)
---------------------------------------------
  DATABRICKS_HOST        Workspace URL, e.g. https://myworkspace.azuredatabricks.net
  APP_AUTH_TYPE          One of the four values listed above
  DATABRICKS_HTTP_PATH   SQL Warehouse HTTP path (optional — for SQL operations)
                         e.g. /sql/1.0/warehouses/<id>
                         warehouse_id is auto-extracted from this path

Per-auth env vars
-----------------
  pat:
    DATABRICKS_TOKEN
  oauth_m2m:
    DATABRICKS_CLIENT_ID     M2M service principal UUID
    DATABRICKS_CLIENT_SECRET M2M service principal OAuth secret
  u2m_token_env:
    DATABRICKS_ACCESS_TOKEN  Pre-obtained OAuth access token
  u2m_custom_oauth_app:
    DATABRICKS_U2M_CLIENT_ID     Custom OAuth app client ID (Account Console → App connections)
    DATABRICKS_REDIRECT_URI      Optional (default: http://localhost:8080/callback)
    DATABRICKS_U2M_CLIENT_SECRET Optional (required for confidential OAuth apps)

PWAF compliance notes
---------------------
- User-Agent ``pkona_restapi/1.0.0`` is set on EVERY outgoing request.
  End users must NOT configure this value.
- APP_AUTH_TYPE is used instead of DATABRICKS_AUTH_TYPE to avoid SDK conflicts.
- M2M tokens are cached and refreshed 5 minutes before expiry using the
  ``expires_in`` field from the token endpoint response.
- PKCE uses S256 code challenge.  The local HTTPServer uses a threading.Event
  loop and server.timeout to handle favicon/prefetch requests and avoid
  blocking forever.  server.server_close() is used (not server.shutdown()).
- warehouse_id is extracted automatically from DATABRICKS_HTTP_PATH.
- DATABRICKS_CLIENT_ID is the M2M service principal UUID.
  DATABRICKS_U2M_CLIENT_ID is the custom OAuth app client ID.
  Never mix these two variables.
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Optional
from urllib.parse import parse_qs, urlencode, urlparse

import requests

# ---------------------------------------------------------------------------
# Connector identity — hard-coded, NOT user-configurable
# ---------------------------------------------------------------------------
_USER_AGENT: str = "pkona_restapi/1.0.0"
_M2M_REFRESH_MARGIN_SEC: int = 300  # refresh 5 minutes before expiry
_DEFAULT_REDIRECT_URI: str = "http://localhost:8080/callback"
_PKCE_TIMEOUT_SEC: int = 120


# ---------------------------------------------------------------------------
# warehouse_id extractor
# ---------------------------------------------------------------------------

def warehouse_id_from_http_path(http_path: str) -> str:
    """Extract the warehouse ID from a SQL Warehouse HTTP path.

    Args:
        http_path: HTTP path string, e.g. ``/sql/1.0/warehouses/abc123``.

    Returns:
        Warehouse ID string, e.g. ``abc123``.

    Raises:
        ValueError: If the path does not contain a ``warehouses/<id>`` segment.

    Examples:
        >>> warehouse_id_from_http_path("/sql/1.0/warehouses/abc123")
        'abc123'
    """
    parts = http_path.rstrip("/").split("/")
    try:
        idx = parts.index("warehouses")
        wid = parts[idx + 1]
        if not wid:
            raise ValueError("empty warehouse ID")
        return wid
    except (ValueError, IndexError):
        raise ValueError(
            f"Cannot extract warehouse_id from http_path '{http_path}'. "
            "Expected pattern: /sql/1.0/warehouses/<warehouse_id>"
        )


# ---------------------------------------------------------------------------
# Connector class
# ---------------------------------------------------------------------------

class DatabricksRestConnector:
    """PWAF-compliant Databricks REST API connector.

    Sends the User-Agent header ``pkona_restapi/1.0.0`` on every request.
    Supports four auth types: pat, oauth_m2m, u2m_token_env, u2m_custom_oauth_app.

    M2M token caching:
        Tokens are cached in memory and refreshed automatically 5 minutes
        before expiry based on the ``expires_in`` field from the token endpoint.

    Example::

        connector = DatabricksRestConnector.from_env()
        schemas = connector.list_schemas("main")
        me = connector.verify_connectivity()
    """

    #: PWAF User-Agent — connector-level constant, not user-configurable
    USER_AGENT: str = _USER_AGENT

    def __init__(self, host: str, auth_type: str, **credentials: Any) -> None:
        """Initialize the connector and resolve the initial token if needed.

        Args:
            host:          Workspace URL (with or without https://).
            auth_type:     One of pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app.
            **credentials: Auth-type-specific fields:
                pat:                  token=<str>
                oauth_m2m:            client_id=<str>, client_secret=<str>
                u2m_token_env:        access_token=<str>
                u2m_custom_oauth_app: u2m_client_id=<str>,
                                      u2m_client_secret=<str> (optional),
                                      redirect_uri=<str> (optional)

        Raises:
            ValueError: On unknown auth_type or missing required credentials.
        """
        # Normalize host
        if not host.startswith("https://") and not host.startswith("http://"):
            host = f"https://{host}"
        self.host = host.rstrip("/")
        self.auth_type = auth_type.strip().lower()

        # M2M token cache
        self._m2m_token: Optional[str] = None
        self._m2m_expiry: float = 0.0  # epoch seconds

        if self.auth_type == "pat":
            token = credentials.get("token")
            if not token:
                raise ValueError("auth_type=pat requires token=")
            self._static_token: str = token

        elif self.auth_type == "oauth_m2m":
            self._m2m_client_id = credentials.get("client_id")
            self._m2m_client_secret = credentials.get("client_secret")
            if not self._m2m_client_id or not self._m2m_client_secret:
                raise ValueError(
                    "auth_type=oauth_m2m requires client_id= and client_secret="
                )
            # Validate credentials eagerly by fetching first token
            self._refresh_m2m_token()

        elif self.auth_type == "u2m_token_env":
            access_token = credentials.get("access_token")
            if not access_token:
                raise ValueError("auth_type=u2m_token_env requires access_token=")
            self._static_token = access_token

        elif self.auth_type == "u2m_custom_oauth_app":
            self._u2m_client_id = credentials.get("u2m_client_id")
            if not self._u2m_client_id:
                raise ValueError(
                    "auth_type=u2m_custom_oauth_app requires u2m_client_id="
                )
            self._u2m_client_secret = credentials.get("u2m_client_secret")
            self._redirect_uri = credentials.get("redirect_uri", _DEFAULT_REDIRECT_URI)
            # Run the PKCE browser flow at init time
            self._static_token = self._run_pkce_flow()

        else:
            raise ValueError(
                f"Unknown auth_type '{auth_type}'. "
                "Valid values: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app"
            )

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def from_env(cls) -> "DatabricksRestConnector":
        """Construct a connector from environment variables.

        Reads APP_AUTH_TYPE and corresponding credential variables.

        Returns:
            Fully initialised DatabricksRestConnector.

        Raises:
            EnvironmentError: If required env vars are missing.
            ValueError: On unknown APP_AUTH_TYPE.
        """
        host = os.environ.get("DATABRICKS_HOST", "").strip()
        if not host:
            raise EnvironmentError("DATABRICKS_HOST is required.")
        auth_type = os.environ.get("APP_AUTH_TYPE", "").strip().lower()
        if not auth_type:
            raise EnvironmentError(
                "APP_AUTH_TYPE is required. "
                "Valid values: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app"
            )

        creds: dict[str, Any] = {}

        if auth_type == "pat":
            token = os.environ.get("DATABRICKS_TOKEN", "").strip()
            if not token:
                raise EnvironmentError("APP_AUTH_TYPE=pat requires DATABRICKS_TOKEN.")
            creds["token"] = token

        elif auth_type == "oauth_m2m":
            client_id = os.environ.get("DATABRICKS_CLIENT_ID", "").strip()
            client_secret = os.environ.get("DATABRICKS_CLIENT_SECRET", "").strip()
            if not client_id or not client_secret:
                raise EnvironmentError(
                    "APP_AUTH_TYPE=oauth_m2m requires DATABRICKS_CLIENT_ID "
                    "and DATABRICKS_CLIENT_SECRET."
                )
            creds["client_id"] = client_id
            creds["client_secret"] = client_secret

        elif auth_type == "u2m_token_env":
            access_token = (
                os.environ.get("DATABRICKS_ACCESS_TOKEN", "").strip()
                or os.environ.get("DATABRICKS_TOKEN", "").strip()
            )
            if not access_token:
                raise EnvironmentError(
                    "APP_AUTH_TYPE=u2m_token_env requires DATABRICKS_ACCESS_TOKEN "
                    "(or DATABRICKS_TOKEN as fallback)."
                )
            creds["access_token"] = access_token

        elif auth_type == "u2m_custom_oauth_app":
            u2m_client_id = os.environ.get("DATABRICKS_U2M_CLIENT_ID", "").strip()
            if not u2m_client_id:
                raise EnvironmentError(
                    "APP_AUTH_TYPE=u2m_custom_oauth_app requires DATABRICKS_U2M_CLIENT_ID. "
                    "This is the custom OAuth app client ID from Account Console → App "
                    "connections, NOT the M2M service principal DATABRICKS_CLIENT_ID."
                )
            creds["u2m_client_id"] = u2m_client_id
            u2m_secret = os.environ.get("DATABRICKS_U2M_CLIENT_SECRET", "").strip()
            if u2m_secret:
                creds["u2m_client_secret"] = u2m_secret
            redirect_uri = os.environ.get("DATABRICKS_REDIRECT_URI", "").strip()
            if redirect_uri:
                creds["redirect_uri"] = redirect_uri

        else:
            raise ValueError(
                f"Unknown APP_AUTH_TYPE '{auth_type}'. "
                "Valid values: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app"
            )

        return cls(host=host, auth_type=auth_type, **creds)

    # ------------------------------------------------------------------
    # Token management
    # ------------------------------------------------------------------

    def _get_token(self) -> str:
        """Return a valid Bearer token for the current auth type.

        For oauth_m2m: checks the cache and refreshes if within
        _M2M_REFRESH_MARGIN_SEC (5 minutes) of expiry.

        Returns:
            Valid token string (never logged).
        """
        if self.auth_type == "oauth_m2m":
            if time.time() >= self._m2m_expiry - _M2M_REFRESH_MARGIN_SEC:
                self._refresh_m2m_token()
            return self._m2m_token  # type: ignore[return-value]
        return self._static_token

    def _refresh_m2m_token(self) -> None:
        """Fetch a new M2M token from the OIDC token endpoint.

        Uses HTTP Basic auth (client_id:client_secret) and grant_type=
        client_credentials.  Updates the internal cache with the new token
        and computed expiry time.

        Raises:
            requests.HTTPError: If the token endpoint returns a non-2xx response.
        """
        resp = requests.post(
            f"{self.host}/oidc/v1/token",
            auth=(self._m2m_client_id, self._m2m_client_secret),
            data={"grant_type": "client_credentials", "scope": "all-apis"},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        self._m2m_token = data["access_token"]
        expires_in = int(data.get("expires_in", 3600))
        self._m2m_expiry = time.time() + expires_in
        # Token value is never logged (PWAF requirement)

    # ------------------------------------------------------------------
    # Request headers
    # ------------------------------------------------------------------

    def _build_headers(self) -> dict[str, str]:
        """Build the standard HTTP headers for every Databricks API request.

        Always includes:
          Authorization: Bearer <token>   — current valid token
          User-Agent: pkona_restapi/1.0.0 — PWAF partner telemetry (NOT user-configurable)
          Content-Type: application/json  — required for POST/PUT

        Returns:
            Dict of HTTP headers.
        """
        return {
            "Authorization": f"Bearer {self._get_token()}",
            "User-Agent": self.USER_AGENT,
            "Content-Type": "application/json",
        }

    # ------------------------------------------------------------------
    # Public operations
    # ------------------------------------------------------------------

    def list_schemas(self, catalog: str = "main") -> list[dict[str, Any]]:
        """List schemas in a Unity Catalog catalog via the UC REST API.

        Calls ``GET /api/2.1/unity-catalog/schemas?catalog_name=<catalog>``.
        No SQL warehouse is required — this is a pure metadata API call.

        Args:
            catalog: Name of the Unity Catalog catalog (default: ``main``).

        Returns:
            List of schema objects as returned by the UC REST API.
            Each dict contains at least ``name`` and ``catalog_name`` keys.

        Raises:
            requests.HTTPError: On 401, 403, 429, 503, or other HTTP errors.
        """
        url = f"{self.host}/api/2.1/unity-catalog/schemas"
        resp = requests.get(
            url,
            headers=self._build_headers(),
            params={"catalog_name": catalog},
            timeout=30,
        )
        self._handle_error(resp)
        return resp.json().get("schemas", [])

    def verify_connectivity(self) -> dict[str, Any]:
        """Verify connectivity by fetching the current authenticated user.

        Calls ``GET /api/2.0/preview/scim/v2/Me``.  No warehouse required.

        Returns:
            Dict containing at least ``userName`` and ``id`` from the SCIM API.

        Raises:
            requests.HTTPError: On 401, 403, or other HTTP errors.
        """
        url = f"{self.host}/api/2.0/preview/scim/v2/Me"
        resp = requests.get(url, headers=self._build_headers(), timeout=30)
        self._handle_error(resp)
        return resp.json()

    def execute_sql(
        self,
        statement: str,
        warehouse_id: str,
        catalog: Optional[str] = None,
        wait_timeout: str = "30s",
    ) -> dict[str, Any]:
        """Execute a SQL statement via the Statement Execution API.

        Calls ``POST /api/2.0/sql/statements`` with a synchronous wait.

        Args:
            statement:     SQL to execute.
            warehouse_id:  ID of the SQL warehouse to run the statement on.
                           Can be extracted from DATABRICKS_HTTP_PATH via
                           ``warehouse_id_from_http_path()``.
            catalog:       Optional default catalog for resolution.
            wait_timeout:  Synchronous wait duration (default: "30s").

        Returns:
            Full response JSON from the Statement Execution API.
            Check ``result["status"]["state"]`` for "SUCCEEDED" / "RUNNING".

        Raises:
            requests.HTTPError: On 401, 403, 429, 503, or other HTTP errors.
        """
        url = f"{self.host}/api/2.0/sql/statements"
        payload: dict[str, Any] = {
            "statement": statement,
            "warehouse_id": warehouse_id,
            "wait_timeout": wait_timeout,
        }
        if catalog:
            payload["catalog"] = catalog

        resp = requests.post(
            url,
            headers=self._build_headers(),
            json=payload,
            timeout=60,
        )
        self._handle_error(resp)
        return resp.json()

    # ------------------------------------------------------------------
    # U2M PKCE browser flow
    # ------------------------------------------------------------------

    def _run_pkce_flow(self) -> str:
        """Execute the OAuth U2M PKCE browser flow and return an access token.

        Steps:
        1. Generate a PKCE code_verifier and S256 code_challenge.
        2. Build the authorize URL pointing to /oidc/v1/authorize.
        3. Open the user's browser.
        4. Start a local HTTPServer with timeout=120 to receive the callback.
           Loop via handle_request() until the real callback arrives (browsers
           also send favicon/prefetch requests that must be ignored).
           Use server.server_close() (not server.shutdown()) to close the socket.
        5. Exchange the authorization code for an access token.

        The token is NEVER logged.

        Returns:
            OAuth access token string.

        Raises:
            RuntimeError: If no authorization code arrives within the timeout.
            requests.HTTPError: If the token exchange fails.
        """
        # Step 1: Generate PKCE values
        verifier = secrets.token_urlsafe(64)
        digest = hashlib.sha256(verifier.encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        state = secrets.token_urlsafe(16)

        # Step 2: Build authorize URL
        auth_params = {
            "response_type": "code",
            "client_id": self._u2m_client_id,
            "redirect_uri": self._redirect_uri,
            "scope": "all-apis",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
        auth_url = f"{self.host}/oidc/v1/authorize?{urlencode(auth_params)}"

        parsed = urlparse(self._redirect_uri)
        port = int(parsed.port or 8080)

        # Step 3: Callback server
        class _Handler(BaseHTTPRequestHandler):
            auth_code: Optional[str] = None
            callback_received = threading.Event()

            def do_GET(self) -> None:  # type: ignore[override]
                if "/callback" in self.path:
                    query = parse_qs(urlparse(self.path).query)
                    _Handler.auth_code = query.get("code", [None])[0]
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(
                        b"Authentication complete. You may close this tab."
                    )
                    _Handler.callback_received.set()
                else:
                    # Ignore favicon, prefetch, etc.
                    self.send_response(204)
                    self.end_headers()

            def log_message(self, *args: Any) -> None:  # type: ignore[override]
                pass  # suppress server console output

        _Handler.auth_code = None
        _Handler.callback_received.clear()

        server = HTTPServer(("localhost", port), _Handler)
        server.timeout = _PKCE_TIMEOUT_SEC  # CRITICAL: prevents handle_request() blocking forever

        # Step 4: Open browser and wait for callback
        print(f"[restapi] Opening browser for Databricks login ...", flush=True)
        webbrowser.open(auth_url)

        while not _Handler.callback_received.is_set():
            server.handle_request()

        server.server_close()  # use server_close(), NOT shutdown() (shutdown() hangs)

        if not _Handler.auth_code:
            raise RuntimeError(
                "[restapi] PKCE flow timed out — no authorization code received. "
                "Ensure the browser opened and sign-in completed."
            )

        # Step 5: Exchange code for token
        token_data: dict[str, str] = {
            "grant_type": "authorization_code",
            "code": _Handler.auth_code,
            "redirect_uri": self._redirect_uri,
            "client_id": self._u2m_client_id,
            "code_verifier": verifier,
        }
        if self._u2m_client_secret:
            token_data["client_secret"] = self._u2m_client_secret

        resp = requests.post(
            f"{self.host}/oidc/v1/token",
            data=token_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        )
        resp.raise_for_status()
        # Token value is never logged
        return resp.json()["access_token"]

    # ------------------------------------------------------------------
    # Error handling
    # ------------------------------------------------------------------

    @staticmethod
    def _handle_error(resp: requests.Response) -> None:
        """Raise an HTTPError with actionable guidance for common Databricks codes.

        Args:
            resp: The HTTP response to check.

        Raises:
            requests.HTTPError: With augmented messages for 401, 403, 429, 503.
        """
        code = resp.status_code
        if code == 401:
            raise requests.HTTPError(
                "401 Unauthorized — credentials invalid or token expired. "
                "Re-authenticate or regenerate the token.",
                response=resp,
            )
        if code == 403:
            raise requests.HTTPError(
                "403 Forbidden — the identity lacks permission. "
                "Grant USE CATALOG, USE SCHEMA, CAN USE on warehouse.",
                response=resp,
            )
        if code == 429:
            raise requests.HTTPError(
                "429 Too Many Requests — rate limit exceeded. "
                "Apply exponential back-off before retrying.",
                response=resp,
            )
        if code == 503:
            raise requests.HTTPError(
                "503 Service Unavailable — Databricks temporarily unavailable. "
                "Retry after a brief delay.",
                response=resp,
            )
        resp.raise_for_status()

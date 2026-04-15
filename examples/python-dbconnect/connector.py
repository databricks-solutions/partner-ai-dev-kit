"""
Databricks Connect Connector — pkona / dbconnect example
=========================================================

ISV: pkona
Product alias: dbconnect
User-Agent: pkona_dbconnect/1.0.0  (connector-level constant, NOT user-configurable)

What this module does
---------------------
Provides a PWAF-compliant Databricks Connect (DatabricksSession) interface to
Databricks compute (serverless recommended, classic cluster as fallback).
Supports four authentication types, selectable via APP_AUTH_TYPE.

IMPORTANT: Venv isolation
-------------------------
``databricks-connect`` ships its own PySpark stack.  Installing it alongside
another PySpark installation in the same environment causes version conflicts.
Always run this connector in its own isolated virtual environment:

    python -m venv .venv-dbconnect
    source .venv-dbconnect/bin/activate
    pip install -r requirements.txt

Do NOT install PySpark separately — databricks-connect includes it.

Supported auth types (APP_AUTH_TYPE)
--------------------------------------
  pat                   Personal Access Token — DATABRICKS_TOKEN
  oauth_m2m             OAuth M2M (service principal) — RECOMMENDED for production
  u2m_token_env         Pre-obtained OAuth U2M access token — DATABRICKS_ACCESS_TOKEN
  u2m_custom_oauth_app  PKCE browser flow with a custom OAuth app — DATABRICKS_U2M_CLIENT_ID

Common env vars (required for all auth types)
---------------------------------------------
  DATABRICKS_HOST                    Workspace URL, e.g. https://myworkspace.azuredatabricks.net
  APP_AUTH_TYPE                      One of the four values listed above

Compute env vars (exactly one required)
---------------------------------------
  DATABRICKS_SERVERLESS_COMPUTE_ID   Set to "auto" for serverless compute (preferred)
  DATABRICKS_CLUSTER_ID              Classic cluster ID (alternative)

  CRITICAL: Do NOT set both in the same environment — the SDK raises:
  "Can't set both cluster id and serverless_compute_id"

Per-auth env vars
-----------------
  pat:
    DATABRICKS_TOKEN
  oauth_m2m:
    DATABRICKS_CLIENT_ID     Service Principal UUID
    DATABRICKS_CLIENT_SECRET Service Principal OAuth secret
  u2m_token_env:
    DATABRICKS_ACCESS_TOKEN  Pre-obtained OAuth access token
  u2m_custom_oauth_app:
    DATABRICKS_U2M_CLIENT_ID     Custom OAuth app client ID from Account Console
    DATABRICKS_REDIRECT_URI      Optional (default: http://localhost:8080/callback)
    DATABRICKS_U2M_CLIENT_SECRET Optional (required for confidential OAuth apps)

PWAF compliance notes
---------------------
- User-Agent ``pkona_dbconnect/1.0.0`` is set via ``.userAgent()`` on
  DatabricksSession.builder.  End users must NOT configure this value.
- APP_AUTH_TYPE is used (not DATABRICKS_AUTH_TYPE) to avoid SDK conflicts.
- auth_type="oauth-m2m" (hyphen) MUST be passed to Config for M2M auth so
  the SDK uses client-credentials flow and skips default credential resolution.
- DATABRICKS_CLIENT_ID is the M2M service principal UUID.
  DATABRICKS_U2M_CLIENT_ID is the custom OAuth app client ID.
  Never mix these two variables.
- Always call spark.stop() in a finally block to release resources.
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
import string
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

import requests
from databricks.connect import DatabricksSession
from databricks.sdk.config import Config

# ---------------------------------------------------------------------------
# Connector identity — hard-coded, NOT user-configurable
# ---------------------------------------------------------------------------
_USER_AGENT: str = "pkona_dbconnect/1.0.0"
_DEFAULT_REDIRECT_URI: str = "http://localhost:8080/callback"
_PKCE_TIMEOUT_SEC: int = 120


# ---------------------------------------------------------------------------
# Host helper
# ---------------------------------------------------------------------------

def _normalize_host(host: str) -> str:
    """Ensure host has an https:// prefix and no trailing slash.

    The Databricks SDK Config requires a full URL with scheme.

    Args:
        host: Workspace URL with or without https://.

    Returns:
        URL guaranteed to start with ``https://`` and have no trailing slash.
    """
    host = host.strip().rstrip("/")
    if not host.startswith("https://") and not host.startswith("http://"):
        return f"https://{host}"
    return host


# ---------------------------------------------------------------------------
# Compute resolution
# ---------------------------------------------------------------------------

def _resolve_compute() -> dict[str, str]:
    """Resolve compute configuration from environment variables.

    Compute priority:
    1. DATABRICKS_SERVERLESS_COMPUTE_ID — set to "auto" for serverless (preferred)
    2. DATABRICKS_CLUSTER_ID            — classic cluster fallback

    Returns:
        Dict with exactly one key: ``serverless_compute_id`` or ``cluster_id``.

    Raises:
        ValueError: If neither compute variable is set.

    Note:
        Only one key must be present.  Passing both to Config raises:
        "Can't set both cluster id and serverless_compute_id"
    """
    serverless = os.environ.get("DATABRICKS_SERVERLESS_COMPUTE_ID", "").strip()
    if serverless:
        return {"serverless_compute_id": serverless}

    cluster_id = os.environ.get("DATABRICKS_CLUSTER_ID", "").strip()
    if cluster_id:
        return {"cluster_id": cluster_id}

    raise ValueError(
        "No compute configured. "
        "Set DATABRICKS_SERVERLESS_COMPUTE_ID=auto (preferred) "
        "or DATABRICKS_CLUSTER_ID=<cluster-id>."
    )


# ---------------------------------------------------------------------------
# U2M PKCE browser flow helpers
# ---------------------------------------------------------------------------

def _generate_pkce_pair() -> tuple[str, str]:
    """Generate a PKCE code_verifier and corresponding S256 code_challenge.

    Returns:
        Tuple of (code_verifier, code_challenge).
    """
    allowed = string.ascii_letters + string.digits + "-._~"
    verifier = "".join(secrets.choice(allowed) for _ in range(64))
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return verifier, challenge


def _run_pkce_flow(
    host_url: str,
    client_id: str,
    redirect_uri: str = _DEFAULT_REDIRECT_URI,
    client_secret: Optional[str] = None,
) -> str:
    """Execute an OAuth U2M PKCE browser flow and return the access token.

    Opens the user's browser, starts a local callback server, waits for the
    authorization code, then exchanges it for an access token.

    HTTPServer pitfalls handled:
    - ``server.timeout`` prevents ``handle_request()`` from blocking forever.
    - A ``threading.Event`` distinguishes the real OAuth callback from browser
      prefetch/favicon requests.
    - ``server.server_close()`` avoids the hang that ``server.shutdown()``
      causes when used with ``handle_request()``.

    Args:
        host_url:      Workspace URL with https:// prefix.
        client_id:     Custom OAuth app client ID (DATABRICKS_U2M_CLIENT_ID).
                       This is NOT the M2M service principal UUID.
        redirect_uri:  Redirect URI registered on the custom OAuth app.
        client_secret: Required only for confidential OAuth apps.

    Returns:
        OAuth access token string.

    Raises:
        RuntimeError: If no authorization code arrives within the timeout.
        requests.HTTPError: If the token exchange POST fails.
    """
    parsed = urlparse(redirect_uri)
    callback_path = parsed.path or "/callback"
    port = parsed.port or 8080

    verifier, challenge = _generate_pkce_pair()
    state = secrets.token_urlsafe(32)

    auth_url = f"{host_url.rstrip('/')}/oidc/v1/authorize?" + urllib.parse.urlencode({
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": "all-apis",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
    })

    code_holder: list[str] = []
    callback_signal = threading.Event()

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # type: ignore[override]
            req_path = urlparse(self.path).path
            if req_path == callback_path:
                code = parse_qs(urlparse(self.path).query).get("code", [None])[0]
                if code:
                    code_holder.append(code)
                    callback_signal.set()
                    self.send_response(200)
                    self.send_header("Content-type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(
                        b"<html><body><h1>Authentication successful!</h1>"
                        b"<p>You may close this window.</p></body></html>"
                    )
                else:
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(b"Missing code parameter.")
            else:
                # Ignore favicon, prefetch, and other browser noise
                self.send_response(204)
                self.end_headers()

        def log_message(self, *args: Any) -> None:  # type: ignore[override]
            pass  # silence default server logs

    server = HTTPServer(("localhost", port), _Handler)
    server.timeout = _PKCE_TIMEOUT_SEC  # prevents handle_request() from blocking forever

    webbrowser.open(auth_url)
    print(f"[dbconnect] Browser opened. Waiting for OAuth callback at {redirect_uri} ...", flush=True)

    while not callback_signal.is_set():
        server.handle_request()

    server.server_close()  # use server_close(), NOT shutdown()

    if not code_holder:
        raise RuntimeError(
            f"[dbconnect] PKCE flow timed out after {_PKCE_TIMEOUT_SEC}s — "
            "no authorization code received."
        )

    token_payload: dict[str, str] = {
        "grant_type": "authorization_code",
        "code": code_holder[0],
        "redirect_uri": redirect_uri,
        "client_id": client_id,
        "code_verifier": verifier,
    }
    if client_secret:
        token_payload["client_secret"] = client_secret

    resp = requests.post(
        f"{host_url.rstrip('/')}/oidc/v1/token",
        data=token_payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


# ---------------------------------------------------------------------------
# Connector class
# ---------------------------------------------------------------------------

class DatabricksConnectConnector:
    """PWAF-compliant Databricks Connect connector.

    Builds a DatabricksSession using ``databricks-connect`` with the PWAF
    User-Agent ``pkona_dbconnect/1.0.0`` set via ``.userAgent()`` on the
    session builder.

    Auth types (set via APP_AUTH_TYPE env var or constructor arg):
      pat                   — Personal Access Token
      oauth_m2m             — OAuth M2M (recommended for production)
      u2m_token_env         — Pre-obtained OAuth access token
      u2m_custom_oauth_app  — PKCE browser flow with a custom OAuth app

    Compute selection follows environment priority:
      1. DATABRICKS_SERVERLESS_COMPUTE_ID=auto  (preferred)
      2. DATABRICKS_CLUSTER_ID=<id>             (classic cluster fallback)

    Example::

        connector = DatabricksConnectConnector.from_env()
        spark = connector.get_session()
        try:
            schemas = connector.list_schemas(spark, catalog="main")
            info = connector.verify_connectivity(spark)
        finally:
            spark.stop()
    """

    #: PWAF User-Agent — connector-level constant, not user-configurable
    USER_AGENT: str = _USER_AGENT

    def __init__(self, host: str, auth_type: str, **credentials: Any) -> None:
        """Initialize the connector.

        Args:
            host:          Workspace URL (with or without https://).
            auth_type:     One of pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app.
            **credentials: Auth-type-specific fields.  Resolved from env if absent.
        """
        self._host = _normalize_host(host)
        self._auth_type = auth_type.strip().lower()
        self._creds = credentials

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def from_env(cls) -> "DatabricksConnectConnector":
        """Construct a connector from environment variables.

        Reads APP_AUTH_TYPE and the corresponding credential variables.

        Returns:
            Fully initialised DatabricksConnectConnector.

        Raises:
            ValueError: If required env vars are absent or APP_AUTH_TYPE is unknown.
        """
        host = os.environ.get("DATABRICKS_HOST", "").strip()
        auth_type = os.environ.get("APP_AUTH_TYPE", "").strip().lower()

        if not host:
            raise ValueError("DATABRICKS_HOST is required.")
        if not auth_type:
            raise ValueError(
                "APP_AUTH_TYPE is required. "
                "Valid values: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app"
            )

        creds: dict[str, Any] = {}

        if auth_type == "pat":
            token = os.environ.get("DATABRICKS_TOKEN", "").strip()
            if not token:
                raise ValueError("APP_AUTH_TYPE=pat requires DATABRICKS_TOKEN.")
            creds["token"] = token

        elif auth_type == "oauth_m2m":
            client_id = os.environ.get("DATABRICKS_CLIENT_ID", "").strip()
            client_secret = os.environ.get("DATABRICKS_CLIENT_SECRET", "").strip()
            if not client_id or not client_secret:
                raise ValueError(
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
                raise ValueError(
                    "APP_AUTH_TYPE=u2m_token_env requires DATABRICKS_ACCESS_TOKEN "
                    "(or DATABRICKS_TOKEN as fallback)."
                )
            creds["access_token"] = access_token

        elif auth_type == "u2m_custom_oauth_app":
            u2m_client_id = os.environ.get("DATABRICKS_U2M_CLIENT_ID", "").strip()
            if not u2m_client_id:
                raise ValueError(
                    "APP_AUTH_TYPE=u2m_custom_oauth_app requires DATABRICKS_U2M_CLIENT_ID "
                    "(the custom OAuth app client ID from Account Console → App connections, "
                    "not the M2M service principal DATABRICKS_CLIENT_ID)."
                )
            creds["u2m_client_id"] = u2m_client_id
            redirect_uri = os.environ.get("DATABRICKS_REDIRECT_URI", "").strip()
            if redirect_uri:
                creds["redirect_uri"] = redirect_uri
            u2m_secret = os.environ.get("DATABRICKS_U2M_CLIENT_SECRET", "").strip()
            if u2m_secret:
                creds["u2m_client_secret"] = u2m_secret

        else:
            raise ValueError(
                f"Unknown APP_AUTH_TYPE '{auth_type}'. "
                "Valid values: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app"
            )

        return cls(host=host, auth_type=auth_type, **creds)

    # ------------------------------------------------------------------
    # Session builder
    # ------------------------------------------------------------------

    def get_session(self) -> DatabricksSession:
        """Build and return a DatabricksSession for the configured auth type.

        The session has User-Agent ``pkona_dbconnect/1.0.0`` set via
        ``.userAgent()`` on the builder.

        Compute is resolved from environment variables (serverless preferred,
        classic cluster fallback).

        Returns:
            DatabricksSession ready for Spark operations.

        Raises:
            ValueError: On missing compute configuration or invalid credentials.
        """
        compute_kw = _resolve_compute()
        config = self._build_config(compute_kw)
        return (
            DatabricksSession.builder
            .sdkConfig(config)
            .userAgent(self.USER_AGENT)
            .getOrCreate()
        )

    def _build_config(self, compute_kw: dict[str, str]) -> Config:
        """Dispatch to the appropriate Config factory for the chosen auth type.

        Args:
            compute_kw: Dict with exactly one of serverless_compute_id or cluster_id.

        Returns:
            databricks.sdk.config.Config instance.
        """
        if self._auth_type == "pat":
            return self._config_for_pat(compute_kw)
        elif self._auth_type == "oauth_m2m":
            return self._config_for_m2m(compute_kw)
        elif self._auth_type == "u2m_token_env":
            return self._config_for_u2m_token_env(compute_kw)
        elif self._auth_type == "u2m_custom_oauth_app":
            return self._config_for_u2m_custom_app(compute_kw)
        else:
            raise ValueError(
                f"[dbconnect] Unsupported auth_type: {self._auth_type!r}. "
                "Valid values: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app"
            )

    def _config_for_pat(self, compute_kw: dict[str, str]) -> Config:
        """PAT auth: Config(host, token, <compute>)."""
        token = self._creds.get("token") or os.environ.get("DATABRICKS_TOKEN", "").strip()
        if not token:
            raise ValueError("[dbconnect] PAT auth requires DATABRICKS_TOKEN.")
        return Config(host=self._host, token=token, **compute_kw)

    def _config_for_m2m(self, compute_kw: dict[str, str]) -> Config:
        """OAuth M2M auth: Config(host, client_id, client_secret, auth_type='oauth-m2m', <compute>).

        auth_type="oauth-m2m" (hyphen) is REQUIRED.  Without it the SDK runs
        default credential resolution and may pick up conflicting credentials.
        """
        client_id = self._creds.get("client_id") or os.environ.get("DATABRICKS_CLIENT_ID", "").strip()
        client_secret = self._creds.get("client_secret") or os.environ.get("DATABRICKS_CLIENT_SECRET", "").strip()
        if not client_id or not client_secret:
            raise ValueError(
                "[dbconnect] oauth_m2m auth requires DATABRICKS_CLIENT_ID and "
                "DATABRICKS_CLIENT_SECRET."
            )
        return Config(
            host=self._host,
            client_id=client_id,
            client_secret=client_secret,
            auth_type="oauth-m2m",  # hyphen required by SDK
            **compute_kw,
        )

    def _config_for_u2m_token_env(self, compute_kw: dict[str, str]) -> Config:
        """U2M token-env auth: Config(host, token=<pre-obtained-token>, <compute>)."""
        token = (
            self._creds.get("access_token")
            or os.environ.get("DATABRICKS_ACCESS_TOKEN", "").strip()
            or os.environ.get("DATABRICKS_TOKEN", "").strip()
        )
        if not token:
            raise ValueError(
                "[dbconnect] u2m_token_env auth requires DATABRICKS_ACCESS_TOKEN."
            )
        return Config(host=self._host, token=token, **compute_kw)

    def _config_for_u2m_custom_app(self, compute_kw: dict[str, str]) -> Config:
        """U2M custom OAuth app auth: PKCE flow → access_token → Config(host, token, <compute>).

        The PKCE flow uses DATABRICKS_U2M_CLIENT_ID (the custom OAuth app
        client ID from Account Console → App connections), NOT DATABRICKS_CLIENT_ID
        which is reserved for M2M service principal credentials.
        """
        client_id = (
            self._creds.get("u2m_client_id")
            or os.environ.get("DATABRICKS_U2M_CLIENT_ID", "").strip()
        )
        if not client_id:
            raise ValueError(
                "[dbconnect] u2m_custom_oauth_app requires DATABRICKS_U2M_CLIENT_ID."
            )
        client_secret = (
            self._creds.get("u2m_client_secret")
            or os.environ.get("DATABRICKS_U2M_CLIENT_SECRET", "").strip()
            or None
        )
        redirect_uri = (
            self._creds.get("redirect_uri")
            or os.environ.get("DATABRICKS_REDIRECT_URI", "").strip()
            or _DEFAULT_REDIRECT_URI
        )

        access_token = _run_pkce_flow(
            host_url=self._host,
            client_id=client_id,
            redirect_uri=redirect_uri,
            client_secret=client_secret,
        )
        return Config(host=self._host, token=access_token, **compute_kw)

    # ------------------------------------------------------------------
    # Operations
    # ------------------------------------------------------------------

    @staticmethod
    def list_schemas(spark: DatabricksSession, catalog: str = "main"):
        """List schemas in the specified catalog using Spark SQL.

        Args:
            spark:   Active DatabricksSession.
            catalog: Catalog to list schemas from (default: main).

        Returns:
            pyspark.sql.DataFrame with schema metadata.
        """
        return spark.sql(f"SHOW SCHEMAS IN {catalog}")

    @staticmethod
    def verify_connectivity(spark: DatabricksSession):
        """Verify connectivity by querying current session context.

        Args:
            spark: Active DatabricksSession.

        Returns:
            pyspark.sql.DataFrame with user, catalog, database columns.
        """
        return spark.sql(
            "SELECT current_user() AS user, "
            "current_catalog() AS catalog, "
            "current_database() AS database"
        )

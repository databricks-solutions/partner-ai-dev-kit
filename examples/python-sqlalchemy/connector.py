"""
Databricks SQLAlchemy Connector — pkona / pyalch example
=========================================================

ISV: pkona
Product alias: pyalch
User-Agent: pkona_pyalch/1.0.0  (connector-level constant, NOT user-configurable)

What this module does
---------------------
Provides a PWAF-compliant SQLAlchemy interface to Databricks SQL Warehouses via
the ``databricks-sqlalchemy`` dialect.  Supports four authentication types,
selectable at runtime via the APP_AUTH_TYPE environment variable.

Supported auth types (APP_AUTH_TYPE)
--------------------------------------
  pat                   Personal Access Token — DATABRICKS_TOKEN
  oauth_m2m             OAuth M2M (service principal) — RECOMMENDED for production
  u2m_token_env         Pre-obtained OAuth U2M access token — DATABRICKS_ACCESS_TOKEN
  u2m_custom_oauth_app  PKCE browser flow with a custom OAuth app — DATABRICKS_U2M_CLIENT_ID

Common env vars (required for all auth types)
---------------------------------------------
  DATABRICKS_HOST        Workspace URL, e.g. https://myworkspace.azuredatabricks.net
  DATABRICKS_HTTP_PATH   SQL Warehouse HTTP path, e.g. /sql/1.0/warehouses/<id>
  APP_AUTH_TYPE          One of the four values listed above
  DATABRICKS_CATALOG     Optional default catalog (default: main)
  DATABRICKS_SCHEMA      Optional default schema (default: default)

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
- User-Agent ``pkona_pyalch/1.0.0`` is passed via ``user_agent_entry`` in
  ``connect_args`` on every engine.  End users must NOT configure this value.
- APP_AUTH_TYPE is used instead of DATABRICKS_AUTH_TYPE to avoid conflicting
  with the Databricks SDK's internal ``auth_type`` parameter.
- For oauth_m2m the ``creator=`` pattern on ``create_engine`` ensures a fresh
  SDK token is obtained each time the pool allocates a new connection, preventing
  stale-token 401 errors after the 1-hour OAuth expiry window.
- SQLAlchemy URLs require a bare hostname (no https://).  The _strip_scheme()
  helper normalizes the host before building the URL.
- DATABRICKS_CLIENT_ID is the M2M service principal UUID.
  DATABRICKS_U2M_CLIENT_ID is the custom OAuth app client ID.
  Never mix these two variables.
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
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests
from databricks.sdk.config import Config
from sqlalchemy import create_engine, text

# ---------------------------------------------------------------------------
# Connector identity — hard-coded, NOT user-configurable
# ---------------------------------------------------------------------------
_USER_AGENT: str = "pkona_pyalch/1.0.0"
_DEFAULT_REDIRECT_URI: str = "http://localhost:8080/callback"
_PKCE_TIMEOUT_SEC: int = 120


# ---------------------------------------------------------------------------
# Host helpers
# ---------------------------------------------------------------------------

def _strip_scheme(host: str) -> str:
    """Return bare hostname without https:// prefix.

    SQLAlchemy connection URLs require a bare hostname such as
    ``myworkspace.azuredatabricks.net``.  Strip any leading scheme and
    trailing path components.

    Args:
        host: Workspace URL, e.g. ``https://myworkspace.azuredatabricks.net``.

    Returns:
        Bare hostname string, e.g. ``myworkspace.azuredatabricks.net``.
    """
    return host.replace("https://", "").replace("http://", "").split("/")[0]


def _add_scheme(host: str) -> str:
    """Ensure host has an https:// prefix (required for SDK Config).

    Args:
        host: Workspace URL with or without scheme.

    Returns:
        URL guaranteed to start with ``https://``.
    """
    host = host.strip().rstrip("/")
    if not host.startswith("https://") and not host.startswith("http://"):
        return f"https://{host}"
    return host


# ---------------------------------------------------------------------------
# OAuth M2M token helper
# ---------------------------------------------------------------------------

def _fetch_m2m_token(host_url: str, client_id: str, client_secret: str) -> str:
    """Obtain a fresh OAuth M2M access token via the Databricks SDK Config.

    ``Config.authenticate()`` returns a headers dict of the form
    ``{"Authorization": "Bearer <token>"}``, not an object with a .token
    attribute.  This function extracts the raw token from that dict.

    Args:
        host_url:      Workspace URL with https:// prefix.
        client_id:     Service Principal UUID (DATABRICKS_CLIENT_ID).
        client_secret: Service Principal OAuth secret.

    Returns:
        Raw access token string (no ``Bearer`` prefix).

    Raises:
        ValueError: If the SDK returns no Authorization header.
    """
    cfg = Config(
        host=host_url,
        client_id=client_id,
        client_secret=client_secret,
        auth_type="oauth-m2m",  # required: prevents SDK default credential resolution
    )
    headers = cfg.authenticate()
    token = headers.get("Authorization", "").replace("Bearer ", "").strip()
    if not token:
        raise ValueError(
            "[pyalch] M2M: SDK did not return an Authorization header. "
            "Verify DATABRICKS_CLIENT_ID and DATABRICKS_CLIENT_SECRET."
        )
    return token


# ---------------------------------------------------------------------------
# U2M PKCE browser flow helpers
# ---------------------------------------------------------------------------

def _generate_pkce_pair() -> tuple[str, str]:
    """Generate a PKCE code_verifier and S256 code_challenge.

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
    client_secret: str | None = None,
) -> str:
    """Execute OAuth U2M PKCE browser flow and return the access token.

    Opens the user's browser to the Databricks authorize URL, starts a local
    callback server to capture the authorization code, then exchanges the code
    for an access token.

    HTTPServer pitfalls handled:
    - ``server.timeout`` prevents ``handle_request()`` from blocking forever.
    - A ``threading.Event`` ensures the actual OAuth callback is distinguished
      from browser prefetch/favicon requests.
    - ``server.server_close()`` is used instead of ``server.shutdown()``
      because the latter hangs when paired with ``handle_request()``.

    Args:
        host_url:      Workspace URL with https:// prefix.
        client_id:     Custom OAuth app client ID (DATABRICKS_U2M_CLIENT_ID).
                       This is NOT the M2M service principal UUID.
        redirect_uri:  Redirect URI registered on the OAuth app.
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
                    self.end_headers()
                    self.wfile.write(
                        b"<html><body><h1>Authentication successful.</h1>"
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
            pass  # silence default access log

    server = HTTPServer(("localhost", port), _Handler)
    server.timeout = _PKCE_TIMEOUT_SEC  # prevents handle_request() from blocking forever

    webbrowser.open(auth_url)
    print("[pyalch] Browser opened. Waiting for OAuth callback ...", flush=True)

    while not callback_signal.is_set():
        server.handle_request()

    server.server_close()  # use server_close(), NOT shutdown()

    if not code_holder:
        raise RuntimeError(
            f"[pyalch] PKCE flow timed out after {_PKCE_TIMEOUT_SEC}s — "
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

class DatabricksAlchemyConnector:
    """PWAF-compliant SQLAlchemy connector for Databricks SQL Warehouses.

    Builds a SQLAlchemy engine for the selected auth type and exposes two
    SQL operations: ``list_schemas`` and ``verify_connectivity``.

    Auth types (set via APP_AUTH_TYPE env var or the auth_type arg):
      pat                   — Personal Access Token
      oauth_m2m             — OAuth M2M (recommended for production)
      u2m_token_env         — Pre-obtained OAuth access token
      u2m_custom_oauth_app  — PKCE browser flow with a custom OAuth app

    The oauth_m2m type uses the ``creator=`` pattern on ``create_engine`` to
    ensure a fresh SDK token is fetched whenever the pool needs a new
    connection.  This prevents stale-token errors after the 1-hour OAuth expiry.

    Example::

        connector = DatabricksAlchemyConnector.from_env()
        schemas = connector.list_schemas()
        info = connector.verify_connectivity()
    """

    #: PWAF User-Agent — connector-level constant, not user-configurable
    USER_AGENT: str = _USER_AGENT

    def __init__(
        self,
        host: str,
        http_path: str,
        auth_type: str,
        catalog: str = "main",
        schema: str = "default",
        **credentials: Any,
    ) -> None:
        """Initialize the connector and build the SQLAlchemy engine.

        Args:
            host:       Workspace URL (with or without https://).
            http_path:  SQL Warehouse HTTP path.
            auth_type:  One of pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app.
            catalog:    Default catalog for queries (default: main).
            schema:     Default schema for queries (default: default).
            **credentials:
                pat:                  token=<str>
                oauth_m2m:            client_id=<str>, client_secret=<str>
                u2m_token_env:        access_token=<str>
                u2m_custom_oauth_app: u2m_client_id=<str>,
                                      redirect_uri=<str> (optional),
                                      u2m_client_secret=<str> (optional)

        Raises:
            ValueError: On unsupported auth_type or missing required credentials.
        """
        self._host_url = _add_scheme(host)
        self._bare_host = _strip_scheme(host)
        self._http_path = http_path.strip()
        self._auth_type = auth_type.strip().lower()
        self._catalog = catalog.strip() or "main"
        self._schema = schema.strip() or "default"
        self._creds = credentials
        self._engine = self._build_engine()

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def from_env(cls) -> "DatabricksAlchemyConnector":
        """Construct a connector from environment variables.

        Reads APP_AUTH_TYPE and the corresponding credential variables.

        Returns:
            Fully initialised DatabricksAlchemyConnector.

        Raises:
            ValueError: If required env vars are absent or APP_AUTH_TYPE is unknown.
        """
        host = os.environ.get("DATABRICKS_HOST", "").strip()
        http_path = os.environ.get("DATABRICKS_HTTP_PATH", "").strip()
        auth_type = os.environ.get("APP_AUTH_TYPE", "").strip().lower()
        catalog = os.environ.get("DATABRICKS_CATALOG", "main").strip() or "main"
        schema = os.environ.get("DATABRICKS_SCHEMA", "default").strip() or "default"

        if not host:
            raise ValueError("DATABRICKS_HOST is required.")
        if not http_path:
            raise ValueError("DATABRICKS_HTTP_PATH is required.")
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
            access_token = os.environ.get("DATABRICKS_ACCESS_TOKEN", "").strip()
            if not access_token:
                raise ValueError(
                    "APP_AUTH_TYPE=u2m_token_env requires DATABRICKS_ACCESS_TOKEN."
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

        return cls(
            host=host,
            http_path=http_path,
            auth_type=auth_type,
            catalog=catalog,
            schema=schema,
            **creds,
        )

    # ------------------------------------------------------------------
    # Engine construction
    # ------------------------------------------------------------------

    def _build_engine(self):  # type: ignore[no-untyped-def]
        """Build and return the SQLAlchemy engine for the configured auth type.

        For all token-based auth types a standard URL is used.  For oauth_m2m
        the ``creator=`` pattern is used so the pool fetches a fresh SDK token
        on every new connection, preventing 401s after the 1-hour OAuth expiry.

        Returns:
            sqlalchemy.engine.Engine instance.
        """
        if self._auth_type == "pat":
            url = self._connection_url(self._creds["token"])
            return create_engine(url, connect_args={"user_agent_entry": self.USER_AGENT})

        elif self._auth_type == "oauth_m2m":
            return self._m2m_engine()

        elif self._auth_type == "u2m_token_env":
            url = self._connection_url(self._creds["access_token"])
            return create_engine(url, connect_args={"user_agent_entry": self.USER_AGENT})

        elif self._auth_type == "u2m_custom_oauth_app":
            access_token = _run_pkce_flow(
                host_url=self._host_url,
                client_id=self._creds["u2m_client_id"],
                redirect_uri=self._creds.get("redirect_uri", _DEFAULT_REDIRECT_URI),
                client_secret=self._creds.get("u2m_client_secret"),
            )
            url = self._connection_url(access_token)
            return create_engine(url, connect_args={"user_agent_entry": self.USER_AGENT})

        else:
            raise ValueError(f"[pyalch] Unsupported auth_type: {self._auth_type!r}")

    def _connection_url(self, token: str) -> str:
        """Build a SQLAlchemy connection URL with URL-encoded user_agent_entry.

        The user_agent_entry query parameter is URL-encoded (``/`` becomes
        ``%2F``) so that URL parsers do not misinterpret the slash in the
        product version as a path separator.

        Args:
            token: Access or personal token.

        Returns:
            Connection URL string in the databricks:// scheme.
        """
        ua_encoded = urllib.parse.quote(self.USER_AGENT, safe="")
        return (
            f"databricks://token:{token}@{self._bare_host}"
            f"?http_path={self._http_path}"
            f"&catalog={self._catalog}"
            f"&schema={self._schema}"
            f"&user_agent_entry={ua_encoded}"
        )

    def _m2m_engine(self):  # type: ignore[no-untyped-def]
        """Build a SQLAlchemy engine using the creator= pattern for OAuth M2M.

        The ``creator=`` callable is invoked by SQLAlchemy's connection pool
        every time it needs a new underlying DBAPI connection.  By calling
        ``Config.authenticate()`` inside the creator, a fresh OAuth token is
        obtained at connection-open time, which avoids stale-token 401 errors
        that occur when a token embedded in the URL expires mid-session.

        Returns:
            sqlalchemy.engine.Engine using the creator= pattern.
        """
        import databricks.sql as _dbsql  # local import keeps top-level clean

        host_url = self._host_url
        bare_host = self._bare_host
        client_id = self._creds["client_id"]
        client_secret = self._creds["client_secret"]
        http_path = self._http_path
        user_agent = self.USER_AGENT

        def _creator():  # type: ignore[no-untyped-def]
            """Fetch a fresh M2M token and open a DBAPI connection."""
            cfg = Config(
                host=host_url,
                client_id=client_id,
                client_secret=client_secret,
                auth_type="oauth-m2m",
            )
            headers = cfg.authenticate()
            token = headers.get("Authorization", "").replace("Bearer ", "").strip()
            if not token:
                raise RuntimeError(
                    "[pyalch] M2M creator: SDK returned empty token. "
                    "Check DATABRICKS_CLIENT_ID and DATABRICKS_CLIENT_SECRET."
                )
            return _dbsql.connect(
                server_hostname=bare_host,
                http_path=http_path,
                access_token=token,
                _user_agent_entry=user_agent,
            )

        # Provide a minimal databricks:// URL so SQLAlchemy registers the dialect;
        # all actual connection logic is in the creator callable.
        return create_engine("databricks://", creator=_creator)

    # ------------------------------------------------------------------
    # Public operations
    # ------------------------------------------------------------------

    def list_schemas(self, catalog: str | None = None) -> list[Any]:
        """List schemas in the specified catalog.

        Executes ``SHOW SCHEMAS IN <catalog>`` via SQLAlchemy.

        Args:
            catalog: Catalog to query. Falls back to the connector's default.

        Returns:
            List of Row objects; each row contains at least a ``databaseName``
            column (the schema name).

        Raises:
            Exception: Wraps any underlying SQLAlchemy or driver error.
        """
        target = catalog or self._catalog
        sql = f"SHOW SCHEMAS IN {target}"
        with self._engine.connect() as conn:
            result = conn.execute(text(sql))
            return result.fetchall()

    def verify_connectivity(self) -> dict[str, Any]:
        """Verify connectivity by querying current session metadata.

        Executes ``SELECT current_user(), current_catalog(), current_database()``
        and returns the results as a dictionary.

        Returns:
            Dict with keys ``user``, ``catalog``, ``database``.

        Raises:
            Exception: If the query fails (auth error, warehouse down, etc.).
        """
        sql = (
            "SELECT current_user() AS user, "
            "current_catalog() AS catalog, "
            "current_database() AS database"
        )
        with self._engine.connect() as conn:
            row = conn.execute(text(sql)).fetchone()
            if row is None:
                raise RuntimeError("[pyalch] verify_connectivity: query returned no rows.")
            mapping = row._mapping
            return {
                "user": mapping["user"],
                "catalog": mapping["catalog"],
                "database": mapping["database"],
            }

    def dispose(self) -> None:
        """Dispose the connection pool and release all underlying connections."""
        self._engine.dispose()

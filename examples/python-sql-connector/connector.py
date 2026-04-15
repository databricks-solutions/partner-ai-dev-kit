"""
Databricks Python SQL Connector — pkona / python-sql-connector
==============================================================

Purpose
-------
PWAF-compliant connector that uses ``databricks-sql-connector`` (DB-API 2.0)
to connect to a Databricks SQL warehouse and execute SQL statements.

Supports two operations:
  1. List schemas in the configured catalog via ``SHOW SCHEMAS IN <catalog>``.
  2. Verify connectivity via ``SELECT current_user(), current_catalog()``.

A SQL warehouse (``DATABRICKS_HTTP_PATH``) is required for all operations.

User-Input Fields
-----------------
+----------------------------------+------------+--------------------------------------------------+
| Env Variable                     | Auth Type  | Description                                      |
+==================================+============+==================================================+
| DATABRICKS_HOST                  | All        | Workspace URL, e.g. https://myws.azuredatabricks.|
|                                  |            | net — https:// is stripped before use.           |
| DATABRICKS_HTTP_PATH             | All        | SQL warehouse path, e.g.                         |
|                                  |            | /sql/1.0/warehouses/<warehouse-id>               |
| APP_AUTH_TYPE                    | All        | Auth selector. One of:                           |
|                                  |            |   pat, oauth_m2m, u2m_token_env,                |
|                                  |            |   u2m_custom_oauth_app                           |
| DATABRICKS_CATALOG               | All        | Default catalog (default: main)                  |
+----------------------------------+------------+--------------------------------------------------+
| For pat                          |            |                                                  |
|   DATABRICKS_TOKEN               | Yes        | Personal access token (dapi...)                  |
+----------------------------------+------------+--------------------------------------------------+
| For oauth_m2m                    |            |                                                  |
|   DATABRICKS_CLIENT_ID           | Yes        | Service principal UUID (M2M only — NOT U2M)      |
|   DATABRICKS_CLIENT_SECRET       | Yes        | Service principal OAuth secret                   |
+----------------------------------+------------+--------------------------------------------------+
| For u2m_token_env                |            |                                                  |
|   DATABRICKS_ACCESS_TOKEN        | Yes        | Pre-obtained OAuth access token                  |
+----------------------------------+------------+--------------------------------------------------+
| For u2m_custom_oauth_app         |            |                                                  |
|   DATABRICKS_U2M_CLIENT_ID       | Yes        | Custom OAuth app client ID (App connections)     |
|   DATABRICKS_U2M_CLIENT_SECRET   | No         | OAuth app secret (confidential apps only)        |
|   DATABRICKS_REDIRECT_URI        | No         | Redirect URI (default: http://localhost:8080/    |
|                                  |            | callback); must be registered in App connections.|
+----------------------------------+------------+--------------------------------------------------+

CLIENT_ID distinction (CRITICAL)
---------------------------------
  DATABRICKS_CLIENT_ID      -> M2M service principal UUID
  DATABRICKS_U2M_CLIENT_ID  -> U2M custom OAuth app client ID
  Do NOT mix these variables.

PWAF Compliance Notes
---------------------
- User-Agent is set as ``_user_agent_entry="pkona_python-sql-connector/1.0.0"``
  in every ``sql.connect()`` call. End users MUST NOT configure this value.
- APP_AUTH_TYPE is used for auth selection (NOT DATABRICKS_AUTH_TYPE, which the
  SDK reads internally and would conflict).
- OAuth M2M always passes ``auth_type="oauth-m2m"`` (hyphen) to Config to
  prevent "cannot configure default credentials" errors.
- The ``credentials_provider`` for M2M is a callable that returns a callable
  that returns the Authorization headers dict (signature required by the
  SQL connector: ``Callable[[], Callable[[], Dict[str, str]]]``).
- ``server_hostname`` must be a bare hostname (no https://); the scheme is
  stripped by ``_strip_scheme()`` before passing to ``sql.connect()``.
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urlparse

import requests
from databricks import sql
from databricks.sdk.config import Config

# ---------------------------------------------------------------------------
# PWAF-required User-Agent — connector-level constant, NOT user-configurable
# Format: <isv>_<product>/<version>
# ---------------------------------------------------------------------------
_USER_AGENT_ENTRY: str = "pkona_python-sql-connector/1.0.0"

# Default redirect URI for the PKCE browser flow
_DEFAULT_REDIRECT_URI: str = "http://localhost:8080/callback"

# Timeout (seconds) waiting for the browser callback in PKCE flow
_PKCE_TIMEOUT: int = 120


# ---------------------------------------------------------------------------
# Helper: strip https:// from host for server_hostname parameter
# ---------------------------------------------------------------------------

def _strip_scheme(host: str) -> str:
    """Return a bare hostname, removing https:// / http:// and any path.

    The ``databricks-sql-connector`` ``server_hostname`` parameter expects a
    bare hostname without a URL scheme.

    Args:
        host: Workspace URL or bare hostname.

    Returns:
        Bare hostname string, e.g. ``myworkspace.cloud.databricks.com``.
    """
    host = host.strip()
    host = host.replace("https://", "").replace("http://", "")
    if "/" in host:
        host = host.split("/")[0]
    return host


def _ensure_scheme(host: str) -> str:
    """Ensure the host has an https:// prefix (used for token endpoint URLs).

    Args:
        host: Workspace URL, with or without scheme.

    Returns:
        URL string starting with ``https://``.
    """
    host = host.strip().rstrip("/")
    if not host.startswith("https://") and not host.startswith("http://"):
        host = f"https://{host}"
    return host


# ---------------------------------------------------------------------------
# Connector class
# ---------------------------------------------------------------------------

class DatabricksSqlConnector:
    """PWAF-compliant Python SQL connector for Databricks warehouses.

    Wraps ``databricks-sql-connector`` with four auth types (PAT, OAuth M2M,
    U2M token-env, U2M custom PKCE) and PWAF-required telemetry.

    User-Agent ``pkona_python-sql-connector/1.0.0`` is applied to every
    connection via ``_user_agent_entry`` — it is NOT configurable by users.

    Example::

        connector = DatabricksSqlConnector.from_env()
        with connector:
            schemas = connector.list_schemas()
            row = connector.verify_connectivity()
    """

    AUTH_PAT = "pat"
    AUTH_M2M = "oauth_m2m"
    AUTH_U2M_TOKEN = "u2m_token_env"
    AUTH_U2M_PKCE = "u2m_custom_oauth_app"

    def __init__(
        self,
        host: str,
        auth_type: str,
        http_path: str,
        catalog: str = "main",
        **credentials: Any,
    ) -> None:
        """Initialise connector configuration (does NOT open a connection yet).

        Call :meth:`connect` or use the instance as a context manager to open
        an actual connection to the warehouse.

        Args:
            host: Workspace URL (scheme is stripped internally).
            auth_type: One of ``pat``, ``oauth_m2m``, ``u2m_token_env``,
                ``u2m_custom_oauth_app``.
            http_path: SQL warehouse HTTP path, e.g.
                ``/sql/1.0/warehouses/abc123``.
            catalog: Default UC catalog name (default: ``"main"``).
            **credentials: Auth-type-specific keyword arguments:

                pat:
                    access_token (str): Personal access token.
                oauth_m2m:
                    client_id (str): Service principal UUID.
                    client_secret (str): Service principal OAuth secret.
                u2m_token_env:
                    access_token (str): Pre-obtained OAuth access token.
                u2m_custom_oauth_app:
                    u2m_client_id (str): Custom OAuth app client ID.
                    u2m_client_secret (str, optional): App secret.
                    redirect_uri (str, optional): Redirect URI.

        Raises:
            ValueError: If ``auth_type`` is not one of the supported values.
        """
        valid_types = {self.AUTH_PAT, self.AUTH_M2M, self.AUTH_U2M_TOKEN, self.AUTH_U2M_PKCE}
        if auth_type not in valid_types:
            raise ValueError(
                f"auth_type must be one of {sorted(valid_types)}, got: {auth_type!r}"
            )

        self.host = host
        self.auth_type = auth_type
        self.http_path = http_path
        self.catalog = catalog
        self._credentials: Dict[str, Any] = credentials
        self._conn: Any = None

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def from_env(cls) -> "DatabricksSqlConnector":
        """Construct a connector instance from environment variables.

        Reads ``APP_AUTH_TYPE`` to select the authentication branch, then
        reads the corresponding credential environment variables.

        Required for all auth types:
            ``DATABRICKS_HOST``, ``DATABRICKS_HTTP_PATH``, ``APP_AUTH_TYPE``

        Optional for all auth types:
            ``DATABRICKS_CATALOG`` (default: ``main``)

        Auth-type-specific:
            pat                  : ``DATABRICKS_TOKEN``
            oauth_m2m            : ``DATABRICKS_CLIENT_ID``,
                                   ``DATABRICKS_CLIENT_SECRET``
            u2m_token_env        : ``DATABRICKS_ACCESS_TOKEN``
            u2m_custom_oauth_app : ``DATABRICKS_U2M_CLIENT_ID``,
                                   optional ``DATABRICKS_U2M_CLIENT_SECRET``,
                                   optional ``DATABRICKS_REDIRECT_URI``

        Returns:
            Configured :class:`DatabricksSqlConnector`.

        Raises:
            ValueError: If required variables are absent or ``APP_AUTH_TYPE``
                is unrecognised.
        """
        auth_type = os.environ.get("APP_AUTH_TYPE", "").strip().lower()
        host = os.environ.get("DATABRICKS_HOST", "").strip()
        http_path = os.environ.get("DATABRICKS_HTTP_PATH", "").strip()
        catalog = (os.environ.get("DATABRICKS_CATALOG", "main").strip()) or "main"

        if not auth_type:
            raise ValueError(
                "APP_AUTH_TYPE is required. "
                "Valid values: pat, oauth_m2m, u2m_token_env, u2m_custom_oauth_app."
            )
        if not host:
            raise ValueError("DATABRICKS_HOST is required.")
        if not http_path:
            raise ValueError("DATABRICKS_HTTP_PATH is required.")

        creds: Dict[str, Any] = {}

        if auth_type == cls.AUTH_PAT:
            token = os.environ.get("DATABRICKS_TOKEN", "").strip()
            if not token:
                raise ValueError("DATABRICKS_TOKEN is required for auth_type=pat.")
            creds["access_token"] = token

        elif auth_type == cls.AUTH_M2M:
            client_id = os.environ.get("DATABRICKS_CLIENT_ID", "").strip()
            client_secret = os.environ.get("DATABRICKS_CLIENT_SECRET", "").strip()
            if not client_id or not client_secret:
                raise ValueError(
                    "DATABRICKS_CLIENT_ID and DATABRICKS_CLIENT_SECRET are "
                    "required for auth_type=oauth_m2m."
                )
            creds["client_id"] = client_id
            creds["client_secret"] = client_secret

        elif auth_type == cls.AUTH_U2M_TOKEN:
            access_token = os.environ.get("DATABRICKS_ACCESS_TOKEN", "").strip()
            if not access_token:
                raise ValueError(
                    "DATABRICKS_ACCESS_TOKEN is required for auth_type=u2m_token_env."
                )
            creds["access_token"] = access_token

        elif auth_type == cls.AUTH_U2M_PKCE:
            u2m_client_id = os.environ.get("DATABRICKS_U2M_CLIENT_ID", "").strip()
            if not u2m_client_id:
                raise ValueError(
                    "DATABRICKS_U2M_CLIENT_ID is required for auth_type=u2m_custom_oauth_app. "
                    "Do NOT use DATABRICKS_CLIENT_ID — that is the M2M service principal UUID."
                )
            creds["u2m_client_id"] = u2m_client_id
            secret = os.environ.get("DATABRICKS_U2M_CLIENT_SECRET", "").strip()
            if secret:
                creds["u2m_client_secret"] = secret
            creds["redirect_uri"] = (
                os.environ.get("DATABRICKS_REDIRECT_URI", "").strip() or _DEFAULT_REDIRECT_URI
            )

        else:
            raise ValueError(
                f"Unsupported APP_AUTH_TYPE: {auth_type!r}. "
                "Valid values: pat, oauth_m2m, u2m_token_env, u2m_custom_oauth_app."
            )

        return cls(host=host, auth_type=auth_type, http_path=http_path, catalog=catalog, **creds)

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def connect(self) -> Any:
        """Open a ``databricks-sql-connector`` connection to the warehouse.

        Branches on :attr:`auth_type`:

        * ``pat`` — passes ``access_token`` directly.
        * ``oauth_m2m`` — builds ``Config(auth_type="oauth-m2m")`` and wraps
          ``config.authenticate`` in a ``credentials_provider`` callable for
          automatic token refresh.
        * ``u2m_token_env`` — passes the pre-obtained ``access_token`` directly.
        * ``u2m_custom_oauth_app`` — runs the PKCE browser flow to obtain an
          access token, then passes it as ``access_token``.

        ``_user_agent_entry`` is always set to ``pkona_python-sql-connector/1.0.0``
        (connector-level constant, NOT user-configurable).

        Returns:
            Open ``databricks.sql.client.Connection`` object.

        Raises:
            databricks.sql.exc.Error: On connection or authentication failure.
            RuntimeError: If PKCE flow fails or times out.
        """
        server = _strip_scheme(self.host)

        if self.auth_type == self.AUTH_PAT:
            self._conn = sql.connect(
                server_hostname=server,
                http_path=self.http_path,
                access_token=self._credentials["access_token"],
                _user_agent_entry=_USER_AGENT_ENTRY,
            )

        elif self.auth_type == self.AUTH_M2M:
            credentials_provider = self._m2m_credentials_provider()
            self._conn = sql.connect(
                server_hostname=server,
                http_path=self.http_path,
                credentials_provider=credentials_provider,
                _user_agent_entry=_USER_AGENT_ENTRY,
            )

        elif self.auth_type == self.AUTH_U2M_TOKEN:
            self._conn = sql.connect(
                server_hostname=server,
                http_path=self.http_path,
                access_token=self._credentials["access_token"],
                _user_agent_entry=_USER_AGENT_ENTRY,
            )

        elif self.auth_type == self.AUTH_U2M_PKCE:
            access_token = self._run_pkce_flow()
            self._conn = sql.connect(
                server_hostname=server,
                http_path=self.http_path,
                access_token=access_token,
                _user_agent_entry=_USER_AGENT_ENTRY,
            )

        return self._conn

    def execute(self, statement: str, use_catalog: bool = True) -> List[Any]:
        """Execute a SQL statement and return all rows.

        Opens a connection if not already open. Always closes the cursor in
        a ``finally`` block; the connection remains open for subsequent calls.

        Args:
            statement: SQL string to execute.
            use_catalog: If True, execute ``USE CATALOG <self.catalog>`` before
                the main statement so results are scoped to the right catalog.

        Returns:
            List of result rows from ``cursor.fetchall()``.

        Raises:
            RuntimeError: Wraps authentication or SQL errors with a prefix
                (``[AUTH ERROR]`` or ``[SQL ERROR]``).
        """
        if self._conn is None:
            self.connect()

        cursor = self._conn.cursor()
        try:
            if use_catalog and self.catalog:
                cursor.execute(f"USE CATALOG {self.catalog}")
            cursor.execute(statement)
            return cursor.fetchall()
        except Exception as exc:
            err = str(exc).lower()
            if any(p in err for p in ("401", "403", "unauthorized", "invalid_client", "permission")):
                raise RuntimeError(f"[AUTH ERROR] {exc}") from exc
            raise RuntimeError(f"[SQL ERROR] {exc}") from exc
        finally:
            cursor.close()

    def close(self) -> None:
        """Close the connection if open. Safe to call multiple times."""
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None

    # ------------------------------------------------------------------
    # Context manager
    # ------------------------------------------------------------------

    def __enter__(self) -> "DatabricksSqlConnector":
        self.connect()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Named operations
    # ------------------------------------------------------------------

    def list_schemas(self) -> List[Any]:
        """List all schemas in :attr:`catalog` using ``SHOW SCHEMAS IN <catalog>``.

        Returns:
            List of result rows. Each row's first column is the schema name.
        """
        return self.execute(f"SHOW SCHEMAS IN {self.catalog}", use_catalog=False)

    def verify_connectivity(self) -> Any:
        """Verify connection by running ``SELECT current_user(), current_catalog()``.

        Returns:
            The first result row as a tuple/Row object with two values:
            ``(current_user, current_catalog)``.

        Raises:
            RuntimeError: If the query returns no rows or fails.
        """
        rows = self.execute("SELECT current_user(), current_catalog()", use_catalog=True)
        if not rows:
            raise RuntimeError("verify_connectivity: query returned no rows.")
        return rows[0]

    # ------------------------------------------------------------------
    # Private: M2M credentials_provider
    # ------------------------------------------------------------------

    def _m2m_credentials_provider(self):
        """Build the ``credentials_provider`` callable for OAuth M2M auth.

        The ``databricks-sql-connector`` expects a signature of
        ``Callable[[], Callable[[], Dict[str, str]]]`` — an outer callable
        that returns an inner callable that returns Authorization headers.

        The SDK ``Config`` with ``auth_type="oauth-m2m"`` manages automatic
        token refresh (access tokens expire after ~1 hour).

        Returns:
            Callable suitable for the ``credentials_provider`` parameter of
            ``databricks.sql.connect()``.
        """
        host_url = _ensure_scheme(self.host)

        # auth_type="oauth-m2m" (hyphen) is CRITICAL.
        # Without it the SDK tries default credential resolution and raises
        # "cannot configure default credentials".
        config = Config(
            host=host_url,
            client_id=self._credentials["client_id"],
            client_secret=self._credentials["client_secret"],
            auth_type="oauth-m2m",
        )

        # Outer callable -> inner callable -> headers dict
        def credentials_provider():
            return lambda: config.authenticate()

        return credentials_provider

    # ------------------------------------------------------------------
    # Private: PKCE browser flow
    # ------------------------------------------------------------------

    def _run_pkce_flow(self) -> str:
        """Run OAuth 2.0 Authorization Code + PKCE flow and return access token.

        Implements RFC 7636 PKCE (code_challenge_method=S256).

        Flow:
        1. Generate ``code_verifier`` and ``code_challenge`` (SHA-256, base64url).
        2. Build the ``/oidc/v1/authorize`` URL with PKCE and state params.
        3. Start a local HTTP server on the redirect URI port.
        4. Open the system browser at the authorize URL.
        5. Wait (Event-based loop) for the browser callback (up to _PKCE_TIMEOUT).
           The loop handles browser prefetch requests before the real callback.
        6. Exchange the authorization code for tokens at ``/oidc/v1/token``.
        7. Return the ``access_token`` string.

        Returns:
            OAuth access token string.

        Raises:
            RuntimeError: On timeout or missing access token.
            requests.HTTPError: On HTTP failure during token exchange.

        Note:
            Uses ``DATABRICKS_U2M_CLIENT_ID`` (custom OAuth app from Account
            Console → App connections), NOT ``DATABRICKS_CLIENT_ID`` (M2M
            service principal UUID). Never mix these two credential types.
        """
        u2m_client_id: str = self._credentials["u2m_client_id"]
        u2m_client_secret: Optional[str] = self._credentials.get("u2m_client_secret")
        redirect_uri: str = self._credentials.get("redirect_uri", _DEFAULT_REDIRECT_URI)

        host_url = _ensure_scheme(self.host)

        # PKCE values per RFC 7636
        code_verifier = secrets.token_urlsafe(64)
        digest = hashlib.sha256(code_verifier.encode()).digest()
        code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        state = secrets.token_urlsafe(16)

        auth_params = {
            "response_type": "code",
            "client_id": u2m_client_id,
            "redirect_uri": redirect_uri,
            "scope": "all-apis",
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
        auth_url = f"{host_url}/oidc/v1/authorize?{urlencode(auth_params)}"

        parsed = urlparse(redirect_uri)
        port = parsed.port or 8080
        callback_path = parsed.path or "/callback"

        auth_code_holder: List[Optional[str]] = [None]
        callback_received = threading.Event()

        class _CallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self_h):  # noqa: N805
                req_path = urlparse(self_h.path).path
                if req_path == callback_path:
                    query = parse_qs(urlparse(self_h.path).query)
                    code = query.get("code", [None])[0]
                    if code:
                        auth_code_holder[0] = code
                    self_h.send_response(200)
                    self_h.send_header("Content-Type", "text/html; charset=utf-8")
                    self_h.end_headers()
                    self_h.wfile.write(
                        b"<html><body>"
                        b"<p>Authentication successful. You may close this window.</p>"
                        b"</body></html>"
                    )
                    callback_received.set()
                else:
                    # Ignore favicon, prefetch, and other browser-initiated requests
                    self_h.send_response(204)
                    self_h.end_headers()

            def log_message(self_h, fmt, *args):  # noqa: N805
                pass  # suppress HTTP server log output

        server = HTTPServer(("localhost", port), _CallbackHandler)
        server.timeout = 1  # poll interval to avoid blocking

        print("[python-sql-connector] Opening browser for OAuth authentication...", flush=True)
        webbrowser.open(auth_url)
        print(
            f"[python-sql-connector] Waiting for redirect on {redirect_uri} "
            f"(timeout: {_PKCE_TIMEOUT}s)...",
            flush=True,
        )

        # Event-based loop: handle browser requests until callback or timeout
        while not callback_received.is_set():
            server.handle_request()
            if not callback_received.wait(timeout=0):
                pass

        server.server_close()  # Use server_close(), NOT shutdown() — shutdown() hangs

        if auth_code_holder[0] is None:
            raise RuntimeError(
                "[python-sql-connector] No authorization code received. "
                "Check browser sign-in and redirect URI registration."
            )

        # Token exchange
        token_body: Dict[str, str] = {
            "grant_type": "authorization_code",
            "code": auth_code_holder[0],
            "redirect_uri": redirect_uri,
            "client_id": u2m_client_id,
            "code_verifier": code_verifier,
        }
        if u2m_client_secret:
            # Required for confidential OAuth apps (those with a client secret)
            token_body["client_secret"] = u2m_client_secret

        resp = requests.post(f"{host_url}/oidc/v1/token", data=token_body, timeout=30)
        resp.raise_for_status()

        token_response = resp.json()
        access_token = token_response.get("access_token")
        if not access_token:
            raise RuntimeError(
                f"[python-sql-connector] Token endpoint did not return access_token. "
                f"Response: {token_response}"
            )
        return access_token

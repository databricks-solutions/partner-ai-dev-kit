"""
Databricks Python SDK Connector — pkona / python-sdk
======================================================

Purpose
-------
PWAF-compliant connector that authenticates to a Databricks workspace using
the ``databricks-sdk`` package and performs two Unity Catalog metadata
operations:

  1. List all schemas in a given catalog.
  2. Verify connectivity by resolving the current authenticated identity.

No SQL warehouse is required — this connector uses the UC Metadata REST API
exclusively (``client.schemas.list``, ``client.current_user.me``).

User-Input Fields
-----------------
+---------------------------------+-----------+---------------------------------------------------+
| Env Variable                    | Auth Type | Description                                       |
+=================================+===========+===================================================+
| DATABRICKS_HOST                 | All       | Workspace URL, e.g. https://myws.azuredatabricks. |
|                                 |           | net — https:// prefix is added if missing.        |
| APP_AUTH_TYPE                   | All       | Auth selector. One of:                            |
|                                 |           |   pat, oauth_m2m, u2m_token_env,                 |
|                                 |           |   u2m_custom_oauth_app, u2m_external_browser      |
| DATABRICKS_CATALOG              | All       | UC catalog name to list schemas in (default: main)|
+---------------------------------+-----------+---------------------------------------------------+
| For pat                         |           |                                                   |
|   DATABRICKS_TOKEN              | Yes       | Personal access token (dapi...)                   |
+---------------------------------+-----------+---------------------------------------------------+
| For oauth_m2m                   |           |                                                   |
|   DATABRICKS_CLIENT_ID          | Yes       | Service principal UUID                            |
|   DATABRICKS_CLIENT_SECRET      | Yes       | Service principal OAuth secret                    |
+---------------------------------+-----------+---------------------------------------------------+
| For u2m_external_browser        |           |                                                   |
|   (no extra variables)          |           | SDK opens system browser; Databricks built-in app |
+---------------------------------+-----------+---------------------------------------------------+
| For u2m_token_env               |           |                                                   |
|   DATABRICKS_ACCESS_TOKEN       | Yes       | Pre-obtained OAuth access token                   |
+---------------------------------+-----------+---------------------------------------------------+
| For u2m_custom_oauth_app        |           |                                                   |
|   DATABRICKS_U2M_CLIENT_ID      | Yes       | Custom OAuth app client ID (App connections)      |
|   DATABRICKS_U2M_CLIENT_SECRET  | No        | OAuth app secret (required for confidential apps) |
|   DATABRICKS_REDIRECT_URI       | No        | Redirect URI (default: http://localhost:8080/     |
|                                 |           | callback); must be registered in App connections. |
+---------------------------------+-----------+---------------------------------------------------+

CLIENT_ID distinction (CRITICAL)
---------------------------------
  DATABRICKS_CLIENT_ID      -> M2M service principal UUID (Workspace → Identity & access)
  DATABRICKS_U2M_CLIENT_ID  -> U2M custom OAuth app client ID (Account Console → App connections)
  Do NOT mix these two variables.

PWAF Compliance Notes
---------------------
- User-Agent is registered globally via ``useragent.with_partner("pkona")`` and
  ``useragent.with_product("pkona_python-sdk", "1.0.0")`` BEFORE WorkspaceClient
  is created. End users never configure this value.
- APP_AUTH_TYPE drives auth selection (NOT DATABRICKS_AUTH_TYPE; the SDK reads
  DATABRICKS_AUTH_TYPE internally and conflicts would cause errors).
- OAuth M2M always passes ``auth_type="oauth-m2m"`` (hyphen, not underscore) to
  Config to prevent "cannot configure default credentials" errors.
- The u2m_external_browser flow passes NO client_id to Config; M2M service
  principal client_id is invalid for browser OAuth flows.
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Event, Thread
from typing import List, Optional
from urllib.parse import parse_qs, urlencode, urlparse

import requests
from databricks.sdk import WorkspaceClient, useragent
from databricks.sdk.config import Config
from databricks.sdk.errors import NotFound, PermissionDenied, ResourceDoesNotExist

# ---------------------------------------------------------------------------
# PWAF telemetry — set once, globally, before any WorkspaceClient is created
# These values are connector-level constants; end users MUST NOT configure them.
# ---------------------------------------------------------------------------
_ISV = "pkona"
_PRODUCT = "pkona_python-sdk"
_PRODUCT_VERSION = "1.0.0"

useragent.with_partner(_ISV)
useragent.with_product(_PRODUCT, _PRODUCT_VERSION)

# ---------------------------------------------------------------------------
# PKCE / redirect defaults
# ---------------------------------------------------------------------------
_DEFAULT_REDIRECT_URI = "http://localhost:8080/callback"
_PKCE_CALLBACK_TIMEOUT = 120  # seconds


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalize_host(host: str) -> str:
    """Return host with https:// prefix and no trailing slash.

    Args:
        host: Raw workspace URL (with or without https://).

    Returns:
        Normalised URL string starting with ``https://``.
    """
    host = host.strip().rstrip("/")
    if not host.startswith("https://") and not host.startswith("http://"):
        host = f"https://{host}"
    return host


def _run_pkce_flow(
    host: str,
    client_id: str,
    redirect_uri: str = _DEFAULT_REDIRECT_URI,
    client_secret: Optional[str] = None,
) -> str:
    """Run OAuth 2.0 authorization code + PKCE flow and return an access token.

    Launches a local HTTP server, opens the system browser at the Databricks
    authorize URL, waits for the redirect callback, then exchanges the
    authorization code for an access token.

    Args:
        host: Workspace URL (already normalised with https://).
        client_id: Custom OAuth app client ID from Databricks App connections.
                   This MUST be from DATABRICKS_U2M_CLIENT_ID, NOT from
                   DATABRICKS_CLIENT_ID (M2M service principal UUID).
        redirect_uri: Redirect URI registered for the OAuth app.
        client_secret: OAuth app secret. Required for confidential apps.

    Returns:
        OAuth access token string.

    Raises:
        RuntimeError: If the browser callback is not received within
            ``_PKCE_CALLBACK_TIMEOUT`` seconds, or if no code is returned.
        requests.HTTPError: If the token exchange HTTP call fails.
    """
    parsed = urlparse(redirect_uri)
    port = parsed.port or 8080
    callback_path = parsed.path or "/callback"

    # Generate PKCE values per RFC 7636
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode()).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    state = secrets.token_urlsafe(32)

    auth_url = f"{host}/oidc/v1/authorize?" + urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "all-apis",
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
    )

    code_holder: List[Optional[str]] = [None]
    callback_received = Event()

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            req_path = urlparse(self.path).path
            if req_path == callback_path:
                params = parse_qs(urlparse(self.path).query)
                code = params.get("code", [None])[0]
                if code:
                    code_holder[0] = code
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(
                    b"<html><body>"
                    b"<p>Authentication successful. You may close this tab.</p>"
                    b"</body></html>"
                )
                callback_received.set()
            else:
                # Ignore browser prefetch requests (favicon, etc.)
                self.send_response(204)
                self.end_headers()

        def log_message(self, *args):  # noqa: ANN002
            pass  # suppress HTTP server log noise

    server = HTTPServer(("localhost", port), _Handler)
    server.timeout = 1  # poll interval — prevents indefinite blocking

    def _serve():
        while not callback_received.is_set():
            server.handle_request()

    Thread(target=_serve, daemon=True).start()

    print("[python-sdk] Opening browser for OAuth authentication...", flush=True)
    webbrowser.open(auth_url)

    if not callback_received.wait(timeout=_PKCE_CALLBACK_TIMEOUT):
        server.server_close()
        raise RuntimeError(
            f"[python-sdk] PKCE flow timed out after {_PKCE_CALLBACK_TIMEOUT}s. "
            "Ensure the browser completed sign-in and the redirect URI is "
            "registered in Databricks App connections."
        )

    server.server_close()

    if code_holder[0] is None:
        raise RuntimeError(
            "[python-sdk] No authorization code returned from browser callback."
        )

    # Token exchange
    token_body = {
        "grant_type": "authorization_code",
        "code": code_holder[0],
        "redirect_uri": redirect_uri,
        "client_id": client_id,
        "code_verifier": code_verifier,
    }
    if client_secret:
        token_body["client_secret"] = client_secret

    resp = requests.post(f"{host}/oidc/v1/token", data=token_body, timeout=30)
    resp.raise_for_status()
    return resp.json()["access_token"]


# ---------------------------------------------------------------------------
# Connector class
# ---------------------------------------------------------------------------

class DatabricksSdkConnector:
    """PWAF-compliant Databricks Python SDK connector for pkona/python-sdk.

    Authenticates to a Databricks workspace and provides Unity Catalog
    metadata operations without requiring a SQL warehouse.

    User-Agent is set at module load time via the ``useragent`` module
    (``pkona`` / ``pkona_python-sdk/1.0.0``) and is NOT user-configurable.

    Supported auth types (controlled by ``APP_AUTH_TYPE``):
        pat                  — Personal Access Token (dev/testing only)
        oauth_m2m            — OAuth M2M service principal client credentials
        u2m_token_env        — Pre-obtained OAuth access token
        u2m_custom_oauth_app — PKCE browser flow using a registered OAuth app
        u2m_external_browser — SDK external-browser (Databricks built-in app)

    Example::

        connector = DatabricksSdkConnector.from_env()
        print(connector.verify_connectivity())
        schemas = connector.list_schemas("main")
        for s in schemas:
            print(s.full_name)
    """

    def __init__(self, host: str, auth_type: str, **credentials) -> None:
        """Build a WorkspaceClient and authenticate to the workspace.

        Args:
            host: Workspace URL (https:// prefix is added if missing).
            auth_type: One of ``pat``, ``oauth_m2m``, ``u2m_token_env``,
                ``u2m_custom_oauth_app``, ``u2m_external_browser``.
            **credentials: Auth-type-specific keyword arguments:

                pat:
                    token (str): Personal access token.
                oauth_m2m:
                    client_id (str): Service principal UUID.
                    client_secret (str): Service principal OAuth secret.
                u2m_token_env:
                    access_token (str): Pre-obtained OAuth access token.
                u2m_custom_oauth_app:
                    u2m_client_id (str): Custom OAuth app client ID.
                    u2m_client_secret (str, optional): App secret for
                        confidential OAuth apps.
                    redirect_uri (str, optional): Registered redirect URI
                        (default: http://localhost:8080/callback).
                u2m_external_browser:
                    (no additional credentials required)

        Raises:
            ValueError: If ``auth_type`` is not recognised or required
                credential kwargs are missing.
            RuntimeError: If PKCE browser flow times out or fails.
        """
        self.host = _normalize_host(host)
        self.auth_type = auth_type
        self._client = self._build_client(**credentials)

    def _build_client(self, **credentials) -> WorkspaceClient:
        """Internal factory: create a WorkspaceClient for the current auth type.

        Telemetry was registered globally at module load; no product/version
        is passed per-client here.
        """
        host = self.host

        if self.auth_type == "pat":
            token = credentials.get("token", "")
            if not token:
                raise ValueError(
                    "auth_type=pat requires 'token' credential (DATABRICKS_TOKEN)."
                )
            return WorkspaceClient(host=host, token=token)

        if self.auth_type == "oauth_m2m":
            client_id = credentials.get("client_id", "")
            client_secret = credentials.get("client_secret", "")
            if not client_id or not client_secret:
                raise ValueError(
                    "auth_type=oauth_m2m requires 'client_id' and 'client_secret' "
                    "credentials (DATABRICKS_CLIENT_ID, DATABRICKS_CLIENT_SECRET)."
                )
            # auth_type="oauth-m2m" (hyphen) is CRITICAL.
            # Without it the SDK attempts default credential resolution and
            # raises "cannot configure default credentials".
            config = Config(
                host=host,
                client_id=client_id,
                client_secret=client_secret,
                auth_type="oauth-m2m",
            )
            return WorkspaceClient(config=config)

        if self.auth_type == "u2m_token_env":
            access_token = credentials.get("access_token", "")
            if not access_token:
                raise ValueError(
                    "auth_type=u2m_token_env requires 'access_token' credential "
                    "(DATABRICKS_ACCESS_TOKEN)."
                )
            return WorkspaceClient(host=host, token=access_token)

        if self.auth_type == "u2m_custom_oauth_app":
            u2m_client_id = credentials.get("u2m_client_id", "")
            if not u2m_client_id:
                raise ValueError(
                    "auth_type=u2m_custom_oauth_app requires 'u2m_client_id' credential "
                    "(DATABRICKS_U2M_CLIENT_ID). Do NOT use DATABRICKS_CLIENT_ID — "
                    "that is for M2M service principals, not OAuth apps."
                )
            u2m_client_secret = credentials.get("u2m_client_secret") or None
            redirect_uri = credentials.get("redirect_uri") or _DEFAULT_REDIRECT_URI

            access_token = _run_pkce_flow(
                host=host,
                client_id=u2m_client_id,
                redirect_uri=redirect_uri,
                client_secret=u2m_client_secret,
            )
            return WorkspaceClient(host=host, token=access_token)

        if self.auth_type == "u2m_external_browser":
            # Do NOT pass client_id — M2M service principal client_id is NOT
            # valid for the authorization code (browser) flow.
            # The SDK uses the Databricks built-in app ("databricks-cli").
            config = Config(host=host, auth_type="external-browser")
            return WorkspaceClient(config=config)

        raise ValueError(
            f"Unknown auth_type: {self.auth_type!r}. "
            "Valid values: pat, oauth_m2m, u2m_token_env, "
            "u2m_custom_oauth_app, u2m_external_browser."
        )

    # ------------------------------------------------------------------
    # Class-level factory
    # ------------------------------------------------------------------

    @classmethod
    def from_env(cls) -> "DatabricksSdkConnector":
        """Construct a connector by reading credentials from environment variables.

        Reads ``APP_AUTH_TYPE`` to select the authentication branch, then
        reads the appropriate credential variables for that branch.

        Required for all auth types:
            ``DATABRICKS_HOST``, ``APP_AUTH_TYPE``

        Auth-type-specific variables:
            pat                  : ``DATABRICKS_TOKEN``
            oauth_m2m            : ``DATABRICKS_CLIENT_ID``,
                                   ``DATABRICKS_CLIENT_SECRET``
            u2m_token_env        : ``DATABRICKS_ACCESS_TOKEN``
            u2m_custom_oauth_app : ``DATABRICKS_U2M_CLIENT_ID``,
                                   optionally ``DATABRICKS_U2M_CLIENT_SECRET``,
                                   ``DATABRICKS_REDIRECT_URI``
            u2m_external_browser : (none beyond DATABRICKS_HOST)

        Returns:
            Fully initialised :class:`DatabricksSdkConnector`.

        Raises:
            ValueError: If required environment variables are missing.
        """
        auth_type = os.environ.get("APP_AUTH_TYPE", "").strip()
        if not auth_type:
            raise ValueError(
                "APP_AUTH_TYPE environment variable is required. "
                "Valid values: pat, oauth_m2m, u2m_token_env, "
                "u2m_custom_oauth_app, u2m_external_browser."
            )

        host = os.environ.get("DATABRICKS_HOST", "").strip()
        if not host:
            raise ValueError("DATABRICKS_HOST environment variable is required.")

        creds = {}

        if auth_type == "pat":
            creds["token"] = os.environ.get("DATABRICKS_TOKEN", "").strip()

        elif auth_type == "oauth_m2m":
            creds["client_id"] = os.environ.get("DATABRICKS_CLIENT_ID", "").strip()
            creds["client_secret"] = os.environ.get("DATABRICKS_CLIENT_SECRET", "").strip()

        elif auth_type == "u2m_token_env":
            # Prefer DATABRICKS_ACCESS_TOKEN; DATABRICKS_TOKEN as fallback
            creds["access_token"] = (
                os.environ.get("DATABRICKS_ACCESS_TOKEN", "").strip()
                or os.environ.get("DATABRICKS_TOKEN", "").strip()
            )

        elif auth_type == "u2m_custom_oauth_app":
            creds["u2m_client_id"] = os.environ.get("DATABRICKS_U2M_CLIENT_ID", "").strip()
            creds["u2m_client_secret"] = (
                os.environ.get("DATABRICKS_U2M_CLIENT_SECRET", "").strip() or None
            )
            creds["redirect_uri"] = (
                os.environ.get("DATABRICKS_REDIRECT_URI", "").strip()
                or _DEFAULT_REDIRECT_URI
            )

        elif auth_type == "u2m_external_browser":
            pass  # SDK opens browser; no additional credentials needed

        else:
            raise ValueError(
                f"Unknown APP_AUTH_TYPE: {auth_type!r}. "
                "Valid values: pat, oauth_m2m, u2m_token_env, "
                "u2m_custom_oauth_app, u2m_external_browser."
            )

        return cls(host=host, auth_type=auth_type, **creds)

    # ------------------------------------------------------------------
    # Public operations
    # ------------------------------------------------------------------

    def verify_connectivity(self) -> str:
        """Verify the connection by resolving the currently authenticated identity.

        Calls ``current_user.me()`` — a lightweight identity check that
        requires no special UC privileges.

        Returns:
            Username string (e.g. ``"alice@example.com"`` for human users or
            the service principal application ID for M2M).

        Raises:
            Exception: On network or authentication failure.
        """
        me = self._client.current_user.me()
        return me.user_name or str(me.id)

    def list_schemas(self, catalog: str) -> list:
        """List all schemas visible to the current identity in the given catalog.

        Uses ``client.schemas.list`` — no SQL warehouse required.

        Args:
            catalog: UC catalog name (e.g. ``"main"``).

        Returns:
            List of ``databricks.sdk.service.catalog.SchemaInfo`` objects.
            Each item has ``.name``, ``.catalog_name``, ``.full_name``.

        Raises:
            PermissionDenied: Identity lacks ``USE CATALOG`` or ``SELECT``
                privilege on the catalog.
            NotFound: Catalog does not exist.
            ResourceDoesNotExist: Catalog has been deleted.
        """
        try:
            return list(self._client.schemas.list(catalog_name=catalog))
        except PermissionDenied as exc:
            raise PermissionDenied(
                f"Permission denied listing schemas in catalog '{catalog}'. "
                "Ensure the identity has USE CATALOG privilege."
            ) from exc
        except NotFound as exc:
            raise NotFound(
                f"Catalog '{catalog}' not found. Check the catalog name and workspace."
            ) from exc
        except ResourceDoesNotExist as exc:
            raise ResourceDoesNotExist(
                f"Catalog '{catalog}' does not exist or has been deleted."
            ) from exc

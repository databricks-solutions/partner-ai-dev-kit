"""
main.py — pkona/python-sdk connector entry point
=================================================

Reads configuration from environment variables, creates a
``DatabricksSdkConnector``, then executes two operations:

  1. Verify connectivity — resolves the authenticated identity via
     ``current_user.me()``.
  2. List schemas — calls ``client.schemas.list()`` on the configured catalog.

All output lines are prefixed with ``[python-sdk]``.
Exits with code 1 on any error.

Required environment variables
-------------------------------
APP_AUTH_TYPE      : One of: pat, oauth_m2m, u2m_token_env,
                     u2m_custom_oauth_app, u2m_external_browser
DATABRICKS_HOST    : Workspace URL, e.g. https://myws.azuredatabricks.net

Optional
--------
DATABRICKS_CATALOG : UC catalog to list schemas in (default: main)

Auth-type-specific credentials (set only the vars for the chosen auth type)
---------------------------------------------------------------------------
pat                  : DATABRICKS_TOKEN
oauth_m2m            : DATABRICKS_CLIENT_ID, DATABRICKS_CLIENT_SECRET
u2m_token_env        : DATABRICKS_ACCESS_TOKEN
u2m_custom_oauth_app : DATABRICKS_U2M_CLIENT_ID,
                       DATABRICKS_U2M_CLIENT_SECRET (optional),
                       DATABRICKS_REDIRECT_URI (optional)
u2m_external_browser : (none — SDK opens system browser)
"""

import os
import sys

from connector import DatabricksSdkConnector


def main() -> None:
    """Read env, connect to Databricks, run both operations, print results."""
    auth_type = os.environ.get("APP_AUTH_TYPE", "").strip()
    catalog = (os.environ.get("DATABRICKS_CATALOG", "main").strip()) or "main"

    if not auth_type:
        print(
            "[python-sdk] ERROR: APP_AUTH_TYPE is not set.",
            file=sys.stderr,
        )
        print(
            "[python-sdk] Valid values: pat, oauth_m2m, u2m_token_env, "
            "u2m_custom_oauth_app, u2m_external_browser",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"[python-sdk] Starting (APP_AUTH_TYPE={auth_type}, catalog={catalog})", flush=True)

    # --- Build connector ---
    try:
        connector = DatabricksSdkConnector.from_env()
    except ValueError as exc:
        print(f"[python-sdk] Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:  # noqa: BLE001
        print(f"[python-sdk] Unexpected error during connector init: {exc}", file=sys.stderr)
        sys.exit(1)

    # --- Operation 1: verify connectivity ---
    try:
        identity = connector.verify_connectivity()
        print(f"[python-sdk] Connected successfully as: {identity}", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"[python-sdk] Connectivity check failed: {exc}", file=sys.stderr)
        sys.exit(1)

    # --- Operation 2: list schemas ---
    print(f"[python-sdk] Listing schemas in catalog '{catalog}'...", flush=True)
    try:
        schemas = connector.list_schemas(catalog)
    except Exception as exc:  # noqa: BLE001
        print(
            f"[python-sdk] Error listing schemas in catalog '{catalog}': {exc}",
            file=sys.stderr,
        )
        sys.exit(1)

    if not schemas:
        print(f"[python-sdk] No schemas found in catalog '{catalog}'.")
        return

    print(f"[python-sdk] Found {len(schemas)} schema(s) in catalog '{catalog}':")
    for schema in schemas:
        print(f"[python-sdk]   {schema.full_name}")

    print("[python-sdk] All operations completed successfully.", flush=True)


if __name__ == "__main__":
    main()

"""
main.py — pkona/python-sql-connector entry point
=================================================

Reads configuration from environment variables, opens a connection to a
Databricks SQL warehouse using the selected auth type, then executes two
operations:

  1. Verify connectivity — SELECT current_user(), current_catalog()
  2. List schemas — SHOW SCHEMAS IN <catalog>

All output lines are prefixed with ``[python-sql-connector]``.
Exits with code 1 on any error.

Required environment variables
-------------------------------
APP_AUTH_TYPE           : pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app
DATABRICKS_HOST         : Workspace URL, e.g. https://myws.azuredatabricks.net
DATABRICKS_HTTP_PATH    : SQL warehouse path, e.g. /sql/1.0/warehouses/<id>

Optional
--------
DATABRICKS_CATALOG      : UC catalog (default: main)

Auth-type-specific credentials (set only the vars for the chosen auth type)
---------------------------------------------------------------------------
pat                  : DATABRICKS_TOKEN
oauth_m2m            : DATABRICKS_CLIENT_ID, DATABRICKS_CLIENT_SECRET
u2m_token_env        : DATABRICKS_ACCESS_TOKEN
u2m_custom_oauth_app : DATABRICKS_U2M_CLIENT_ID,
                       DATABRICKS_U2M_CLIENT_SECRET (optional),
                       DATABRICKS_REDIRECT_URI (optional)
"""

import os
import sys

from connector import DatabricksSqlConnector


def main() -> None:
    """Read env, connect to warehouse, run operations, print results."""
    auth_type = os.environ.get("APP_AUTH_TYPE", "").strip()
    http_path = os.environ.get("DATABRICKS_HTTP_PATH", "").strip()
    catalog = (os.environ.get("DATABRICKS_CATALOG", "main").strip()) or "main"

    if not auth_type:
        print(
            "[python-sql-connector] ERROR: APP_AUTH_TYPE is not set.",
            file=sys.stderr,
        )
        print(
            "[python-sql-connector] Valid values: pat, oauth_m2m, "
            "u2m_token_env, u2m_custom_oauth_app",
            file=sys.stderr,
        )
        sys.exit(1)

    if not http_path:
        print(
            "[python-sql-connector] ERROR: DATABRICKS_HTTP_PATH is not set.",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"[python-sql-connector] APP_AUTH_TYPE : {auth_type}")
    print(f"[python-sql-connector] HTTP path     : {http_path}")
    print(f"[python-sql-connector] Catalog       : {catalog}")
    print()

    # Build connector from environment
    try:
        connector = DatabricksSqlConnector.from_env()
    except ValueError as exc:
        print(f"[python-sql-connector] Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)

    try:
        connector.connect()
        print("[python-sql-connector] Connection established.", flush=True)
        print()

        # --- Operation 1: verify connectivity ---
        print("[python-sql-connector] Running: SELECT current_user(), current_catalog()")
        try:
            row = connector.verify_connectivity()
            print(f"[python-sql-connector] current_user()    = {row[0]}")
            print(f"[python-sql-connector] current_catalog() = {row[1]}")
        except RuntimeError as exc:
            print(f"[python-sql-connector] Connectivity check failed: {exc}", file=sys.stderr)
            sys.exit(1)

        print()

        # --- Operation 2: list schemas ---
        print(f"[python-sql-connector] Running: SHOW SCHEMAS IN {catalog}")
        try:
            schemas = connector.list_schemas()
        except RuntimeError as exc:
            print(f"[python-sql-connector] Error listing schemas: {exc}", file=sys.stderr)
            sys.exit(1)

        if schemas:
            print(f"[python-sql-connector] Schemas in catalog '{catalog}':")
            for row in schemas:
                schema_name = row[0] if row else str(row)
                print(f"[python-sql-connector]   - {schema_name}")
        else:
            print(f"[python-sql-connector] No schemas found in catalog '{catalog}'.")

        print()
        print("[python-sql-connector] All operations completed successfully.", flush=True)

    except Exception as exc:  # noqa: BLE001
        print(f"[python-sql-connector] UNEXPECTED ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        connector.close()
        print("[python-sql-connector] Connection closed.")


if __name__ == "__main__":
    main()

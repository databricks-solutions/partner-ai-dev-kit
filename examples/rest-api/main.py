"""
main.py — pkona_restapi/1.0.0 PWAF connector demo
==================================================

Reads APP_AUTH_TYPE and workspace coordinates from the environment, builds a
DatabricksRestConnector, then performs two operations:

  1. list_schemas       — GET /api/2.1/unity-catalog/schemas
                         (no warehouse required)
  2. verify_connectivity — GET /api/2.0/preview/scim/v2/Me
                          (no warehouse required)

If DATABRICKS_HTTP_PATH is set, a bonus SQL execution test is also run:
  3. execute_sql (SHOW SCHEMAS IN <catalog>) via Statement Execution API

All output lines are prefixed with [restapi] for easy log parsing.
Exit code 1 on any error.

Usage examples
--------------
  # PAT
  env -i PATH="$PATH" HOME="$HOME" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_TOKEN="dapi..." \\
    APP_AUTH_TYPE=pat \\
    python main.py

  # OAuth M2M
  env -i PATH="$PATH" HOME="$HOME" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_CLIENT_ID="<sp-uuid>" \\
    DATABRICKS_CLIENT_SECRET="<sp-secret>" \\
    APP_AUTH_TYPE=oauth_m2m \\
    python main.py

  # U2M token-env
  env -i PATH="$PATH" HOME="$HOME" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_ACCESS_TOKEN="eyJ..." \\
    APP_AUTH_TYPE=u2m_token_env \\
    python main.py

  # U2M custom OAuth app (opens browser)
  env -i PATH="$PATH" HOME="$HOME" DISPLAY="$DISPLAY" USER="$USER" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_U2M_CLIENT_ID="<oauth-app-client-id>" \\
    APP_AUTH_TYPE=u2m_custom_oauth_app \\
    python main.py
"""

import os
import sys

import requests

from connector import DatabricksRestConnector, warehouse_id_from_http_path

_PREFIX = "[restapi]"


def main() -> None:
    auth_type = os.environ.get("APP_AUTH_TYPE", "").strip()
    if not auth_type:
        print(f"{_PREFIX} ERROR: APP_AUTH_TYPE is not set.", file=sys.stderr)
        print(
            f"{_PREFIX} Valid values: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app",
            file=sys.stderr,
        )
        sys.exit(1)

    catalog = os.environ.get("DATABRICKS_CATALOG", "main").strip() or "main"
    http_path = os.environ.get("DATABRICKS_HTTP_PATH", "").strip()

    print(f"{_PREFIX} Starting (APP_AUTH_TYPE={auth_type})")
    print(f"{_PREFIX} User-Agent      : {DatabricksRestConnector.USER_AGENT}")
    print(f"{_PREFIX} Target catalog  : {catalog}")
    if http_path:
        print(f"{_PREFIX} HTTP path       : {http_path}")

    # ------------------------------------------------------------------
    # Build connector
    # ------------------------------------------------------------------
    try:
        connector = DatabricksRestConnector.from_env()
        print(f"{_PREFIX} Connector initialised successfully.")
    except (EnvironmentError, ValueError) as exc:
        print(f"{_PREFIX} ERROR — configuration: {exc}", file=sys.stderr)
        sys.exit(1)
    except requests.HTTPError as exc:
        print(f"{_PREFIX} ERROR — authentication failed: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"{_PREFIX} ERROR — unexpected init failure: {exc}", file=sys.stderr)
        sys.exit(1)

    # ------------------------------------------------------------------
    # Operation 1: list schemas (UC REST API — no warehouse)
    # ------------------------------------------------------------------
    print(f"\n{_PREFIX} --- Operation 1: List schemas in catalog '{catalog}' ---")
    print(f"{_PREFIX} GET /api/2.1/unity-catalog/schemas?catalog_name={catalog}")
    try:
        schemas = connector.list_schemas(catalog=catalog)
        if schemas:
            print(f"{_PREFIX} Found {len(schemas)} schema(s):")
            for s in schemas:
                name = s.get("name") or s.get("full_name", "<unknown>")
                print(f"{_PREFIX}   - {name}")
        else:
            print(f"{_PREFIX} No schemas returned for catalog '{catalog}'.")
    except requests.HTTPError as exc:
        print(f"{_PREFIX} ERROR — list_schemas: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"{_PREFIX} ERROR — list_schemas unexpected: {exc}", file=sys.stderr)
        sys.exit(1)

    # ------------------------------------------------------------------
    # Operation 2: verify connectivity (SCIM Me — no warehouse)
    # ------------------------------------------------------------------
    print(f"\n{_PREFIX} --- Operation 2: Verify connectivity (GET /api/2.0/preview/scim/v2/Me) ---")
    try:
        me = connector.verify_connectivity()
        print(f"{_PREFIX} Authenticated as: {me.get('userName', '<unknown>')}")
        print(f"{_PREFIX} User ID         : {me.get('id', '<unknown>')}")
    except requests.HTTPError as exc:
        print(f"{_PREFIX} ERROR — verify_connectivity: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"{_PREFIX} ERROR — verify_connectivity unexpected: {exc}", file=sys.stderr)
        sys.exit(1)

    # ------------------------------------------------------------------
    # Bonus: execute SQL (only if DATABRICKS_HTTP_PATH is set)
    # ------------------------------------------------------------------
    if not http_path:
        print(
            f"\n{_PREFIX} --- Bonus SQL execution: SKIPPED "
            "(set DATABRICKS_HTTP_PATH to enable) ---"
        )
        print(f"\n{_PREFIX} Done — all operations completed successfully.")
        return

    try:
        warehouse_id = warehouse_id_from_http_path(http_path)
    except ValueError as exc:
        print(f"\n{_PREFIX} ERROR — warehouse extraction: {exc}", file=sys.stderr)
        sys.exit(1)

    statement = f"SHOW SCHEMAS IN {catalog}"
    print(f"\n{_PREFIX} --- Bonus: Execute SQL via warehouse '{warehouse_id}' ---")
    print(f"{_PREFIX} Statement: {statement}")

    try:
        result = connector.execute_sql(
            statement=statement,
            warehouse_id=warehouse_id,
            catalog=catalog,
        )
    except requests.HTTPError as exc:
        print(f"{_PREFIX} ERROR — execute_sql: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"{_PREFIX} ERROR — execute_sql unexpected: {exc}", file=sys.stderr)
        sys.exit(1)

    state = result.get("status", {}).get("state", "UNKNOWN")
    stmt_id = result.get("statement_id", "<unknown>")
    print(f"{_PREFIX} Statement ID : {stmt_id}")
    print(f"{_PREFIX} State        : {state}")

    if state == "SUCCEEDED":
        rows = result.get("result", {}).get("data_array", [])
        if rows:
            print(f"{_PREFIX} SQL rows ({len(rows)}):")
            for row in rows:
                print(f"{_PREFIX}   {row[0] if row else '<empty>'}")
        else:
            print(f"{_PREFIX} SQL succeeded but returned no rows.")
    elif state in ("RUNNING", "PENDING"):
        print(
            f"{_PREFIX} Statement still {state} after 30s. "
            f"Poll GET /api/2.0/sql/statements/{stmt_id}"
        )
    else:
        error_info = result.get("status", {}).get("error", {})
        print(f"{_PREFIX} Statement ended with state '{state}': {error_info}")
        sys.exit(1)

    print(f"\n{_PREFIX} Done — all operations completed successfully.")


if __name__ == "__main__":
    main()

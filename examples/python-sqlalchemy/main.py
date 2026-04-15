"""
main.py — pkona_pyalch/1.0.0 PWAF connector demo
==================================================

Reads APP_AUTH_TYPE and workspace coordinates from the environment, builds a
DatabricksAlchemyConnector, then performs two operations:

  1. list_schemas       — SHOW SCHEMAS IN <catalog>
  2. verify_connectivity — SELECT current_user(), current_catalog(), current_database()

All output lines are prefixed with [pyalch] for easy log parsing.
Exit code 1 on any error.

Usage examples
--------------
  # PAT
  env -i PATH="$PATH" HOME="$HOME" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_HTTP_PATH="/sql/1.0/warehouses/<id>" \\
    DATABRICKS_TOKEN="dapi..." \\
    APP_AUTH_TYPE=pat \\
    python main.py

  # OAuth M2M
  env -i PATH="$PATH" HOME="$HOME" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_HTTP_PATH="/sql/1.0/warehouses/<id>" \\
    DATABRICKS_CLIENT_ID="<sp-uuid>" \\
    DATABRICKS_CLIENT_SECRET="<sp-secret>" \\
    APP_AUTH_TYPE=oauth_m2m \\
    python main.py

  # U2M token-env
  env -i PATH="$PATH" HOME="$HOME" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_HTTP_PATH="/sql/1.0/warehouses/<id>" \\
    DATABRICKS_ACCESS_TOKEN="eyJ..." \\
    APP_AUTH_TYPE=u2m_token_env \\
    python main.py

  # U2M custom OAuth app (opens browser)
  env -i PATH="$PATH" HOME="$HOME" DISPLAY="$DISPLAY" USER="$USER" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_HTTP_PATH="/sql/1.0/warehouses/<id>" \\
    DATABRICKS_U2M_CLIENT_ID="<oauth-app-client-id>" \\
    APP_AUTH_TYPE=u2m_custom_oauth_app \\
    python main.py
"""

import os
import sys

from connector import DatabricksAlchemyConnector

_PREFIX = "[pyalch]"


def main() -> None:
    auth_type = os.environ.get("APP_AUTH_TYPE", "").strip()
    catalog = os.environ.get("DATABRICKS_CATALOG", "main").strip() or "main"

    print(f"{_PREFIX} Starting (APP_AUTH_TYPE={auth_type or '<not set>'})")
    print(f"{_PREFIX} Target catalog: {catalog}")

    # ------------------------------------------------------------------
    # Build connector
    # ------------------------------------------------------------------
    try:
        connector = DatabricksAlchemyConnector.from_env()
        print(f"{_PREFIX} Connector initialised (User-Agent: {DatabricksAlchemyConnector.USER_AGENT})")
    except ValueError as exc:
        print(f"{_PREFIX} ERROR — configuration: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"{_PREFIX} ERROR — unexpected init failure: {exc}", file=sys.stderr)
        sys.exit(1)

    # ------------------------------------------------------------------
    # Operation 1: list schemas
    # ------------------------------------------------------------------
    print(f"\n{_PREFIX} --- Operation 1: SHOW SCHEMAS IN {catalog} ---")
    try:
        rows = connector.list_schemas(catalog=catalog)
        if rows:
            print(f"{_PREFIX} Schemas found ({len(rows)}):")
            for row in rows:
                # Row columns differ by Databricks version; print whole row safely
                print(f"{_PREFIX}   {tuple(row)}")
        else:
            print(f"{_PREFIX} No schemas returned for catalog '{catalog}'.")
    except Exception as exc:
        print(f"{_PREFIX} ERROR — list_schemas: {exc}", file=sys.stderr)
        connector.dispose()
        sys.exit(1)

    # ------------------------------------------------------------------
    # Operation 2: verify connectivity
    # ------------------------------------------------------------------
    print(f"\n{_PREFIX} --- Operation 2: Verify connectivity ---")
    try:
        info = connector.verify_connectivity()
        print(f"{_PREFIX} current_user     = {info['user']}")
        print(f"{_PREFIX} current_catalog  = {info['catalog']}")
        print(f"{_PREFIX} current_database = {info['database']}")
    except Exception as exc:
        print(f"{_PREFIX} ERROR — verify_connectivity: {exc}", file=sys.stderr)
        connector.dispose()
        sys.exit(1)

    connector.dispose()
    print(f"\n{_PREFIX} Done — all operations completed successfully.")


if __name__ == "__main__":
    main()

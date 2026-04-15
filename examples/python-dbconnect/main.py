"""
main.py — pkona_dbconnect/1.0.0 PWAF connector demo
====================================================

Reads APP_AUTH_TYPE and workspace coordinates from the environment, builds a
DatabricksConnectConnector, then performs two Spark SQL operations:

  1. list_schemas       — SHOW SCHEMAS IN <catalog>
  2. verify_connectivity — SELECT current_user(), current_catalog(), current_database()

All output lines are prefixed with [dbconnect] for easy log parsing.
The Spark session is always stopped in the finally block.
Exit code 1 on any error.

IMPORTANT: Run this script inside an isolated virtual environment.
  python -m venv .venv-dbconnect
  source .venv-dbconnect/bin/activate
  pip install -r requirements.txt

Usage examples
--------------
  # PAT
  env -i PATH="$PATH" HOME="$HOME" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_SERVERLESS_COMPUTE_ID=auto \\
    DATABRICKS_TOKEN="dapi..." \\
    APP_AUTH_TYPE=pat \\
    python main.py

  # OAuth M2M
  env -i PATH="$PATH" HOME="$HOME" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_SERVERLESS_COMPUTE_ID=auto \\
    DATABRICKS_CLIENT_ID="<sp-uuid>" \\
    DATABRICKS_CLIENT_SECRET="<sp-secret>" \\
    APP_AUTH_TYPE=oauth_m2m \\
    python main.py

  # U2M token-env
  env -i PATH="$PATH" HOME="$HOME" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_SERVERLESS_COMPUTE_ID=auto \\
    DATABRICKS_ACCESS_TOKEN="eyJ..." \\
    APP_AUTH_TYPE=u2m_token_env \\
    python main.py

  # U2M custom OAuth app (opens browser)
  env -i PATH="$PATH" HOME="$HOME" DISPLAY="$DISPLAY" USER="$USER" \\
    DATABRICKS_HOST="https://<workspace>.azuredatabricks.net" \\
    DATABRICKS_SERVERLESS_COMPUTE_ID=auto \\
    DATABRICKS_U2M_CLIENT_ID="<oauth-app-client-id>" \\
    APP_AUTH_TYPE=u2m_custom_oauth_app \\
    python main.py
"""

import os
import sys

from connector import DatabricksConnectConnector

_PREFIX = "[dbconnect]"


def main() -> None:
    auth_type = os.environ.get("APP_AUTH_TYPE", "").strip()
    catalog = os.environ.get("DATABRICKS_CATALOG", "main").strip() or "main"

    if not auth_type:
        print(
            f"{_PREFIX} ERROR: APP_AUTH_TYPE is not set.",
            file=sys.stderr,
        )
        print(
            f"{_PREFIX} Valid values: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app",
            file=sys.stderr,
        )
        sys.exit(1)

    # Log compute type for information
    serverless = os.environ.get("DATABRICKS_SERVERLESS_COMPUTE_ID", "").strip()
    cluster_id = os.environ.get("DATABRICKS_CLUSTER_ID", "").strip()
    if not serverless and not cluster_id:
        print(
            f"{_PREFIX} ERROR: No compute configured. "
            "Set DATABRICKS_SERVERLESS_COMPUTE_ID=auto or DATABRICKS_CLUSTER_ID.",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"{_PREFIX} Starting (APP_AUTH_TYPE={auth_type})")
    print(f"{_PREFIX} Target catalog : {catalog}")
    if serverless:
        print(f"{_PREFIX} Compute        : serverless ({serverless})")
    else:
        print(f"{_PREFIX} Compute        : classic cluster ({cluster_id})")

    # ------------------------------------------------------------------
    # Build connector
    # ------------------------------------------------------------------
    try:
        connector = DatabricksConnectConnector.from_env()
        print(f"{_PREFIX} Connector initialised (User-Agent: {DatabricksConnectConnector.USER_AGENT})")
    except ValueError as exc:
        print(f"{_PREFIX} ERROR — configuration: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"{_PREFIX} ERROR — unexpected init failure: {exc}", file=sys.stderr)
        sys.exit(1)

    spark = None
    try:
        print(f"{_PREFIX} Building Spark session ...")
        spark = connector.get_session()
        print(f"{_PREFIX} Spark session established.\n")

        # ------------------------------------------------------------------
        # Operation 1: list schemas
        # ------------------------------------------------------------------
        print(f"{_PREFIX} --- Operation 1: SHOW SCHEMAS IN {catalog} ---")
        df_schemas = DatabricksConnectConnector.list_schemas(spark, catalog=catalog)
        df_schemas.show(truncate=False)

        # ------------------------------------------------------------------
        # Operation 2: verify connectivity
        # ------------------------------------------------------------------
        print(f"{_PREFIX} --- Operation 2: Verify connectivity ---")
        df_info = DatabricksConnectConnector.verify_connectivity(spark)
        df_info.show(truncate=False)

        print(f"{_PREFIX} All operations completed successfully.")

    except Exception as exc:
        print(f"{_PREFIX} ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        if spark is not None:
            print(f"{_PREFIX} Stopping Spark session ...")
            spark.stop()
            print(f"{_PREFIX} Spark session stopped.")


if __name__ == "__main__":
    main()

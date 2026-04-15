package com.pkona.javajdbc;

import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.sql.SQLException;

/**
 * Entry point for the pkona/javajdbc PWAF connector demo.
 *
 * Reads connection parameters from environment variables, builds a
 * DatabricksConnector, then runs two SQL operations against the workspace:
 *
 *   Operation 1 – SHOW SCHEMAS IN <catalog>
 *       Lists all schemas in the specified Unity Catalog catalog.
 *
 *   Operation 2 – SELECT current_catalog(), current_database()
 *       Verifies connectivity and confirms the active catalog/database context.
 *
 * All output lines are prefixed with [javajdbc].
 * Credentials are NEVER printed.
 *
 * ─────────────────────────────────────────────────────────────────────────────
 * Build & run:
 *
 *   mvn package
 *   mvn exec:exec          ← uses exec:exec (forked JVM) — do NOT use exec:java
 *
 * Required env vars (all auth types):
 *   DATABRICKS_HOST         Workspace URL (e.g. https://myworkspace.azuredatabricks.net)
 *   DATABRICKS_HTTP_PATH    SQL warehouse HTTP path (e.g. /sql/1.0/warehouses/abc123)
 *   APP_AUTH_TYPE           One of: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app
 *
 * Auth-type-specific env vars:
 *   pat:                  DATABRICKS_TOKEN
 *   oauth_m2m:            DATABRICKS_CLIENT_ID    (M2M service principal UUID)
 *                         DATABRICKS_CLIENT_SECRET
 *   u2m_token_env:        DATABRICKS_ACCESS_TOKEN
 *   u2m_custom_oauth_app: DATABRICKS_U2M_CLIENT_ID    (custom OAuth app — NOT the M2M client ID!)
 *                         DATABRICKS_U2M_CLIENT_SECRET (optional but recommended)
 *                         DATABRICKS_REDIRECT_URI      (optional; default http://localhost:8080/callback)
 *
 * Optional:
 *   DATABRICKS_CATALOG      Catalog for SHOW SCHEMAS (default: main)
 * ─────────────────────────────────────────────────────────────────────────────
 */
public class Main {

    private static final String LOG = "[javajdbc]";

    public static void main(String[] args) {

        // ─────────────────────────────────────────────────────────────────────
        // 1. Read common environment variables (required for every auth type)
        // ─────────────────────────────────────────────────────────────────────
        String host     = requireEnv("DATABRICKS_HOST");
        String httpPath = requireEnv("DATABRICKS_HTTP_PATH");
        String authType = requireEnv("APP_AUTH_TYPE");

        String catalog = System.getenv("DATABRICKS_CATALOG");
        if (catalog == null || catalog.isBlank()) {
            catalog = "main";
        }

        // ─────────────────────────────────────────────────────────────────────
        // 2. Read auth-type-specific credentials from environment
        // ─────────────────────────────────────────────────────────────────────

        // PAT
        String patToken = System.getenv("DATABRICKS_TOKEN");

        // OAuth M2M — DATABRICKS_CLIENT_ID is the service principal UUID, NOT the custom OAuth app ID
        String m2mClientId     = System.getenv("DATABRICKS_CLIENT_ID");
        String m2mClientSecret = System.getenv("DATABRICKS_CLIENT_SECRET");

        // U2M token-env — pre-obtained access token
        String u2mAccessToken = System.getenv("DATABRICKS_ACCESS_TOKEN");

        // U2M custom OAuth app — DATABRICKS_U2M_CLIENT_ID is distinct from DATABRICKS_CLIENT_ID
        // Using the M2M client ID here causes: "OAuth application not available"
        String u2mClientId     = System.getenv("DATABRICKS_U2M_CLIENT_ID");
        String u2mClientSecret = System.getenv("DATABRICKS_U2M_CLIENT_SECRET");
        String u2mRedirectUri  = System.getenv("DATABRICKS_REDIRECT_URI");

        // ─────────────────────────────────────────────────────────────────────
        // 3. Validate required credentials for the selected auth type (fail fast)
        // ─────────────────────────────────────────────────────────────────────
        switch (authType.toLowerCase()) {
            case "pat":
                requireVar("DATABRICKS_TOKEN", patToken);
                break;
            case "oauth_m2m":
                requireVar("DATABRICKS_CLIENT_ID",     m2mClientId);
                requireVar("DATABRICKS_CLIENT_SECRET", m2mClientSecret);
                break;
            case "u2m_token_env":
                requireVar("DATABRICKS_ACCESS_TOKEN", u2mAccessToken);
                break;
            case "u2m_custom_oauth_app":
                requireVar("DATABRICKS_U2M_CLIENT_ID", u2mClientId);
                // u2mClientSecret and u2mRedirectUri are optional
                break;
            default:
                System.err.println(LOG + " ERROR: Unknown APP_AUTH_TYPE: " + authType);
                System.err.println(LOG + " Supported: pat, oauth_m2m, u2m_token_env, u2m_custom_oauth_app");
                System.exit(1);
        }

        // ─────────────────────────────────────────────────────────────────────
        // 4. Build ConnectorConfig (one config = one auth type)
        // ─────────────────────────────────────────────────────────────────────
        DatabricksConnector.ConnectorConfig cfg = new DatabricksConnector.ConnectorConfig(
                host,
                httpPath,
                catalog,
                authType,
                patToken,
                m2mClientId,
                m2mClientSecret,
                u2mAccessToken,
                u2mClientId,
                u2mClientSecret,
                u2mRedirectUri
        );

        // ─────────────────────────────────────────────────────────────────────
        // 5. Connect and run both operations
        // ─────────────────────────────────────────────────────────────────────
        DatabricksConnector connector = new DatabricksConnector(cfg);

        System.out.println(LOG + " ============================================================");
        System.out.println(LOG + " pkona_javajdbc/1.0.0 — PWAF Databricks JDBC Connector Demo");
        System.out.println(LOG + " ============================================================");
        System.out.println(LOG + " Host:      " + host);
        System.out.println(LOG + " HTTP Path: " + httpPath);
        System.out.println(LOG + " Auth Type: " + authType);
        System.out.println(LOG + " Catalog:   " + catalog);
        System.out.println(LOG + " Connecting...");

        try {
            connector.connect();
            System.out.println(LOG + " Connection established successfully.");

            // ── Operation 1: SHOW SCHEMAS IN <catalog> ───────────────────────
            System.out.println(LOG + "");
            System.out.println(LOG + " ── Operation 1: SHOW SCHEMAS IN " + catalog + " ──");
            runShowSchemas(connector, catalog);

            // ── Operation 2: SELECT current_catalog(), current_database() ────
            System.out.println(LOG + "");
            System.out.println(LOG + " ── Operation 2: SELECT current_catalog(), current_database() ──");
            runCurrentContext(connector);

            System.out.println(LOG + "");
            System.out.println(LOG + " All operations completed successfully.");

        } catch (ClassNotFoundException ex) {
            System.err.println(LOG + " ERROR: JDBC driver class not found: " + ex.getMessage());
            System.err.println(LOG + " Ensure com.databricks:databricks-jdbc:3.1.1 is in pom.xml dependencies.");
            System.exit(2);
        } catch (SQLException ex) {
            System.err.println(LOG + " ERROR: SQL error (SQLState=" + ex.getSQLState() + "): " + ex.getMessage());
            System.exit(3);
        } finally {
            connector.close();
            System.out.println(LOG + " Connection closed.");
        }
    }

    // =========================================================================
    // Operation 1 — SHOW SCHEMAS IN <catalog>
    // =========================================================================

    private static void runShowSchemas(DatabricksConnector connector, String catalog)
            throws SQLException {
        String sql = "SHOW SCHEMAS IN " + catalog;
        System.out.println(LOG + " SQL: " + sql);

        try (ResultSet rs = connector.executeQuery(sql)) {
            ResultSetMetaData meta = rs.getMetaData();
            int colCount = meta.getColumnCount();

            // Print column header
            StringBuilder header = new StringBuilder(LOG + " |");
            for (int c = 1; c <= colCount; c++) {
                header.append(" ").append(padRight(meta.getColumnName(c), 30)).append(" |");
            }
            System.out.println(header);
            System.out.println(LOG + " " + "-".repeat(header.length() - LOG.length() - 1));

            // Print rows
            int rowCount = 0;
            while (rs.next()) {
                StringBuilder row = new StringBuilder(LOG + " |");
                for (int c = 1; c <= colCount; c++) {
                    String val = rs.getString(c);
                    row.append(" ").append(padRight(val != null ? val : "NULL", 30)).append(" |");
                }
                System.out.println(row);
                rowCount++;
            }
            System.out.println(LOG + " Total schemas listed: " + rowCount);
        }
    }

    // =========================================================================
    // Operation 2 — SELECT current_catalog(), current_database()
    // =========================================================================

    private static void runCurrentContext(DatabricksConnector connector) throws SQLException {
        String sql = "SELECT current_catalog(), current_database()";
        System.out.println(LOG + " SQL: " + sql);

        try (ResultSet rs = connector.executeQuery(sql)) {
            if (rs.next()) {
                System.out.println(LOG + " current_catalog()  = " + rs.getString(1));
                System.out.println(LOG + " current_database() = " + rs.getString(2));
            }
        }
    }

    // =========================================================================
    // Helpers
    // =========================================================================

    /** Reads a required environment variable; exits with error if missing/blank. */
    private static String requireEnv(String name) {
        String value = System.getenv(name);
        if (value == null || value.isBlank()) {
            System.err.println(LOG + " ERROR: Required environment variable not set: " + name);
            System.exit(1);
        }
        return value;
    }

    /** Validates a required credential variable for the chosen auth type; exits on failure. */
    private static void requireVar(String name, String value) {
        if (value == null || value.isBlank()) {
            System.err.println(LOG + " ERROR: Required env var for selected APP_AUTH_TYPE not set: " + name);
            System.exit(1);
        }
    }

    /** Right-pads a string with spaces to the given width (truncates if longer). */
    private static String padRight(String s, int width) {
        if (s == null) s = "";
        if (s.length() >= width) return s.substring(0, width);
        return s + " ".repeat(width - s.length());
    }
}

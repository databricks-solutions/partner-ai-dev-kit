package com.pkona.javasdk;

// Main.java — entry point for the pkona/javasdk PWAF connector example
//
// Reads configuration from environment variables, builds a ConnectorSettings
// object, then exercises two Unity Catalog operations:
//   1. List schemas in the catalog
//   2. List tables in the first schema
//
// Run with (exec:exec respects <jvmArgs> in pom.xml, exec:java does not):
//   mvn exec:exec
//
// Or with explicit main class:
//   mvn exec:java -Dexec.mainClass=com.pkona.javasdk.Main
//
// Auth type selection via APP_AUTH_TYPE (NOT DATABRICKS_AUTH_TYPE — the SDK reads
// that internally and conflicts arise if both are set):
//   APP_AUTH_TYPE=pat              → DATABRICKS_HOST + DATABRICKS_TOKEN
//   APP_AUTH_TYPE=oauth_m2m        → DATABRICKS_HOST + DATABRICKS_CLIENT_ID + DATABRICKS_CLIENT_SECRET
//   APP_AUTH_TYPE=u2m_token_env    → DATABRICKS_HOST + DATABRICKS_ACCESS_TOKEN
//   APP_AUTH_TYPE=u2m_custom_oauth_app → DATABRICKS_HOST + DATABRICKS_U2M_CLIENT_ID [+ DATABRICKS_U2M_CLIENT_SECRET]

import com.databricks.sdk.core.DatabricksException;

import java.util.List;

/**
 * Entry point for the pkona/javasdk Databricks connector demo.
 */
public class Main {

    public static void main(String[] args) {
        log("pkona/javasdk Databricks Connector — starting");

        // ---- Read APP_AUTH_TYPE ----
        // Use APP_AUTH_TYPE, not DATABRICKS_AUTH_TYPE. The Databricks SDK reads
        // DATABRICKS_AUTH_TYPE internally; setting it from application code conflicts.
        String authType = System.getenv("APP_AUTH_TYPE");
        if (authType == null || authType.isBlank()) {
            authType = "oauth_m2m"; // default: production-recommended
        }

        // ---- Read workspace URL ----
        String host = System.getenv("DATABRICKS_HOST");
        if (host == null || host.isBlank()) {
            err("ERROR: DATABRICKS_HOST is required.");
            err("       Set it to your workspace URL, e.g.:");
            err("         export DATABRICKS_HOST=https://myworkspace.azuredatabricks.net");
            System.exit(1);
        }

        String catalogName = System.getenv("DATABRICKS_CATALOG");
        if (catalogName == null || catalogName.isBlank()) {
            catalogName = "main";
        }

        log("auth_type = " + authType);
        log("host      = " + host);
        log("catalog   = " + catalogName);

        // ---- Build ConnectorSettings ----
        DatabricksConnector.ConnectorSettings settings = new DatabricksConnector.ConnectorSettings();
        settings.host        = host;
        settings.catalogName = catalogName;
        settings.authType    = authType;

        switch (authType.toLowerCase()) {
            case "pat":
                settings.patToken = System.getenv("DATABRICKS_TOKEN");
                if (settings.patToken == null || settings.patToken.isBlank()) {
                    err("ERROR: APP_AUTH_TYPE=pat requires DATABRICKS_TOKEN.");
                    System.exit(1);
                }
                break;

            case "oauth_m2m":
                settings.m2mClientId     = System.getenv("DATABRICKS_CLIENT_ID");
                settings.m2mClientSecret = System.getenv("DATABRICKS_CLIENT_SECRET");
                if (settings.m2mClientId == null || settings.m2mClientId.isBlank()) {
                    err("ERROR: APP_AUTH_TYPE=oauth_m2m requires DATABRICKS_CLIENT_ID.");
                    System.exit(1);
                }
                if (settings.m2mClientSecret == null || settings.m2mClientSecret.isBlank()) {
                    err("ERROR: APP_AUTH_TYPE=oauth_m2m requires DATABRICKS_CLIENT_SECRET.");
                    System.exit(1);
                }
                break;

            case "u2m_token_env":
                settings.preObtainedToken = System.getenv("DATABRICKS_ACCESS_TOKEN");
                if (settings.preObtainedToken == null || settings.preObtainedToken.isBlank()) {
                    err("ERROR: APP_AUTH_TYPE=u2m_token_env requires DATABRICKS_ACCESS_TOKEN.");
                    System.exit(1);
                }
                break;

            case "u2m_custom_oauth_app":
                settings.u2mClientId     = System.getenv("DATABRICKS_U2M_CLIENT_ID");
                settings.u2mClientSecret = System.getenv("DATABRICKS_U2M_CLIENT_SECRET");
                settings.redirectUri     = System.getenv("DATABRICKS_REDIRECT_URI");
                if (settings.u2mClientId == null || settings.u2mClientId.isBlank()) {
                    err("ERROR: APP_AUTH_TYPE=u2m_custom_oauth_app requires DATABRICKS_U2M_CLIENT_ID.");
                    err("       Use the custom OAuth app client_id from Account Console → App connections.");
                    err("       It is NOT the M2M service principal client_id (DATABRICKS_CLIENT_ID).");
                    System.exit(1);
                }
                if (settings.u2mClientSecret == null || settings.u2mClientSecret.isBlank()) {
                    // Java SDK 0.54.0 requires client secret for external-browser auth.
                    // Without it: "cannot configure default credentials"
                    log("WARNING: DATABRICKS_U2M_CLIENT_SECRET not set.");
                    log("         Java SDK v0.54.0 may fail without it.");
                }
                break;

            default:
                err("ERROR: Unrecognised APP_AUTH_TYPE='" + authType + "'.");
                err("       Supported: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app");
                System.exit(1);
        }

        // ---- Run connector ----
        try (DatabricksConnector connector = new DatabricksConnector(settings)) {
            log("Connecting...");
            connector.connect();
            log("Connected successfully.");

            // ---- Operation 1: List schemas ----
            System.out.println();
            log("=== Operation 1: List schemas in catalog '" + settings.catalogName + "' ===");
            List<String> schemas = connector.listSchemas();
            if (schemas.isEmpty()) {
                log("  (no schemas found — check catalog access)");
            } else {
                log("  Found " + schemas.size() + " schema(s):");
                for (String schema : schemas) {
                    log("    - " + schema);
                }
            }

            // ---- Operation 2: List tables in first schema ----
            System.out.println();
            if (schemas.isEmpty()) {
                log("=== Operation 2: Skipped (no schemas available) ===");
            } else {
                String firstSchema = schemas.get(0);
                log("=== Operation 2: List tables in schema '" + firstSchema + "' ===");
                List<String> tables = connector.listTables(firstSchema);
                if (tables.isEmpty()) {
                    log("  (no tables found — check schema access)");
                } else {
                    log("  Found " + tables.size() + " table(s):");
                    for (String table : tables) {
                        log("    - " + table);
                    }
                }
            }

            System.out.println();
            log("Done.");

        } catch (DatabricksException e) {
            String msg = e.getMessage() != null ? e.getMessage() : "";
            err("Databricks API error: " + msg);
            if (msg.contains("401") || msg.contains("Unauthorized")) {
                err("  → Authentication failed. Check credentials for APP_AUTH_TYPE=" + authType);
            } else if (msg.contains("403") || msg.contains("PERMISSION_DENIED") || msg.contains("Forbidden")) {
                err("  → Authorization failed. Verify the principal has Unity Catalog privileges.");
            } else if (msg.contains("cannot configure default credentials")) {
                err("  → Auth config incomplete. Verify required env vars for APP_AUTH_TYPE=" + authType);
                if ("u2m_custom_oauth_app".equalsIgnoreCase(authType)) {
                    err("  → For u2m_custom_oauth_app: DATABRICKS_U2M_CLIENT_SECRET is required by Java SDK v0.54.0.");
                }
            } else if (msg.contains("more than one authorization method")) {
                err("  → Multiple auth env vars set. Use env -i to run with only the vars for one auth type.");
            }
            System.exit(2);

        } catch (IllegalArgumentException e) {
            err("Configuration error: " + e.getMessage());
            System.exit(1);

        } catch (Exception e) {
            String msg = e.getMessage() != null ? e.getMessage() : e.getClass().getName();
            err("Unexpected error: " + msg);
            if (msg.contains("cannot configure default credentials")) {
                err("  → Auth config incomplete. Verify required env vars for APP_AUTH_TYPE=" + authType);
            } else if (msg.contains("UnknownHostException") || msg.contains("resolve host")) {
                err("  → Cannot resolve host. Verify DATABRICKS_HOST and network connectivity.");
            }
            e.printStackTrace(System.err);
            System.exit(2);
        }
    }

    // ---- Logging helpers ----

    private static void log(String message) {
        System.out.println("[pkona_javasdk] " + message);
    }

    private static void err(String message) {
        System.err.println("[pkona_javasdk] " + message);
    }
}

package com.pkona.javasdk;

// DatabricksConnector.java — PWAF-compliant Databricks connector (Java SDK)
//
// Supports four authentication types selected via APP_AUTH_TYPE:
//   pat                 — Personal Access Token (testing only)
//   oauth_m2m           — OAuth M2M / client credentials (production recommended)
//   u2m_token_env       — Pre-obtained OAuth access token from environment
//   u2m_custom_oauth_app — External-browser with custom OAuth app
//
// PWAF telemetry (required):
//   UserAgent.withProduct("pkona_javasdk", "1.0.0") and
//   UserAgent.withPartner("pkona") MUST be called BEFORE WorkspaceClient instantiation.
//   These are static/global JVM-wide registrations — call once per process.
//
// SDK notes (v0.54.0):
//   - WorkspaceClient does NOT implement Closeable; do NOT call .close() on it.
//   - For u2m_custom_oauth_app: setScopes() is required (prevents NPE in TokenCacheUtils)
//     and config.resolve() must be called before WorkspaceClient (prevents NPE in Consent).
//   - Use DATABRICKS_U2M_CLIENT_ID for U2M (NOT DATABRICKS_CLIENT_ID, which is M2M only).
//
// ISV: pkona  |  User-Agent: pkona_javasdk/1.0.0

import com.databricks.sdk.WorkspaceClient;
import com.databricks.sdk.core.DatabricksConfig;
import com.databricks.sdk.core.DatabricksException;
import com.databricks.sdk.core.UserAgent;
import com.databricks.sdk.service.catalog.ListSchemasRequest;
import com.databricks.sdk.service.catalog.ListTablesRequest;
import com.databricks.sdk.service.catalog.SchemaInfo;
import com.databricks.sdk.service.catalog.TableInfo;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * PWAF-compliant Databricks connector backed by the Databricks SDK for Java.
 *
 * <p>Lifecycle:
 * <ol>
 *   <li>Construct with a {@link ConnectorSettings} object.</li>
 *   <li>Call {@link #connect()} — registers User-Agent and creates the WorkspaceClient.</li>
 *   <li>Call {@link #listSchemas()} / {@link #listTables(String)} as needed.</li>
 *   <li>Call {@link #close()} when done (nulls the client reference; SDK 0.54 has no explicit close).</li>
 * </ol>
 */
public class DatabricksConnector implements AutoCloseable {

    // -------------------------------------------------------------------------
    // Inner settings class
    // -------------------------------------------------------------------------

    /**
     * All configuration fields for one connector instance.
     * One instance = one auth type. Do not set fields from multiple auth types.
     */
    public static class ConnectorSettings {
        /** Workspace URL, e.g. {@code https://myworkspace.cloud.databricks.com} */
        public String host;

        /** Unity Catalog name. Defaults to {@code "main"} when null or blank. */
        public String catalogName;

        /**
         * Authentication method. One of:
         * {@code pat} | {@code oauth_m2m} | {@code u2m_token_env} | {@code u2m_custom_oauth_app}
         */
        public String authType;

        // --- PAT ---
        /** Personal access token ({@code DATABRICKS_TOKEN}). Used when authType=pat. */
        public String patToken;

        // --- OAuth M2M ---
        /**
         * Service principal UUID ({@code DATABRICKS_CLIENT_ID}).
         * Used when authType=oauth_m2m. NOT used for U2M.
         */
        public String m2mClientId;

        /** Service principal OAuth secret ({@code DATABRICKS_CLIENT_SECRET}). */
        public String m2mClientSecret;

        // --- U2M Custom OAuth App ---
        /**
         * Custom OAuth app client ID from Account Console → App connections
         * ({@code DATABRICKS_U2M_CLIENT_ID}).
         * Used when authType=u2m_custom_oauth_app. NOT the M2M service principal client_id.
         */
        public String u2mClientId;

        /**
         * Custom OAuth app client secret ({@code DATABRICKS_U2M_CLIENT_SECRET}).
         * Required by Java SDK v0.54.0 for external-browser auth to work.
         */
        public String u2mClientSecret;

        /**
         * Optional redirect URI for the custom OAuth app ({@code DATABRICKS_REDIRECT_URI}).
         * Must exactly match the URI registered in App connections.
         */
        public String redirectUri;

        // --- U2M Token-Env ---
        /**
         * Pre-obtained OAuth access token ({@code DATABRICKS_ACCESS_TOKEN}).
         * Used when authType=u2m_token_env.
         */
        public String preObtainedToken;
    }

    // -------------------------------------------------------------------------
    // Fields
    // -------------------------------------------------------------------------

    private final ConnectorSettings settings;
    private WorkspaceClient workspaceClient;

    // -------------------------------------------------------------------------
    // Constructor
    // -------------------------------------------------------------------------

    /**
     * Creates a DatabricksConnector. Call {@link #connect()} before any operations.
     *
     * @param settings connector settings (must not be null)
     * @throws IllegalArgumentException if settings is null
     */
    public DatabricksConnector(ConnectorSettings settings) {
        if (settings == null) {
            throw new IllegalArgumentException("ConnectorSettings must not be null");
        }
        this.settings = settings;
    }

    // -------------------------------------------------------------------------
    // connect()
    // -------------------------------------------------------------------------

    /**
     * Registers PWAF User-Agent telemetry and creates the WorkspaceClient.
     *
     * <p>PWAF requirement: {@code UserAgent.withProduct()} and
     * {@code UserAgent.withPartner()} MUST be called before {@code WorkspaceClient}
     * instantiation. They are static/JVM-global registrations.
     *
     * @throws IllegalArgumentException if required settings fields are missing or invalid
     * @throws DatabricksException on SDK-level authentication or configuration errors
     */
    public void connect() {
        // PWAF telemetry — register BEFORE creating WorkspaceClient
        UserAgent.withProduct("pkona_javasdk", "1.0.0");
        UserAgent.withPartner("pkona");

        String host = normaliseHost(settings.host);
        DatabricksConfig dbConfig = new DatabricksConfig().setHost(host);

        String auth = (settings.authType != null) ? settings.authType.trim().toLowerCase() : "oauth_m2m";

        switch (auth) {
            case "pat":
                // PAT: token used as Bearer credential.
                // No auto-refresh; suitable for testing and short-lived scripts.
                if (isBlank(settings.patToken)) {
                    throw new IllegalArgumentException(
                            "authType=pat requires patToken (env: DATABRICKS_TOKEN)");
                }
                dbConfig.setToken(settings.patToken);
                break;

            case "oauth_m2m":
                // OAuth M2M: service principal client credentials.
                // The SDK fetches and automatically refreshes the token.
                if (isBlank(settings.m2mClientId)) {
                    throw new IllegalArgumentException(
                            "authType=oauth_m2m requires m2mClientId (env: DATABRICKS_CLIENT_ID)");
                }
                if (isBlank(settings.m2mClientSecret)) {
                    throw new IllegalArgumentException(
                            "authType=oauth_m2m requires m2mClientSecret (env: DATABRICKS_CLIENT_SECRET)");
                }
                dbConfig.setClientId(settings.m2mClientId)
                        .setClientSecret(settings.m2mClientSecret);
                break;

            case "u2m_token_env":
                // U2M Token-Env: pass a pre-obtained access token directly.
                // The token was acquired outside this connector (CLI login, server-side flow, etc.).
                if (isBlank(settings.preObtainedToken)) {
                    throw new IllegalArgumentException(
                            "authType=u2m_token_env requires preObtainedToken (env: DATABRICKS_ACCESS_TOKEN)");
                }
                dbConfig.setToken(settings.preObtainedToken);
                break;

            case "u2m_custom_oauth_app":
                // U2M Custom OAuth App: external-browser flow with a custom OAuth app.
                // CRITICAL: u2mClientId comes from Account Console → App connections —
                //           it is NOT the M2M service principal client_id.
                if (isBlank(settings.u2mClientId)) {
                    throw new IllegalArgumentException(
                            "authType=u2m_custom_oauth_app requires u2mClientId "
                            + "(env: DATABRICKS_U2M_CLIENT_ID). "
                            + "Use the custom OAuth app client_id from Account Console → App connections, "
                            + "NOT the M2M service principal client_id (DATABRICKS_CLIENT_ID).");
                }
                dbConfig.setAuthType("external-browser")
                        .setClientId(settings.u2mClientId)
                        // setScopes() is required — Java SDK 0.54.0 throws NPE in
                        // TokenCacheUtils.saveToken() when scopes is null
                        .setScopes(Arrays.asList("all-apis"));

                if (!isBlank(settings.u2mClientSecret)) {
                    // Java SDK v0.54.0 requires client secret for external-browser auth.
                    // Without it you get: "cannot configure default credentials"
                    dbConfig.setClientSecret(settings.u2mClientSecret);
                }
                if (!isBlank(settings.redirectUri)) {
                    dbConfig.setOAuthRedirectUrl(settings.redirectUri);
                }

                // config.resolve() is required for external-browser auth:
                // it initialises the HTTP client used by the Consent flow.
                // Without it you get NPE at com.databricks.sdk.oauth.Consent.<init>
                dbConfig.resolve();
                break;

            default:
                throw new IllegalArgumentException(
                        "Unknown authType: '" + auth + "'. "
                        + "Supported values: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app");
        }

        // WorkspaceClient does NOT implement Closeable in SDK 0.54.0.
        // Do not call workspaceClient.close() — it does not exist.
        this.workspaceClient = new WorkspaceClient(dbConfig);
    }

    // -------------------------------------------------------------------------
    // Operations
    // -------------------------------------------------------------------------

    /**
     * Lists all schema names in the configured Unity Catalog.
     *
     * @return list of schema names (e.g. {@code "default"}, {@code "information_schema"})
     * @throws IllegalStateException if {@link #connect()} has not been called
     * @throws DatabricksException on API errors (auth failure, permission denied, etc.)
     */
    public List<String> listSchemas() {
        requireConnected("listSchemas");
        String catalog = resolveCatalog();
        List<String> names = new ArrayList<>();
        Iterable<SchemaInfo> page = workspaceClient.schemas()
                .list(new ListSchemasRequest().setCatalogName(catalog));
        if (page != null) {
            for (SchemaInfo schema : page) {
                if (schema.getName() != null) {
                    names.add(schema.getName());
                }
            }
        }
        return names;
    }

    /**
     * Lists all table names in the given schema within the configured catalog.
     *
     * @param schemaName unqualified schema name, e.g. {@code "default"}
     * @return list of table names (unqualified)
     * @throws IllegalArgumentException if schemaName is blank
     * @throws IllegalStateException if {@link #connect()} has not been called
     * @throws DatabricksException on API errors
     */
    public List<String> listTables(String schemaName) {
        requireConnected("listTables");
        if (isBlank(schemaName)) {
            throw new IllegalArgumentException("schemaName must not be blank");
        }
        String catalog = resolveCatalog();
        List<String> names = new ArrayList<>();
        Iterable<TableInfo> page = workspaceClient.tables()
                .list(new ListTablesRequest()
                        .setCatalogName(catalog)
                        .setSchemaName(schemaName));
        if (page != null) {
            for (TableInfo tbl : page) {
                if (tbl.getName() != null) {
                    names.add(tbl.getName());
                }
            }
        }
        return names;
    }

    // -------------------------------------------------------------------------
    // AutoCloseable
    // -------------------------------------------------------------------------

    /**
     * Releases the WorkspaceClient reference.
     *
     * <p>SDK 0.54.0: {@code WorkspaceClient} does NOT implement {@code Closeable}.
     * Calling {@code workspaceClient.close()} causes a compile error.
     * Null assignment is sufficient — the JVM GC handles cleanup.
     */
    @Override
    public void close() {
        workspaceClient = null;
    }

    // -------------------------------------------------------------------------
    // Helpers
    // -------------------------------------------------------------------------

    private void requireConnected(String operation) {
        if (workspaceClient == null) {
            throw new IllegalStateException(
                    "WorkspaceClient is null — call connect() before " + operation + "()");
        }
    }

    private String resolveCatalog() {
        return (!isBlank(settings.catalogName)) ? settings.catalogName : "main";
    }

    /**
     * Ensures the host starts with {@code https://}.
     * The SDK accepts bare hostnames, but being explicit avoids ambiguity.
     */
    private static String normaliseHost(String host) {
        if (isBlank(host)) {
            throw new IllegalArgumentException(
                    "host is required (env: DATABRICKS_HOST). "
                    + "Example: https://myworkspace.azuredatabricks.net");
        }
        if (!host.startsWith("https://") && !host.startsWith("http://")) {
            return "https://" + host;
        }
        return host;
    }

    private static boolean isBlank(String s) {
        return s == null || s.isBlank();
    }
}

package com.pkona.javajdbc;

import com.databricks.sdk.core.DatabricksConfig;
import com.databricks.sdk.core.UserAgent;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.Arrays;
import java.util.Map;

/**
 * PWAF-compliant Databricks JDBC connector — ISV: pkona, product: javajdbc.
 *
 * Supports four authentication modes selected via APP_AUTH_TYPE:
 *   pat                  – Personal Access Token (AuthMech=3)
 *   oauth_m2m            – OAuth M2M client credentials (Auth_Flow=1); recommended for production
 *   u2m_token_env        – U2M with pre-obtained OAuth token (Auth_Flow=0)
 *   u2m_custom_oauth_app – U2M via Java SDK browser flow + custom OAuth app (Auth_Flow=0)
 *
 * Telemetry:
 *   UserAgentEntry=pkona_javajdbc/1.0.0 is appended to every JDBC connection URL.
 *   SDK calls are tagged via UserAgent.withProduct/withPartner.
 *
 * Security:
 *   Credentials are never logged. The JDBC URL (which embeds credentials) is
 *   built in memory and passed directly to DriverManager.getConnection().
 *
 * CLIENT_ID distinction (critical):
 *   DATABRICKS_CLIENT_ID      – M2M service principal UUID; used only for oauth_m2m.
 *   DATABRICKS_U2M_CLIENT_ID  – Custom OAuth app client ID from App connections; used only
 *                               for u2m_custom_oauth_app. Mixing these causes:
 *                               "OAuth application with client_id not available in Databricks account"
 */
public class DatabricksConnector {

    // PWAF-required User-Agent — set in code, NOT user-configurable.
    private static final String USER_AGENT_ENTRY = "pkona_javajdbc/1.0.0";

    // OSS JDBC driver class name (databricks-jdbc 3.x)
    private static final String JDBC_DRIVER_CLASS = "com.databricks.client.jdbc.Driver";

    private final ConnectorConfig config;
    private Connection connection;

    // =========================================================================
    // ConnectorConfig — one instance = one auth type
    // =========================================================================

    /**
     * Immutable configuration for a single connection. One instance = one auth type.
     * Do NOT mix M2M and U2M credentials in the same config object.
     */
    public static class ConnectorConfig {

        /** Workspace URL, e.g. https://myworkspace.azuredatabricks.net */
        public final String host;

        /** SQL warehouse HTTP path, e.g. /sql/1.0/warehouses/abc123 */
        public final String httpPath;

        /** Unity Catalog catalog name for SHOW SCHEMAS (defaults to "main") */
        public final String catalog;

        /** One of: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app */
        public final String authType;

        // --- PAT credentials ---
        /** DATABRICKS_TOKEN: personal access token (AuthMech=3, PWD=) */
        public final String patToken;

        // --- OAuth M2M credentials (DATABRICKS_CLIENT_ID / DATABRICKS_CLIENT_SECRET) ---
        /** Service principal UUID — M2M only, NOT for browser flows */
        public final String m2mClientId;
        /** Service principal OAuth secret */
        public final String m2mClientSecret;

        // --- U2M token-env credential ---
        /** Pre-obtained OAuth access token (DATABRICKS_ACCESS_TOKEN) */
        public final String u2mAccessToken;

        // --- U2M custom OAuth app credentials (separate from M2M!) ---
        /** Custom OAuth app client ID from App connections (DATABRICKS_U2M_CLIENT_ID) */
        public final String u2mClientId;
        /** Custom OAuth app client secret — required by Java SDK (DATABRICKS_U2M_CLIENT_SECRET) */
        public final String u2mClientSecret;
        /** Redirect URI registered in App connections (DATABRICKS_REDIRECT_URI) */
        public final String u2mRedirectUri;

        public ConnectorConfig(
                String host,
                String httpPath,
                String catalog,
                String authType,
                String patToken,
                String m2mClientId,
                String m2mClientSecret,
                String u2mAccessToken,
                String u2mClientId,
                String u2mClientSecret,
                String u2mRedirectUri) {
            this.host          = host;
            this.httpPath      = httpPath;
            this.catalog       = (catalog != null && !catalog.isBlank()) ? catalog : "main";
            this.authType      = authType;
            this.patToken      = patToken;
            this.m2mClientId   = m2mClientId;
            this.m2mClientSecret = m2mClientSecret;
            this.u2mAccessToken  = u2mAccessToken;
            this.u2mClientId     = u2mClientId;
            this.u2mClientSecret = u2mClientSecret;
            this.u2mRedirectUri  = u2mRedirectUri;
        }
    }

    // =========================================================================
    // Constructor
    // =========================================================================

    public DatabricksConnector(ConnectorConfig config) {
        this.config = config;
    }

    // =========================================================================
    // connect()
    // =========================================================================

    /**
     * Loads the JDBC driver and opens a connection.
     *
     * For u2m_custom_oauth_app, this method opens a browser window to obtain
     * the OAuth token before constructing the JDBC URL.
     *
     * SDK telemetry (UserAgent.withProduct/withPartner) is registered once here
     * and applies globally to all SDK HTTP calls made in this JVM.
     *
     * @throws ClassNotFoundException if databricks-jdbc is not on the classpath
     * @throws SQLException           on connection or authentication failure
     */
    public void connect() throws ClassNotFoundException, SQLException {
        // Register SDK-level telemetry (no-op if already registered)
        UserAgent.withProduct("javajdbc", "1.0.0");
        UserAgent.withPartner("pkona");

        Class.forName(JDBC_DRIVER_CLASS);

        // Build URL (may trigger browser for u2m_custom_oauth_app)
        String url = buildJdbcUrl();

        // IMPORTANT: do NOT log `url` — it contains credentials
        connection = DriverManager.getConnection(url);
    }

    // =========================================================================
    // executeQuery()
    // =========================================================================

    /**
     * Creates a new Statement and executes a SQL query.
     * The returned ResultSet (and the underlying Statement) must be closed
     * by the caller — use try-with-resources.
     *
     * @param sql SQL to execute (read-only; no DML expected for demo operations)
     * @return ResultSet for the query
     * @throws SQLException if not connected or the query fails
     */
    public ResultSet executeQuery(String sql) throws SQLException {
        if (connection == null) {
            throw new IllegalStateException("Not connected — call connect() first.");
        }
        Statement stmt = connection.createStatement();
        return stmt.executeQuery(sql);
    }

    // =========================================================================
    // close()
    // =========================================================================

    /** Closes the underlying JDBC connection (idempotent). */
    public void close() {
        if (connection != null) {
            try {
                connection.close();
            } catch (SQLException ex) {
                System.err.println("[javajdbc] Warning: error closing connection: " + ex.getMessage());
            } finally {
                connection = null;
            }
        }
    }

    // =========================================================================
    // buildJdbcUrl() — internal
    // =========================================================================

    /**
     * Constructs the JDBC URL for the configured auth type.
     *
     * Rules applied here:
     * - The JDBC URL uses bare hostname:port, so https:// is stripped.
     * - UserAgentEntry=pkona_javajdbc/1.0.0 is appended to ALL auth patterns.
     * - For u2m_custom_oauth_app, the token is obtained from the SDK first (may open browser).
     * - Credentials are embedded inline; the URL must NOT be logged.
     *
     * @return fully-constructed JDBC URL (contains credentials)
     * @throws SQLException on unknown auth type or token acquisition failure
     */
    private String buildJdbcUrl() throws SQLException {
        // JDBC URL uses bare host (no scheme). Strip https:// or http://.
        String bareHost = config.host
                .replaceFirst("^https://", "")
                .replaceFirst("^http://", "");

        // Base URL — /default is the initial schema segment; httpPath selects the warehouse.
        String base = "jdbc:databricks://" + bareHost + ":443/default"
                + ";httpPath=" + config.httpPath;

        switch (config.authType.toLowerCase()) {

            case "pat":
                // AuthMech=3: username/password auth.
                // UID must be the literal string "token" (not the PAT value itself).
                // PWD is the actual PAT value.
                return base
                        + ";AuthMech=3"
                        + ";UID=token"
                        + ";PWD=" + config.patToken
                        + ";UserAgentEntry=" + USER_AGENT_ENTRY;

            case "oauth_m2m":
                // AuthMech=11, Auth_Flow=1: driver performs client_credentials token exchange.
                // Driver handles token refresh automatically — no manual refresh needed.
                // OAuth2ClientId must be the M2M SERVICE PRINCIPAL UUID (DATABRICKS_CLIENT_ID),
                // NOT the custom OAuth app client ID (DATABRICKS_U2M_CLIENT_ID).
                return base
                        + ";AuthMech=11"
                        + ";Auth_Flow=1"
                        + ";OAuth2ClientId=" + config.m2mClientId
                        + ";OAuth2Secret=" + config.m2mClientSecret
                        + ";UserAgentEntry=" + USER_AGENT_ENTRY;

            case "u2m_token_env":
                // AuthMech=11, Auth_Flow=0: token pass-through.
                // Token was obtained externally (CLI, hosted callback, refresh cycle).
                // No browser interaction; suitable for headless/CI environments.
                return base
                        + ";AuthMech=11"
                        + ";Auth_Flow=0"
                        + ";Auth_AccessToken=" + config.u2mAccessToken
                        + ";UserAgentEntry=" + USER_AGENT_ENTRY;

            case "u2m_custom_oauth_app": {
                // AuthMech=11, Auth_Flow=0: token pass-through — but the token is first
                // obtained via the Java SDK external-browser flow using a custom OAuth app.
                // The browser opens here (before the JDBC URL is returned).
                String token = obtainTokenViaCustomOAuthApp();
                return base
                        + ";AuthMech=11"
                        + ";Auth_Flow=0"
                        + ";Auth_AccessToken=" + token
                        + ";UserAgentEntry=" + USER_AGENT_ENTRY;
            }

            default:
                throw new SQLException(
                        "Unknown APP_AUTH_TYPE: '" + config.authType + "'. "
                        + "Supported values: pat, oauth_m2m, u2m_token_env, u2m_custom_oauth_app");
        }
    }

    // =========================================================================
    // obtainTokenViaCustomOAuthApp() — internal
    // =========================================================================

    /**
     * Uses the Databricks Java SDK (DatabricksConfig + authType="external-browser")
     * to obtain a short-lived OAuth access token via a custom OAuth app registered
     * in the Databricks account (Settings → App connections).
     *
     * Three SDK workarounds required for v0.54.0:
     *   1. setScopes(Arrays.asList("all-apis"))
     *         Prevents NullPointerException in TokenCacheUtils (SDK calls String.join on scopes).
     *   2. sdkConfig.resolve()
     *         Initialises the SDK's internal HTTP client before authenticate() is called.
     *         Without this, Consent.<init> throws NullPointerException.
     *   3. setOAuthRedirectUrl(...)
     *         The Java SDK default redirect is http://localhost:8080/callback, which is NOT
     *         registered for the built-in databricks-cli app. For custom apps, this must
     *         exactly match the redirect URI registered in App connections.
     *
     * CLIENT_ID distinction (critical):
     *   config.u2mClientId must come from DATABRICKS_U2M_CLIENT_ID (custom OAuth app).
     *   Using DATABRICKS_CLIENT_ID (M2M service principal) here causes:
     *   "OAuth application with client_id: '...' not available in Databricks account"
     *
     * @return OAuth access token string (without "Bearer " prefix)
     * @throws SQLException wrapping any SDK exception
     */
    private String obtainTokenViaCustomOAuthApp() throws SQLException {
        try {
            // SDK requires https:// prefix on the host
            String normalizedHost = config.host.startsWith("https://")
                    ? config.host
                    : "https://" + config.host;

            DatabricksConfig sdkConfig = new DatabricksConfig()
                    .setHost(normalizedHost)
                    .setAuthType("external-browser")
                    // Custom OAuth app client ID (DATABRICKS_U2M_CLIENT_ID)
                    .setClientId(config.u2mClientId)
                    // Workaround 1: set scopes to prevent NPE in TokenCacheUtils
                    .setScopes(Arrays.asList("all-apis"));

            // Java SDK may require client secret for custom OAuth apps.
            // If DATABRICKS_U2M_CLIENT_SECRET is set, pass it through.
            if (config.u2mClientSecret != null && !config.u2mClientSecret.isBlank()) {
                sdkConfig.setClientSecret(config.u2mClientSecret);
            }

            // Workaround 3: redirect URI must match App connections registration exactly.
            // If not provided, the SDK defaults to http://localhost:8080/callback.
            if (config.u2mRedirectUri != null && !config.u2mRedirectUri.isBlank()) {
                sdkConfig.setOAuthRedirectUrl(config.u2mRedirectUri);
            }

            // Workaround 2: resolve() initializes the internal HTTP client before authenticate()
            sdkConfig.resolve();

            // authenticate() opens the default browser for the user to sign in.
            // The SDK caches the token under ~/.config/databricks-sdk-java/oauth/.
            Map<String, String> headers = sdkConfig.authenticate();

            String authHeader = headers.get("Authorization");
            if (authHeader == null || !authHeader.startsWith("Bearer ")) {
                throw new SQLException(
                        "SDK did not return a Bearer token for u2m_custom_oauth_app flow. "
                        + "Check that DATABRICKS_U2M_CLIENT_ID refers to a custom OAuth app "
                        + "(not an M2M service principal).");
            }
            return authHeader.substring("Bearer ".length());

        } catch (SQLException ex) {
            throw ex;
        } catch (Exception ex) {
            throw new SQLException(
                    "Failed to obtain U2M token via custom OAuth app browser flow: " + ex.getMessage(),
                    ex);
        }
    }
}

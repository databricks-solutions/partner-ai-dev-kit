'use strict';

/**
 * connector.js — PWAF-compliant Databricks SQL Driver connector for Node.js.
 *
 * ISV:     pkona
 * Product: nodesql
 * UA:      pkona_nodesql/1.0.0  (connector constant — NOT user-configurable)
 *
 * Supported auth types (selected via APP_AUTH_TYPE env var or config.authType):
 *   pat                  – personal access token
 *   oauth_m2m            – OAuth service principal (client credentials)
 *   u2m_token_env        – pre-obtained OAuth access token (headless/CI)
 *   u2m_custom_oauth_app – browser PKCE flow via registered OAuth app
 *
 * References:
 *   https://databrickslabs.github.io/partner-architecture/isv-partners/lakehouse-patterns/access-auth/
 *   https://databrickslabs.github.io/partner-architecture/isv-partners/telemetry-attribution/sql-drivers
 */

const { DBSQLClient } = require('@databricks/sql');
const crypto = require('crypto');
const http = require('http');
const { URL, URLSearchParams } = require('url');

// ─── Connector-level constant — never expose to end users ────────────────────
// Format: <isv-name>_<product-name>/<product-version>
const USER_AGENT = 'pkona_nodesql/1.0.0';

// Default redirect URI for the U2M custom OAuth PKCE flow.
// Must match the redirect URI registered in Databricks App connections.
const DEFAULT_REDIRECT_URI = 'http://localhost:8040/callback';

// ─── Host helpers ─────────────────────────────────────────────────────────────

/**
 * Return the bare hostname that DBSQLClient.connect() expects.
 * DBSQLClient does NOT accept a scheme prefix ("https://"); strip it here.
 *
 * @param {string} host  – e.g. "https://adb-123.azuredatabricks.net"
 * @returns {string}     – bare hostname, e.g. "adb-123.azuredatabricks.net"
 */
function serverHostname(host) {
  return (host || '')
    .replace('https://', '')
    .replace('http://', '')
    .split('/')[0]
    .trim();
}

/**
 * Ensure the host string starts with https:// (used when calling OIDC endpoints).
 *
 * @param {string} host
 * @returns {string}
 */
function withScheme(host) {
  host = (host || '').trim().replace(/\/+$/, '');
  if (!host.startsWith('https://') && !host.startsWith('http://')) {
    host = 'https://' + host;
  }
  return host;
}

// ─── U2M PKCE browser flow ────────────────────────────────────────────────────

/**
 * Run an OAuth Authorization Code + S256 PKCE flow against a Databricks
 * custom OAuth application.
 *
 * Steps:
 *  1. Generate a cryptographically random code_verifier and S256 challenge.
 *  2. Start a local HTTP server on the redirect URI port.
 *  3. Open the browser at /oidc/v1/authorize.
 *  4. Receive the authorization code at the callback path.
 *  5. Exchange the code at /oidc/v1/token for an access_token.
 *
 * A 120-second timeout is imposed; the Promise rejects on expiry.
 *
 * @param {string}      host         – workspace URL (with or without https://)
 * @param {string}      clientId     – custom OAuth app client ID (App connections)
 * @param {string|null} clientSecret – OAuth app client secret (confidential apps only)
 * @param {string}      redirectUri  – redirect URI registered on the OAuth app
 * @returns {Promise<string>}        – resolved OAuth access token
 */
async function runPKCEFlow(host, clientId, clientSecret, redirectUri) {
  if (!redirectUri) redirectUri = DEFAULT_REDIRECT_URI;
  host = withScheme(host);

  // Generate PKCE values
  const verifier   = crypto.randomBytes(48).toString('base64url');
  const challenge  = crypto.createHash('sha256').update(verifier).digest('base64url');
  const state      = crypto.randomBytes(24).toString('base64url');

  // Derive port and path from redirect URI
  const parsedRedirect = new URL(redirectUri);
  const port           = parseInt(parsedRedirect.port || '8040', 10);
  const callbackPath   = parsedRedirect.pathname || '/callback';

  // Build authorization URL
  const authParams = new URLSearchParams({
    response_type:         'code',
    client_id:             clientId,
    redirect_uri:          redirectUri,
    scope:                 'all-apis',
    code_challenge:        challenge,
    code_challenge_method: 'S256',
    state:                 state,
  });
  const authUrl = `${host}/oidc/v1/authorize?${authParams.toString()}`;

  // Main flow Promise (races against the timeout below)
  const flowPromise = new Promise((resolve, reject) => {
    const server = http.createServer(async (req, res) => {
      let reqUrl;
      try {
        reqUrl = new URL(req.url, `http://localhost:${port}`);
      } catch {
        res.writeHead(400);
        res.end('Bad request');
        return;
      }

      if (reqUrl.pathname !== callbackPath) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }

      const code = reqUrl.searchParams.get('code');
      if (!code) {
        server.close();
        res.writeHead(400);
        res.end('Missing authorization code in callback');
        reject(new Error('[nodesql] Authorization callback did not include a code'));
        return;
      }

      // Render a friendly success page in the user's browser
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(
        '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Signed in</title></head>' +
        '<body style="font-family:sans-serif;text-align:center;padding:60px;">' +
        '<h1 style="color:#1d7348;">Sign-in complete!</h1>' +
        '<p>You can close this browser tab and return to the terminal.</p>' +
        '</body></html>'
      );

      server.close();

      // Exchange authorization code for access token
      try {
        // node-fetch v2 is CJS; dynamic import() handles v2 and v3 equally
        const fetchModule = await import('node-fetch');
        const fetch = fetchModule.default;

        const tokenParams = new URLSearchParams({
          grant_type:    'authorization_code',
          code:          code,
          redirect_uri:  redirectUri,
          client_id:     clientId,
          code_verifier: verifier,
        });
        // Confidential OAuth apps require the client_secret in the token exchange
        if (clientSecret) {
          tokenParams.set('client_secret', clientSecret);
        }

        const tokenUrl = `${host}/oidc/v1/token`;
        const response = await fetch(tokenUrl, {
          method:  'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body:    tokenParams.toString(),
        });

        const payload = await response.json();
        if (!payload.access_token) {
          reject(new Error(
            `[nodesql] Token exchange failed (HTTP ${response.status}): ` +
            JSON.stringify({ error: payload.error, error_description: payload.error_description })
          ));
          return;
        }

        resolve(payload.access_token);
      } catch (fetchErr) {
        reject(fetchErr);
      }
    });

    // Start listening, then open the browser
    server.listen(port, () => {
      console.log(`[nodesql] Local server listening on port ${port}. Waiting for sign-in...`);
      import('open')
        .then(mod => mod.default(authUrl))
        .catch(() => {
          // 'open' may not be installed in all environments — print a fallback URL
          console.log(`[nodesql] Open this URL in your browser:\n  ${authUrl}`);
        });
    });
  });

  // 120-second guard — rejects if the user does not complete sign-in in time
  const timeoutPromise = new Promise((_, reject) =>
    setTimeout(
      () => reject(new Error('[nodesql] Timed out waiting for browser sign-in (120 s)')),
      120 * 1000
    )
  );

  return Promise.race([flowPromise, timeoutPromise]);
}

// ─── DatabricksConnector class ─────────────────────────────────────────────────

/**
 * A PWAF-compliant, multi-auth Databricks SQL connector built on
 * @databricks/sql (DBSQLClient).
 *
 * Usage:
 *   const connector = new DatabricksConnector(config);
 *   await connector.connect();
 *   const rows = await connector.execute('SELECT 1');
 *   await connector.close();
 */
class DatabricksConnector {
  /**
   * @param {object} config
   * @param {string}  config.host           – Workspace URL with scheme, e.g. "https://adb-123.azuredatabricks.net"
   * @param {string}  config.httpPath        – SQL warehouse HTTP path, e.g. "/sql/1.0/warehouses/abc123"
   * @param {string}  [config.catalog]       – Default catalog (default: "main")
   * @param {string}  config.authType        – One of: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app
   *
   * PAT:
   * @param {string}  [config.token]         – DATABRICKS_TOKEN
   *
   * OAuth M2M:
   * @param {string}  [config.clientId]      – DATABRICKS_CLIENT_ID (service principal UUID)
   * @param {string}  [config.clientSecret]  – DATABRICKS_CLIENT_SECRET
   *
   * U2M token-env:
   * @param {string}  [config.accessToken]   – DATABRICKS_ACCESS_TOKEN (pre-obtained OAuth token)
   *
   * U2M custom OAuth app:
   * @param {string}  [config.u2mClientId]      – DATABRICKS_U2M_CLIENT_ID (App connections client ID)
   * @param {string}  [config.u2mClientSecret]  – DATABRICKS_U2M_CLIENT_SECRET (confidential apps only)
   * @param {string}  [config.redirectUri]      – Redirect URI (default: http://localhost:8040/callback)
   */
  constructor(config) {
    this._config     = config;
    this._client     = null;
    this._connection = null;
    this._session    = null;
  }

  /**
   * Resolve DBSQLClient connect() options for the configured authType.
   * For u2m_custom_oauth_app, this triggers the interactive PKCE browser flow.
   *
   * @returns {Promise<object>} Options for DBSQLClient.connect()
   * @private
   */
  async _resolveConnectOptions() {
    const { host, httpPath, authType } = this._config;

    // Base options sent with every auth type
    const base = {
      host:           serverHostname(host),   // DBSQLClient requires bare hostname
      path:           httpPath,
      userAgentEntry: USER_AGENT,             // PWAF telemetry — never user-configurable
    };

    switch (authType) {
      case 'pat':
        return { ...base, token: this._config.token };

      case 'oauth_m2m':
        // The driver's built-in M2M authenticator fetches and refreshes tokens
        // automatically; no manual token management is required.
        return {
          ...base,
          authType:          'databricks-oauth',
          oauthClientId:     this._config.clientId,
          oauthClientSecret: this._config.clientSecret,
        };

      case 'u2m_token_env':
        // Pass the pre-obtained OAuth token as a bearer token directly
        return { ...base, token: this._config.accessToken };

      case 'u2m_custom_oauth_app': {
        const token = await runPKCEFlow(
          host,
          this._config.u2mClientId,
          this._config.u2mClientSecret || null,
          this._config.redirectUri || DEFAULT_REDIRECT_URI
        );
        return { ...base, token };
      }

      default:
        throw new Error(
          `[nodesql] Unsupported authType: "${authType}". ` +
          'Must be one of: pat, oauth_m2m, u2m_token_env, u2m_custom_oauth_app'
        );
    }
  }

  /**
   * Open the DBSQLClient connection and session.
   * Must be called before execute().
   *
   * @returns {Promise<void>}
   */
  async connect() {
    const opts = await this._resolveConnectOptions();

    this._client     = new DBSQLClient();
    this._connection = await this._client.connect(opts);
    this._session    = await this._connection.openSession({
      initialCatalog: this._config.catalog || 'main',
    });
  }

  /**
   * Execute a SQL statement and return all result rows as an array of objects.
   * Each row object is keyed by column name.
   *
   * @param {string} sql – The SQL statement to run.
   * @returns {Promise<object[]>}
   */
  async execute(sql) {
    if (!this._session) {
      throw new Error('[nodesql] Not connected. Call connect() before execute().');
    }
    const op   = await this._session.executeStatement(sql, { runAsync: true, maxRows: 10000 });
    const rows = await op.fetchAll();
    await op.close();
    return rows;
  }

  /**
   * Close the session and release all server-side resources.
   * Safe to call even if connect() was never called.
   *
   * @returns {Promise<void>}
   */
  async close() {
    if (this._session) {
      try { await this._session.close(); } catch { /* swallow — best effort */ }
      this._session = null;
    }
    if (this._client) {
      try { await this._client.close(); } catch { /* swallow — best effort */ }
      this._client     = null;
      this._connection = null;
    }
  }
}

module.exports = { DatabricksConnector };

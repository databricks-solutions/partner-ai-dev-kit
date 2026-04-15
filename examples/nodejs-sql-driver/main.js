'use strict';

/**
 * main.js — Entry point for the pkona/nodesql PWAF connector example.
 *
 * Reads configuration from environment variables, instantiates a
 * DatabricksConnector, runs two SQL operations, prints results, then exits.
 *
 * IMPORTANT: process.exit(0) is called explicitly at the end because the
 * @databricks/sql driver keeps internal handles alive that prevent the Node.js
 * process from terminating on its own.
 *
 * Auth type is selected via the APP_AUTH_TYPE environment variable:
 *   pat                  → DATABRICKS_TOKEN
 *   oauth_m2m            → DATABRICKS_CLIENT_ID + DATABRICKS_CLIENT_SECRET
 *   u2m_token_env        → DATABRICKS_ACCESS_TOKEN
 *   u2m_custom_oauth_app → DATABRICKS_U2M_CLIENT_ID (+ optional secret / redirect URI)
 *
 * All other configuration is provided via environment variables documented in
 * .env.template.
 */

require('dotenv').config();   // load .env when present; no-op otherwise

const { DatabricksConnector } = require('./connector');

// ─── Environment helpers ──────────────────────────────────────────────────────

/**
 * Read an environment variable, throwing if it is required but absent.
 *
 * @param {string}  name     – variable name
 * @param {boolean} required – throw when true and variable is unset / empty
 * @returns {string}
 */
function env(name, required = true) {
  const value = (process.env[name] || '').trim();
  if (required && !value) {
    throw new Error(`[nodesql] Required environment variable is not set: ${name}`);
  }
  return value;
}

// ─── Main ─────────────────────────────────────────────────────────────────────

async function main() {
  // Prefer APP_AUTH_TYPE so we never pollute DATABRICKS_AUTH_TYPE, which some
  // Databricks SDKs read as an internal auth hint.
  const authType = env('APP_AUTH_TYPE', false) || 'pat';
  const host     = env('DATABRICKS_HOST');
  const httpPath = env('DATABRICKS_HTTP_PATH');
  const catalog  = env('DATABRICKS_CATALOG', false) || 'main';

  // Assemble the connector config; only the fields relevant to the selected
  // authType are used — extra fields are harmlessly ignored.
  const config = {
    host,
    httpPath,
    catalog,
    authType,

    // PAT
    token:           process.env.DATABRICKS_TOKEN || '',

    // OAuth M2M
    clientId:        process.env.DATABRICKS_CLIENT_ID || '',
    clientSecret:    process.env.DATABRICKS_CLIENT_SECRET || '',

    // U2M token-env
    accessToken:     process.env.DATABRICKS_ACCESS_TOKEN || '',

    // U2M custom OAuth app (PKCE)
    u2mClientId:     process.env.DATABRICKS_U2M_CLIENT_ID || '',
    u2mClientSecret: process.env.DATABRICKS_U2M_CLIENT_SECRET || '',
    redirectUri:     process.env.DATABRICKS_REDIRECT_URI || '',
  };

  console.log('[nodesql] ─────────────────────────────────────────');
  console.log(`[nodesql] auth_type : ${authType}`);
  console.log(`[nodesql] host      : ${host}`);
  console.log(`[nodesql] http_path : ${httpPath}`);
  console.log(`[nodesql] catalog   : ${catalog}`);
  console.log('[nodesql] ─────────────────────────────────────────');

  const connector = new DatabricksConnector(config);

  try {
    // ── Connect ────────────────────────────────────────────────────────────
    console.log('\n[nodesql] Connecting...');
    await connector.connect();
    console.log('[nodesql] Connected.');

    // ── Operation 1: SHOW SCHEMAS IN <catalog> ─────────────────────────────
    const showSchemasSQL = `SHOW SCHEMAS IN ${catalog}`;
    console.log(`\n[nodesql] === Operation 1: ${showSchemasSQL} ===`);

    const schemas = await connector.execute(showSchemasSQL);
    if (schemas.length === 0) {
      console.log('[nodesql] (no schemas returned)');
    } else {
      for (const row of schemas) {
        // The result column is named "databaseName" on most warehouse versions
        const name = row.databaseName || row.namespace || JSON.stringify(row);
        console.log(`[nodesql]   schema: ${name}`);
      }
      console.log(`[nodesql] Total schemas listed: ${schemas.length}`);
    }

    // ── Operation 2: SELECT current_catalog(), current_database() ──────────
    console.log('\n[nodesql] === Operation 2: SELECT current_catalog(), current_database() ===');

    const ctxRows = await connector.execute(
      'SELECT current_catalog(), current_database()'
    );
    if (ctxRows.length > 0) {
      const row  = ctxRows[0];
      const keys = Object.keys(row);
      for (const key of keys) {
        console.log(`[nodesql]   ${key}: ${row[key]}`);
      }
    }

    console.log('\n[nodesql] All operations completed successfully.');
  } catch (err) {
    console.error('\n[nodesql] ERROR:', err.message || err);
    process.exitCode = 1;
  } finally {
    // Always close to release server-side resources regardless of success/failure
    await connector.close();
    console.log('[nodesql] Connection closed.');

    // CRITICAL: @databricks/sql holds internal open handles. Without this call
    // the Node.js process would hang indefinitely after completion.
    process.exit(process.exitCode || 0);
  }
}

main();

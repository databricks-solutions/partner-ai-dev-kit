// main.go — Entry point for the pkona/gosql PWAF connector example.
//
// Reads configuration from environment variables, creates a DatabricksConnector,
// runs two SQL operations, and prints the results with a [gosql] prefix.
//
// Required for all auth types:
//
//	DATABRICKS_HOST       Workspace URL (https://...)
//	DATABRICKS_HTTP_PATH  SQL warehouse HTTP path (/sql/1.0/warehouses/<id>)
//	APP_AUTH_TYPE         One of: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app
//
// Per-auth-type variables are documented in .env.template.
package main

import (
	"context"
	"fmt"
	"log"
	"os"
	"strings"
)

func main() {
	// ── Read common environment variables ────────────────────────────────────
	host     := mustEnv("DATABRICKS_HOST")
	httpPath := mustEnv("DATABRICKS_HTTP_PATH")

	// APP_AUTH_TYPE is the preferred selector. Using a custom name avoids
	// polluting DATABRICKS_AUTH_TYPE, which the Databricks SDK reads as an
	// internal auth-type hint and can interfere with driver auth selection.
	authType := os.Getenv("APP_AUTH_TYPE")
	if authType == "" {
		log.Fatal("[gosql] APP_AUTH_TYPE is required. " +
			"Set it to: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app")
	}

	catalog := os.Getenv("DATABRICKS_CATALOG")
	if catalog == "" {
		catalog = "main"
	}

	// ── Assemble ConnectorConfig from environment ────────────────────────────
	cfg := ConnectorConfig{
		Host:     host,
		HTTPPath: httpPath,
		Catalog:  catalog,
		AuthType: authType,
	}

	switch authType {
	case "pat":
		cfg.Token = mustEnv("DATABRICKS_TOKEN")

	case "oauth_m2m":
		cfg.ClientID     = mustEnv("DATABRICKS_CLIENT_ID")
		cfg.ClientSecret = mustEnv("DATABRICKS_CLIENT_SECRET")

	case "u2m_token_env":
		cfg.AccessToken = mustEnv("DATABRICKS_ACCESS_TOKEN")

	case "u2m_custom_oauth_app":
		cfg.U2MClientID     = mustEnv("DATABRICKS_U2M_CLIENT_ID")
		cfg.U2MClientSecret = os.Getenv("DATABRICKS_U2M_CLIENT_SECRET") // optional for public apps
		cfg.RedirectURI     = os.Getenv("DATABRICKS_REDIRECT_URI")      // defaults to :8040/callback

	default:
		log.Fatalf("[gosql] Unsupported APP_AUTH_TYPE=%q. "+
			"Must be: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app", authType)
	}

	// ── Connect ──────────────────────────────────────────────────────────────
	fmt.Printf("[gosql] ─────────────────────────────────────────────\n")
	fmt.Printf("[gosql] host      : %s\n", host)
	fmt.Printf("[gosql] http_path : %s\n", httpPath)
	fmt.Printf("[gosql] catalog   : %s\n", catalog)
	fmt.Printf("[gosql] auth_type : %s\n", authType)
	fmt.Printf("[gosql] ─────────────────────────────────────────────\n")
	fmt.Printf("[gosql] Connecting...\n")

	connector, err := NewConnector(cfg)
	if err != nil {
		log.Fatalf("[gosql] Failed to create connector: %v", err)
	}
	defer connector.Close()

	fmt.Printf("[gosql] Connected.\n")

	ctx := context.Background()

	// ── Operation 1: SHOW SCHEMAS IN <catalog> ───────────────────────────────
	fmt.Printf("\n[gosql] === Operation 1: SHOW SCHEMAS IN %s ===\n", catalog)
	runShowSchemas(ctx, connector, catalog)

	// ── Operation 2: SELECT current_catalog(), current_database() ────────────
	fmt.Printf("\n[gosql] === Operation 2: SELECT current_catalog(), current_database() ===\n")
	runCurrentContext(ctx, connector)

	fmt.Printf("\n[gosql] All operations completed successfully.\n")
}

// runShowSchemas executes SHOW SCHEMAS IN <catalog> and prints each row.
func runShowSchemas(ctx context.Context, c *DatabricksConnector, catalog string) {
	query := fmt.Sprintf("SHOW SCHEMAS IN %s", catalog)
	rows, err := c.QueryContext(ctx, query)
	if err != nil {
		log.Printf("[gosql] SHOW SCHEMAS failed: %v", err)
		return
	}
	defer rows.Close()

	cols, err := rows.Columns()
	if err != nil {
		log.Printf("[gosql] Getting column names failed: %v", err)
		return
	}
	fmt.Printf("[gosql] Columns: %s\n", strings.Join(cols, ", "))

	count := 0
	for rows.Next() {
		vals    := make([]interface{}, len(cols))
		valPtrs := make([]interface{}, len(cols))
		for i := range vals {
			valPtrs[i] = &vals[i]
		}
		if scanErr := rows.Scan(valPtrs...); scanErr != nil {
			log.Printf("[gosql] Scan error: %v", scanErr)
			continue
		}
		parts := make([]string, len(vals))
		for i, v := range vals {
			if v == nil {
				parts[i] = "<nil>"
			} else {
				parts[i] = fmt.Sprintf("%v", v)
			}
		}
		fmt.Printf("[gosql]   %s\n", strings.Join(parts, " | "))
		count++
	}
	if rowErr := rows.Err(); rowErr != nil {
		log.Printf("[gosql] Row iteration error: %v", rowErr)
	}
	fmt.Printf("[gosql] Total schemas: %d\n", count)
}

// runCurrentContext executes SELECT current_catalog(), current_database() and
// prints the active catalog and database (schema) names.
func runCurrentContext(ctx context.Context, c *DatabricksConnector) {
	rows, err := c.QueryContext(ctx, "SELECT current_catalog(), current_database()")
	if err != nil {
		log.Printf("[gosql] SELECT current_catalog() failed: %v", err)
		return
	}
	defer rows.Close()

	if rows.Next() {
		var currentCatalog, currentDatabase string
		if scanErr := rows.Scan(&currentCatalog, &currentDatabase); scanErr != nil {
			log.Printf("[gosql] Scan error: %v", scanErr)
			return
		}
		fmt.Printf("[gosql] current_catalog()  = %s\n", currentCatalog)
		fmt.Printf("[gosql] current_database() = %s\n", currentDatabase)
	}
	if rowErr := rows.Err(); rowErr != nil {
		log.Printf("[gosql] Row iteration error: %v", rowErr)
	}
}

// mustEnv reads an environment variable and calls log.Fatal if it is unset or empty.
func mustEnv(key string) string {
	v := os.Getenv(key)
	if v == "" {
		log.Fatalf("[gosql] Required environment variable is not set: %s", key)
	}
	return v
}

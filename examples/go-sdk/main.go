package main

// main.go — entry point for the pkona/gosdk PWAF connector example
//
// Reads configuration from environment variables, selects the auth type via
// APP_AUTH_TYPE (NOT DATABRICKS_AUTH_TYPE — the SDK consumes that internally),
// then exercises two Unity Catalog operations:
//   1. List schemas in the catalog
//   2. List tables in the first schema
//
// Run:
//   go build -o pkona_gosdk && ./pkona_gosdk
//
// Auth type examples:
//   APP_AUTH_TYPE=pat              → DATABRICKS_HOST + DATABRICKS_TOKEN
//   APP_AUTH_TYPE=oauth_m2m        → DATABRICKS_HOST + DATABRICKS_CLIENT_ID + DATABRICKS_CLIENT_SECRET
//   APP_AUTH_TYPE=u2m_token_env    → DATABRICKS_HOST + DATABRICKS_ACCESS_TOKEN
//   APP_AUTH_TYPE=u2m_custom_oauth_app → DATABRICKS_HOST + DATABRICKS_U2M_CLIENT_ID [+ DATABRICKS_U2M_CLIENT_SECRET]

import (
	"context"
	"fmt"
	"os"
)

func main() {
	// APP_AUTH_TYPE selects the authentication method at runtime.
	// Using APP_AUTH_TYPE (not DATABRICKS_AUTH_TYPE) is required — the SDK reads
	// DATABRICKS_AUTH_TYPE internally and setting it from application code causes
	// "more than one authorization method configured" errors.
	authType := os.Getenv("APP_AUTH_TYPE")
	if authType == "" {
		authType = "oauth_m2m" // default: production-recommended auth
	}

	host := os.Getenv("DATABRICKS_HOST")
	if host == "" {
		fmt.Fprintln(os.Stderr, "[pkona_gosdk] ERROR: DATABRICKS_HOST is required")
		os.Exit(1)
	}

	catalogName := os.Getenv("DATABRICKS_CATALOG")
	if catalogName == "" {
		catalogName = "main"
	}

	fmt.Printf("[pkona_gosdk] Starting — auth_type=%s, catalog=%s\n", authType, catalogName)

	// Assemble CatalogConnectorConfig from environment variables.
	// Credentials are never echoed back to stdout/stderr.
	cfg := CatalogConnectorConfig{
		Host:             host,
		CatalogName:      catalogName,
		AuthType:         authType,
		PATToken:         os.Getenv("DATABRICKS_TOKEN"),
		M2MClientID:      os.Getenv("DATABRICKS_CLIENT_ID"),
		M2MClientSecret:  os.Getenv("DATABRICKS_CLIENT_SECRET"),
		U2MClientID:      os.Getenv("DATABRICKS_U2M_CLIENT_ID"),
		U2MClientSecret:  os.Getenv("DATABRICKS_U2M_CLIENT_SECRET"),
		RedirectURI:      os.Getenv("DATABRICKS_REDIRECT_URI"),
		PreObtainedToken: os.Getenv("DATABRICKS_ACCESS_TOKEN"),
	}

	// Validate credentials per auth type before attempting to connect.
	switch authType {
	case "pat":
		if cfg.PATToken == "" {
			fmt.Fprintln(os.Stderr, "[pkona_gosdk] ERROR: APP_AUTH_TYPE=pat requires DATABRICKS_TOKEN")
			os.Exit(1)
		}
	case "oauth_m2m":
		if cfg.M2MClientID == "" || cfg.M2MClientSecret == "" {
			fmt.Fprintln(os.Stderr, "[pkona_gosdk] ERROR: APP_AUTH_TYPE=oauth_m2m requires DATABRICKS_CLIENT_ID and DATABRICKS_CLIENT_SECRET")
			os.Exit(1)
		}
	case "u2m_token_env":
		if cfg.PreObtainedToken == "" && cfg.PATToken == "" {
			fmt.Fprintln(os.Stderr, "[pkona_gosdk] ERROR: APP_AUTH_TYPE=u2m_token_env requires DATABRICKS_ACCESS_TOKEN (or DATABRICKS_TOKEN)")
			os.Exit(1)
		}
	case "u2m_custom_oauth_app":
		if cfg.U2MClientID == "" {
			fmt.Fprintln(os.Stderr, "[pkona_gosdk] ERROR: APP_AUTH_TYPE=u2m_custom_oauth_app requires DATABRICKS_U2M_CLIENT_ID")
			fmt.Fprintln(os.Stderr, "[pkona_gosdk]        (custom OAuth app client_id from Account Console → App connections)")
			os.Exit(1)
		}
	default:
		fmt.Fprintf(os.Stderr, "[pkona_gosdk] ERROR: unrecognised APP_AUTH_TYPE=%q\n", authType)
		fmt.Fprintln(os.Stderr, "[pkona_gosdk]        Valid values: pat, oauth_m2m, u2m_token_env, u2m_custom_oauth_app")
		os.Exit(1)
	}

	// NewCatalogConnector registers PWAF User-Agent telemetry and creates the
	// WorkspaceClient with the selected auth configuration.
	connector, err := NewCatalogConnector(cfg)
	if err != nil {
		fmt.Fprintf(os.Stderr, "[pkona_gosdk] ERROR: connector initialisation failed: %v\n", err)
		os.Exit(1)
	}
	fmt.Println("[pkona_gosdk] WorkspaceClient initialised successfully")

	ctx := context.Background()

	// ----- Operation 1: List schemas -----------------------------------------
	fmt.Printf("\n[pkona_gosdk] === Operation 1: List schemas in catalog %q ===\n", catalogName)
	schemas, err := connector.ListSchemas(ctx)
	if err != nil {
		fmt.Fprintf(os.Stderr, "[pkona_gosdk] ERROR: ListSchemas failed: %v\n", err)
		os.Exit(1)
	}

	if len(schemas) == 0 {
		fmt.Println("[pkona_gosdk]   No schemas found (check catalog permissions).")
	} else {
		fmt.Printf("[pkona_gosdk]   Found %d schema(s):\n", len(schemas))
		for i, s := range schemas {
			fmt.Printf("[pkona_gosdk]     %d. %s\n", i+1, s)
		}
	}

	// ----- Operation 2: List tables in first schema --------------------------
	if len(schemas) == 0 {
		fmt.Println("\n[pkona_gosdk] === Operation 2: Skipped (no schemas available) ===")
	} else {
		firstSchema := schemas[0]
		fmt.Printf("\n[pkona_gosdk] === Operation 2: List tables in %s.%s ===\n", catalogName, firstSchema)
		tables, err := connector.ListTables(ctx, firstSchema)
		if err != nil {
			fmt.Fprintf(os.Stderr, "[pkona_gosdk] ERROR: ListTables failed: %v\n", err)
			os.Exit(1)
		}

		if len(tables) == 0 {
			fmt.Println("[pkona_gosdk]   No tables found (check schema permissions).")
		} else {
			fmt.Printf("[pkona_gosdk]   Found %d table(s):\n", len(tables))
			for i, t := range tables {
				fmt.Printf("[pkona_gosdk]     %d. %s\n", i+1, t)
			}
		}
	}

	fmt.Println("\n[pkona_gosdk] Done.")
}

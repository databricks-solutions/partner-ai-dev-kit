// Package main — PWAF-compliant Databricks SQL connector for Go.
//
// ISV:     pkona
// Product: gosql
// UA:      pkona_gosql/1.0.0  (connector constant — NOT user-configurable)
//
// Uses github.com/databricks/databricks-sql-go.
// Auth type is selected via the APP_AUTH_TYPE environment variable:
//
//	pat                  – personal access token (DATABRICKS_TOKEN)
//	oauth_m2m            – OAuth service principal (DATABRICKS_CLIENT_ID + DATABRICKS_CLIENT_SECRET)
//	u2m_token_env        – pre-obtained OAuth token (DATABRICKS_ACCESS_TOKEN)
//	u2m_custom_oauth_app – PKCE browser flow (DATABRICKS_U2M_CLIENT_ID)
//
// References:
//
//	https://databrickslabs.github.io/partner-architecture/isv-partners/lakehouse-patterns/access-auth/
//	https://databrickslabs.github.io/partner-architecture/isv-partners/telemetry-attribution/sql-drivers
package main

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"database/sql/driver"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"net/http"
	"net/url"
	"os/exec"
	"runtime"
	"strings"
	"time"

	dbsql "github.com/databricks/databricks-sql-go"
	"github.com/databricks/databricks-sql-go/auth/oauth/m2m"
)

// userAgent is the PWAF-required User-Agent entry for the pkona/gosql connector.
// It is a connector-level constant and must NOT be exposed as a user configuration option.
// Format: <isv-name>_<product-name>/<product-version>
const userAgent = "pkona_gosql/1.0.0"

// defaultRedirectURI is used when DATABRICKS_REDIRECT_URI is not set.
// It must match a redirect URI registered in Databricks App connections.
const defaultRedirectURI = "http://localhost:8040/callback"

// ─── Config ───────────────────────────────────────────────────────────────────

// ConnectorConfig holds all configuration for a DatabricksConnector.
// Each field maps to an environment variable documented in .env.template.
type ConnectorConfig struct {
	// Host is the full Databricks workspace URL including https://.
	// The https:// prefix is stripped internally before passing to WithServerHostname.
	// Source: DATABRICKS_HOST
	Host string

	// HTTPPath is the SQL warehouse HTTP path.
	// Example: /sql/1.0/warehouses/abc123def456
	// Source: DATABRICKS_HTTP_PATH
	HTTPPath string

	// Catalog is the default Unity Catalog name. Defaults to "main".
	// Source: DATABRICKS_CATALOG
	Catalog string

	// AuthType selects the authentication method. One of:
	//   pat                  – personal access token
	//   oauth_m2m            – service principal (client credentials)
	//   u2m_token_env        – pre-obtained OAuth access token
	//   u2m_custom_oauth_app – PKCE browser flow with a registered OAuth app
	// Source: APP_AUTH_TYPE
	AuthType string

	// Token is the personal access token (starts with dapi...).
	// Required when AuthType == "pat".
	// Source: DATABRICKS_TOKEN
	Token string

	// ClientID is the M2M service principal UUID.
	// Required when AuthType == "oauth_m2m".
	// IMPORTANT: This is NOT the same as U2MClientID. Never use for U2M browser flows.
	// Source: DATABRICKS_CLIENT_ID
	ClientID string

	// ClientSecret is the M2M service principal OAuth secret.
	// Required when AuthType == "oauth_m2m".
	// Source: DATABRICKS_CLIENT_SECRET
	ClientSecret string

	// AccessToken is a pre-obtained OAuth access token.
	// Required when AuthType == "u2m_token_env".
	// Source: DATABRICKS_ACCESS_TOKEN
	AccessToken string

	// U2MClientID is the custom OAuth application client ID from App connections.
	// Required when AuthType == "u2m_custom_oauth_app".
	// Source: DATABRICKS_U2M_CLIENT_ID
	U2MClientID string

	// U2MClientSecret is the custom OAuth app secret.
	// Required for confidential apps; leave empty for public (PKCE-only) apps.
	// Source: DATABRICKS_U2M_CLIENT_SECRET
	U2MClientSecret string

	// RedirectURI is the redirect URI registered for the custom OAuth app.
	// Defaults to http://localhost:8040/callback.
	// Source: DATABRICKS_REDIRECT_URI
	RedirectURI string
}

// ─── Connector ────────────────────────────────────────────────────────────────

// DatabricksConnector wraps a *sql.DB and provides QueryContext / Close.
type DatabricksConnector struct {
	db     *sql.DB
	config ConnectorConfig
}

// NewConnector builds a DatabricksConnector for the given config.
// For u2m_custom_oauth_app it triggers the interactive PKCE browser flow
// before the sql.DB is opened.
func NewConnector(cfg ConnectorConfig) (*DatabricksConnector, error) {
	if cfg.Catalog == "" {
		cfg.Catalog = "main"
	}
	if cfg.RedirectURI == "" {
		cfg.RedirectURI = defaultRedirectURI
	}

	driverConnector, err := buildDriverConnector(cfg)
	if err != nil {
		return nil, fmt.Errorf("buildDriverConnector: %w", err)
	}

	db := sql.OpenDB(driverConnector)
	return &DatabricksConnector{db: db, config: cfg}, nil
}

// QueryContext executes a SQL query and returns the resulting rows.
// The caller is responsible for calling rows.Close().
func (c *DatabricksConnector) QueryContext(ctx context.Context, query string) (*sql.Rows, error) {
	return c.db.QueryContext(ctx, query)
}

// Close releases the underlying connection pool.
func (c *DatabricksConnector) Close() error {
	return c.db.Close()
}

// ─── Auth branch ──────────────────────────────────────────────────────────────

// buildDriverConnector returns a driver.Connector configured for the requested
// AuthType. It applies WithUserAgentEntry on every code path so PWAF telemetry
// is always present.
func buildDriverConnector(cfg ConnectorConfig) (driver.Connector, error) {
	hostname := serverHostname(cfg.Host) // strip https:// — WithServerHostname wants bare hostname

	switch cfg.AuthType {
	case "pat":
		// Personal access token — simple bearer token auth.
		return dbsql.NewConnector(
			dbsql.WithServerHostname(hostname),
			dbsql.WithPort(443),
			dbsql.WithHTTPPath(cfg.HTTPPath),
			dbsql.WithAccessToken(cfg.Token),
			dbsql.WithUserAgentEntry(userAgent),
		)

	case "oauth_m2m":
		// M2M service principal via the driver's built-in authenticator.
		// m2m.NewAuthenticator handles token acquisition and automatic refresh.
		auth := m2m.NewAuthenticator(cfg.ClientID, cfg.ClientSecret, hostname)
		return dbsql.NewConnector(
			dbsql.WithServerHostname(hostname),
			dbsql.WithPort(443),
			dbsql.WithHTTPPath(cfg.HTTPPath),
			dbsql.WithAuthenticator(auth),
			dbsql.WithUserAgentEntry(userAgent),
		)

	case "u2m_token_env":
		// Pre-obtained OAuth access token — same wire format as PAT after token acquired.
		return dbsql.NewConnector(
			dbsql.WithServerHostname(hostname),
			dbsql.WithPort(443),
			dbsql.WithHTTPPath(cfg.HTTPPath),
			dbsql.WithAccessToken(cfg.AccessToken),
			dbsql.WithUserAgentEntry(userAgent),
		)

	case "u2m_custom_oauth_app":
		// PKCE browser flow: obtain an access token interactively, then use
		// it like a u2m_token_env token for the SQL connection.
		token, err := runPKCEFlow(cfg)
		if err != nil {
			return nil, fmt.Errorf("PKCE flow: %w", err)
		}
		return dbsql.NewConnector(
			dbsql.WithServerHostname(hostname),
			dbsql.WithPort(443),
			dbsql.WithHTTPPath(cfg.HTTPPath),
			dbsql.WithAccessToken(token),
			dbsql.WithUserAgentEntry(userAgent),
		)

	default:
		return nil, fmt.Errorf(
			"unsupported APP_AUTH_TYPE %q — must be pat, oauth_m2m, u2m_token_env, or u2m_custom_oauth_app",
			cfg.AuthType,
		)
	}
}

// ─── U2M PKCE browser flow ────────────────────────────────────────────────────

// runPKCEFlow implements OAuth Authorization Code + PKCE (S256) for a custom
// Databricks OAuth application registered in App connections.
//
// Flow:
//  1. Generate a random code_verifier and compute its S256 code_challenge.
//  2. Start a local HTTP server on the redirect URI port.
//  3. Open the user's default browser at /oidc/v1/authorize.
//  4. Wait up to 2 minutes for the callback containing the authorization code.
//  5. Exchange the code at /oidc/v1/token for an access_token.
//
// Returns the access_token string or an error.
func runPKCEFlow(cfg ConnectorConfig) (string, error) {
	// --- Generate PKCE code_verifier (32 random bytes → base64url) ---
	rawVerifier := make([]byte, 32)
	if _, err := rand.Read(rawVerifier); err != nil {
		return "", fmt.Errorf("generating code_verifier: %w", err)
	}
	codeVerifier := base64.RawURLEncoding.EncodeToString(rawVerifier)

	// S256 challenge = BASE64URL(SHA256(code_verifier))
	digest := sha256.Sum256([]byte(codeVerifier))
	codeChallenge := base64.RawURLEncoding.EncodeToString(digest[:])

	// Random state value to prevent CSRF
	rawState := make([]byte, 16)
	if _, err := rand.Read(rawState); err != nil {
		return "", fmt.Errorf("generating state: %w", err)
	}
	stateValue := base64.RawURLEncoding.EncodeToString(rawState)

	// --- Parse redirect URI to determine callback port and path ---
	redirectURI := cfg.RedirectURI
	parsedRedirect, err := url.Parse(redirectURI)
	if err != nil {
		return "", fmt.Errorf("parsing redirect URI %q: %w", redirectURI, err)
	}
	port := parsedRedirect.Port()
	if port == "" {
		port = "8040"
	}
	callbackPath := parsedRedirect.Path
	if callbackPath == "" {
		callbackPath = "/callback"
	}

	// --- Build authorization URL ---
	hostname := serverHostname(cfg.Host)
	authValues := url.Values{
		"response_type":         {"code"},
		"client_id":             {cfg.U2MClientID},
		"redirect_uri":          {redirectURI},
		"scope":                 {"all-apis"},
		"code_challenge":        {codeChallenge},
		"code_challenge_method": {"S256"},
		"state":                 {stateValue},
	}
	authURL := fmt.Sprintf("https://%s/oidc/v1/authorize?%s", hostname, authValues.Encode())

	// --- Start local callback server ---
	codeCh := make(chan string, 1)
	errCh  := make(chan error, 1)

	mux    := http.NewServeMux()
	server := &http.Server{Addr: ":" + port, Handler: mux}

	mux.HandleFunc(callbackPath, func(w http.ResponseWriter, r *http.Request) {
		// Validate state to guard against CSRF
		if r.URL.Query().Get("state") != stateValue {
			errCh <- fmt.Errorf("OAuth callback state mismatch")
			http.Error(w, "state mismatch", http.StatusBadRequest)
			return
		}

		code := r.URL.Query().Get("code")
		if code == "" {
			errCh <- fmt.Errorf("OAuth callback missing authorization code")
			http.Error(w, "missing code", http.StatusBadRequest)
			return
		}

		// Render a success page in the user's browser
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		fmt.Fprint(w,
			`<html><body style="font-family:sans-serif;text-align:center;padding:60px;">`,
			`<h2 style="color:#1d7348;">Authentication complete!</h2>`,
			`<p>You can close this browser tab and return to the terminal.</p>`,
			`</body></html>`,
		)
		codeCh <- code
	})

	go func() {
		if listenErr := server.ListenAndServe(); listenErr != nil && listenErr != http.ErrServerClosed {
			errCh <- fmt.Errorf("callback server: %w", listenErr)
		}
	}()

	// Shut down the callback server when this function returns
	defer func() {
		shutCtx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		_ = server.Shutdown(shutCtx)
	}()

	// --- Open browser ---
	openBrowser(authURL)
	fmt.Printf("[gosql] Browser opened. Waiting for sign-in (2-minute timeout)...\n")

	// --- Wait for authorization code or timeout ---
	var authCode string
	select {
	case authCode = <-codeCh:
		// Continue to token exchange below
	case callbackErr := <-errCh:
		return "", callbackErr
	case <-time.After(2 * time.Minute):
		return "", fmt.Errorf("timeout: no OAuth callback received within 2 minutes")
	}

	// --- Exchange authorization code for access token ---
	tokenURL := fmt.Sprintf("https://%s/oidc/v1/token", hostname)
	tokenForm := url.Values{
		"grant_type":    {"authorization_code"},
		"code":          {authCode},
		"redirect_uri":  {redirectURI},
		"client_id":     {cfg.U2MClientID},
		"code_verifier": {codeVerifier},
	}
	// Confidential apps require the client_secret in the token exchange body
	if cfg.U2MClientSecret != "" {
		tokenForm.Set("client_secret", cfg.U2MClientSecret)
	}

	resp, err := http.PostForm(tokenURL, tokenForm)
	if err != nil {
		return "", fmt.Errorf("token exchange HTTP request: %w", err)
	}
	defer resp.Body.Close()

	var tokenResp struct {
		AccessToken string `json:"access_token"`
		Error       string `json:"error"`
		ErrorDesc   string `json:"error_description"`
	}
	if decErr := json.NewDecoder(resp.Body).Decode(&tokenResp); decErr != nil {
		return "", fmt.Errorf("decoding token response: %w", decErr)
	}
	if tokenResp.Error != "" {
		return "", fmt.Errorf("token error %q: %s", tokenResp.Error, tokenResp.ErrorDesc)
	}
	if tokenResp.AccessToken == "" {
		return "", fmt.Errorf("token response contained no access_token (HTTP %d)", resp.StatusCode)
	}

	return tokenResp.AccessToken, nil
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

// serverHostname strips the https:// (or http://) scheme and any trailing path
// segments, returning the bare hostname expected by WithServerHostname.
//
// Example:
//
//	"https://adb-123.azuredatabricks.net" → "adb-123.azuredatabricks.net"
func serverHostname(host string) string {
	s := strings.TrimPrefix(host, "https://")
	s = strings.TrimPrefix(s, "http://")
	if idx := strings.Index(s, "/"); idx >= 0 {
		s = s[:idx]
	}
	return strings.TrimSpace(s)
}

// openBrowser launches the user's default browser on macOS, Linux, and Windows.
func openBrowser(rawURL string) {
	switch runtime.GOOS {
	case "darwin":
		exec.Command("open", rawURL).Start() //nolint:errcheck
	case "linux":
		exec.Command("xdg-open", rawURL).Start() //nolint:errcheck
	case "windows":
		exec.Command("rundll32", "url.dll,FileProtocolHandler", rawURL).Start() //nolint:errcheck
	default:
		fmt.Printf("[gosql] Open this URL in your browser:\n  %s\n", rawURL)
	}
}

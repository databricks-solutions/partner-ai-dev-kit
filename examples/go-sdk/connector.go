package main

// connector.go — PWAF-compliant Databricks connector (Go SDK)
//
// Implements four authentication types selected via APP_AUTH_TYPE:
//   pat                 — Personal Access Token (testing only)
//   oauth_m2m           — OAuth Machine-to-Machine / client credentials (production)
//   u2m_token_env       — Pre-obtained OAuth access token injected as env var
//   u2m_custom_oauth_app — Interactive PKCE browser flow with a custom OAuth app
//
// PWAF telemetry: useragent.WithProduct and useragent.WithPartner are called
// BEFORE databricks.NewWorkspaceClient, satisfying the telemetry-attribution rule.
// APP_AUTH_TYPE is used instead of DATABRICKS_AUTH_TYPE to avoid conflicting with
// the SDK's own internal auth-type selector.
//
// ISV: pkona  |  User-Agent: pkona_gosdk/1.0.0

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"os/exec"
	"runtime"
	"strings"
	"time"

	"github.com/databricks/databricks-sdk-go"
	"github.com/databricks/databricks-sdk-go/apierr"
	"github.com/databricks/databricks-sdk-go/service/catalog"
	"github.com/databricks/databricks-sdk-go/useragent"
)

// ---- Config -----------------------------------------------------------------

// CatalogConnectorConfig holds all settings for a single connector instance.
// One config = one auth type. Never populate fields from multiple auth types.
// Credentials are read from environment variables; never log them.
type CatalogConnectorConfig struct {
	// Required for all auth types
	Host        string // Workspace URL, e.g. https://myworkspace.cloud.databricks.com
	CatalogName string // Unity Catalog name (defaults to "main" if empty)
	AuthType    string // APP_AUTH_TYPE value: pat | oauth_m2m | u2m_token_env | u2m_custom_oauth_app

	// PAT (authType = "pat")
	PATToken string // DATABRICKS_TOKEN

	// OAuth M2M (authType = "oauth_m2m")
	M2MClientID     string // DATABRICKS_CLIENT_ID  — service principal UUID
	M2MClientSecret string // DATABRICKS_CLIENT_SECRET

	// U2M Custom OAuth App (authType = "u2m_custom_oauth_app")
	U2MClientID     string // DATABRICKS_U2M_CLIENT_ID  — OAuth app from Account Console
	U2MClientSecret string // DATABRICKS_U2M_CLIENT_SECRET (optional; include for confidential apps)
	RedirectURI     string // DATABRICKS_REDIRECT_URI (default: http://localhost:8040/callback)

	// U2M Token-Env (authType = "u2m_token_env")
	PreObtainedToken string // DATABRICKS_ACCESS_TOKEN (or fall back to DATABRICKS_TOKEN)
}

// ---- Connector --------------------------------------------------------------

// CatalogConnector wraps a Databricks WorkspaceClient and exposes Unity Catalog
// operations (list schemas, list tables). The WorkspaceClient is created with
// PWAF-required User-Agent telemetry.
type CatalogConnector struct {
	wsClient *databricks.WorkspaceClient
	cfg      CatalogConnectorConfig
}

// NewCatalogConnector initialises a PWAF-compliant connector.
//
// Registration order (PWAF requirement):
//  1. useragent.WithPartner("pkona")
//  2. useragent.WithProduct("pkona_gosdk", "1.0.0")
//  3. databricks.NewWorkspaceClient(...)
//
// The partner/product calls are package-level globals; calling them once per
// process before any WorkspaceClient creation is sufficient.
func NewCatalogConnector(cfg CatalogConnectorConfig) (*CatalogConnector, error) {
	// Step 1 & 2 — PWAF telemetry registration (must precede NewWorkspaceClient)
	useragent.WithPartner("pkona")
	useragent.WithProduct("pkona_gosdk", "1.0.0")

	if cfg.CatalogName == "" {
		cfg.CatalogName = "main"
	}

	var sdkCfg *databricks.Config

	switch cfg.AuthType {
	case "pat":
		// Personal Access Token — for testing and development only.
		// Not recommended for production (no auto token refresh).
		sdkCfg = &databricks.Config{
			Host:  cfg.Host,
			Token: cfg.PATToken,
		}

	case "oauth_m2m":
		// OAuth M2M (client credentials) — recommended for production.
		// The SDK automatically fetches and refreshes tokens using the
		// service principal UUID (ClientID) and OAuth secret.
		sdkCfg = &databricks.Config{
			Host:         cfg.Host,
			ClientID:     cfg.M2MClientID,
			ClientSecret: cfg.M2MClientSecret,
		}

	case "u2m_token_env":
		// U2M Token-Env — use a pre-obtained OAuth access token.
		// Suitable for headless/CI environments where a token was acquired
		// externally (server-side redirect, Databricks CLI login, etc.).
		token := cfg.PreObtainedToken
		if token == "" {
			token = cfg.PATToken // fallback: DATABRICKS_TOKEN may hold an OAuth token
		}
		sdkCfg = &databricks.Config{
			Host:  cfg.Host,
			Token: token,
		}

	case "u2m_custom_oauth_app":
		// U2M Custom OAuth App — PKCE authorization-code flow.
		// Opens the user's browser, waits for the callback (2-minute timeout),
		// and exchanges the auth code for an access token.
		pkceCtx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
		defer cancel()

		accessToken, err := runPKCEFlow(pkceCtx, cfg)
		if err != nil {
			return nil, fmt.Errorf("PKCE flow failed: %w", err)
		}
		// Pass the acquired access token as a bearer token to the SDK.
		sdkCfg = &databricks.Config{
			Host:  cfg.Host,
			Token: accessToken,
		}

	default:
		return nil, fmt.Errorf(
			"unsupported AUTH_TYPE %q — must be one of: pat, oauth_m2m, u2m_token_env, u2m_custom_oauth_app",
			cfg.AuthType,
		)
	}

	wsClient, err := databricks.NewWorkspaceClient(sdkCfg)
	if err != nil {
		return nil, fmt.Errorf("failed to initialise WorkspaceClient: %w", err)
	}

	return &CatalogConnector{wsClient: wsClient, cfg: cfg}, nil
}

// ---- Operations -------------------------------------------------------------

// ListSchemas returns the names of all schemas in the configured Unity Catalog.
// Transient errors (429, 503, etc.) are retried with exponential backoff.
func (cc *CatalogConnector) ListSchemas(ctx context.Context) ([]string, error) {
	var result []string
	err := retryWithBackoff(ctx, defaultBackoffPolicy(), func() error {
		iter := cc.wsClient.Schemas.List(ctx, catalog.ListSchemasRequest{
			CatalogName: cc.cfg.CatalogName,
		})
		result = nil // reset on each attempt
		for iter.HasNext(ctx) {
			schema, iterErr := iter.Next(ctx)
			if iterErr != nil {
				return enrichAPIError(iterErr)
			}
			result = append(result, schema.Name)
		}
		return nil
	})
	return result, err
}

// ListTables returns the full names of all tables in the given schema.
// schemaName should be the unqualified schema name (e.g. "default").
// Transient errors are retried with exponential backoff.
func (cc *CatalogConnector) ListTables(ctx context.Context, schemaName string) ([]string, error) {
	var result []string
	err := retryWithBackoff(ctx, defaultBackoffPolicy(), func() error {
		iter := cc.wsClient.Tables.List(ctx, catalog.ListTablesRequest{
			CatalogName: cc.cfg.CatalogName,
			SchemaName:  schemaName,
		})
		result = nil // reset on each attempt
		for iter.HasNext(ctx) {
			tbl, iterErr := iter.Next(ctx)
			if iterErr != nil {
				return enrichAPIError(iterErr)
			}
			result = append(result, tbl.FullName)
		}
		return nil
	})
	return result, err
}

// ---- PKCE flow --------------------------------------------------------------

// runPKCEFlow implements the OAuth 2.0 Authorization Code + PKCE flow for a
// custom OAuth app registered in Databricks Account Console → App connections.
//
// Steps:
//  1. Generate PKCE code_verifier + code_challenge (S256)
//  2. Start a local HTTP server on the redirect URI port
//  3. Open the user's browser to the Databricks authorization endpoint
//  4. Wait for the callback (code + state), validate state
//  5. Exchange code + code_verifier for an access token
//
// The provided context must carry a 2-minute timeout (enforced by the caller).
func runPKCEFlow(ctx context.Context, cfg CatalogConnectorConfig) (string, error) {
	redirectURI := cfg.RedirectURI
	if redirectURI == "" {
		redirectURI = "http://localhost:8040/callback"
	}

	// Generate code_verifier: 64 random bytes, base64url-encoded (no padding)
	rawVerifier := make([]byte, 64)
	if _, err := rand.Read(rawVerifier); err != nil {
		return "", fmt.Errorf("could not generate PKCE verifier: %w", err)
	}
	codeVerifier := base64.RawURLEncoding.EncodeToString(rawVerifier)

	// code_challenge = BASE64URL(SHA256(code_verifier))
	digest := sha256.Sum256([]byte(codeVerifier))
	codeChallenge := base64.RawURLEncoding.EncodeToString(digest[:])

	// Anti-CSRF state token
	rawState := make([]byte, 24)
	if _, err := rand.Read(rawState); err != nil {
		return "", fmt.Errorf("could not generate CSRF state: %w", err)
	}
	state := base64.RawURLEncoding.EncodeToString(rawState)

	// Derive callback port from redirect URI
	parsedRedir, err := url.Parse(redirectURI)
	if err != nil {
		return "", fmt.Errorf("invalid redirect URI %q: %w", redirectURI, err)
	}
	port := parsedRedir.Port()
	if port == "" {
		port = "8040"
	}

	// Normalize host for URL construction (strip scheme)
	hostNorm := strings.TrimPrefix(strings.TrimPrefix(cfg.Host, "https://"), "http://")
	hostNorm = strings.TrimSuffix(hostNorm, "/")

	// Build authorization URL
	authQuery := url.Values{
		"response_type":          {"code"},
		"client_id":              {cfg.U2MClientID},
		"redirect_uri":           {redirectURI},
		"scope":                  {"all-apis offline_access"},
		"code_challenge":         {codeChallenge},
		"code_challenge_method":  {"S256"},
		"state":                  {state},
	}
	authorizeURL := fmt.Sprintf("https://%s/oidc/v1/authorize?%s", hostNorm, authQuery.Encode())

	// Channels carrying the callback result
	codeCh := make(chan string, 1)
	errCh := make(chan error, 1)

	// Local HTTP server to capture the OAuth callback
	mux := http.NewServeMux()
	server := &http.Server{Addr: ":" + port, Handler: mux}

	mux.HandleFunc("/callback", func(w http.ResponseWriter, r *http.Request) {
		q := r.URL.Query()
		if got := q.Get("state"); got != state {
			msg := fmt.Errorf("state mismatch — expected %s, got %s (possible CSRF)", state, got)
			errCh <- msg
			http.Error(w, "Authentication failed: state mismatch.", http.StatusBadRequest)
			return
		}
		code := q.Get("code")
		if code == "" {
			oauthErr := q.Get("error")
			msg := fmt.Errorf("no authorization code in callback (oauth error: %q)", oauthErr)
			errCh <- msg
			http.Error(w, "Authentication failed: no code received.", http.StatusBadRequest)
			return
		}
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		fmt.Fprint(w, `<!DOCTYPE html><html><body style="font-family:sans-serif;text-align:center;margin-top:80px;">
<h2 style="color:#1a7f37;">Authentication successful</h2>
<p>You may close this browser tab and return to the terminal.</p>
</body></html>`)
		codeCh <- code
	})

	go func() {
		if srvErr := server.ListenAndServe(); srvErr != nil && !errors.Is(srvErr, http.ErrServerClosed) {
			errCh <- fmt.Errorf("local callback server error: %w", srvErr)
		}
	}()
	defer func() { _ = server.Shutdown(context.Background()) }()

	// Open the default browser
	fmt.Printf("[pkona_gosdk] Opening browser for Databricks login...\n  URL: %s\n", authorizeURL)
	launchBrowser(authorizeURL)
	fmt.Println("[pkona_gosdk] Waiting for authentication callback (timeout: 2 minutes)...")

	// Wait for auth code, an error, or the 2-minute timeout
	var authCode string
	select {
	case authCode = <-codeCh:
		fmt.Println("[pkona_gosdk] Authorization code received.")
	case callbackErr := <-errCh:
		return "", callbackErr
	case <-ctx.Done():
		return "", fmt.Errorf("authentication timed out after 2 minutes — please retry")
	}

	// Token exchange: authorization_code → access_token
	tokenEndpoint := fmt.Sprintf("https://%s/oidc/v1/token", hostNorm)
	tokenPayload := url.Values{
		"grant_type":    {"authorization_code"},
		"code":          {authCode},
		"redirect_uri":  {redirectURI},
		"code_verifier": {codeVerifier},
		"client_id":     {cfg.U2MClientID},
	}
	if cfg.U2MClientSecret != "" {
		// Required for confidential OAuth apps (apps registered with a client secret)
		tokenPayload.Set("client_secret", cfg.U2MClientSecret)
	}

	resp, err := http.PostForm(tokenEndpoint, tokenPayload)
	if err != nil {
		return "", fmt.Errorf("token exchange HTTP request failed: %w", err)
	}
	defer resp.Body.Close()

	var tokenBody struct {
		AccessToken string `json:"access_token"`
		Error       string `json:"error"`
		ErrorDesc   string `json:"error_description"`
	}
	if decErr := json.NewDecoder(resp.Body).Decode(&tokenBody); decErr != nil {
		return "", fmt.Errorf("could not decode token response: %w", decErr)
	}
	if tokenBody.Error != "" {
		return "", fmt.Errorf("token exchange error: %s — %s", tokenBody.Error, tokenBody.ErrorDesc)
	}
	if tokenBody.AccessToken == "" {
		return "", fmt.Errorf("token response contained no access_token (HTTP %d)", resp.StatusCode)
	}

	return tokenBody.AccessToken, nil
}

// launchBrowser opens url in the default system browser on macOS, Linux, and Windows.
func launchBrowser(rawURL string) {
	switch runtime.GOOS {
	case "darwin":
		_ = exec.Command("open", rawURL).Start()
	case "linux":
		_ = exec.Command("xdg-open", rawURL).Start()
	case "windows":
		_ = exec.Command("rundll32", "url.dll,FileProtocolHandler", rawURL).Start()
	}
}

// ---- Retry helpers ----------------------------------------------------------

type backoffPolicy struct {
	MaxAttempts    int
	InitialDelay   time.Duration
	MaxDelay       time.Duration
	BackoffFactor  float64
}

func defaultBackoffPolicy() backoffPolicy {
	return backoffPolicy{
		MaxAttempts:   4,
		InitialDelay:  1 * time.Second,
		MaxDelay:      30 * time.Second,
		BackoffFactor: 2.0,
	}
}

// retryWithBackoff runs op up to p.MaxAttempts times, retrying only on
// transient API errors (HTTP 429 / 5xx) or known retryable SDK error codes.
func retryWithBackoff(ctx context.Context, p backoffPolicy, op func() error) error {
	delay := p.InitialDelay
	for attempt := 1; attempt <= p.MaxAttempts; attempt++ {
		err := op()
		if err == nil {
			return nil
		}
		if !isTransient(err) || attempt == p.MaxAttempts {
			return err
		}
		fmt.Printf("[pkona_gosdk] Transient error on attempt %d/%d, retrying in %v: %v\n",
			attempt, p.MaxAttempts, delay, err)
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(delay):
		}
		delay = time.Duration(float64(delay) * p.BackoffFactor)
		if delay > p.MaxDelay {
			delay = p.MaxDelay
		}
	}
	return nil
}

// isTransient returns true when an error is worth retrying.
func isTransient(err error) bool {
	var apiErr *apierr.APIError
	if errors.As(err, &apiErr) {
		switch apiErr.StatusCode {
		case 429, 500, 502, 503, 504:
			return true
		}
		switch apiErr.ErrorCode {
		case "TEMPORARILY_UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED":
			return true
		}
	}
	msg := err.Error()
	return strings.Contains(msg, "connection reset by peer") ||
		strings.Contains(msg, "i/o timeout")
}

// enrichAPIError annotates known HTTP status codes with actionable guidance.
func enrichAPIError(err error) error {
	if err == nil {
		return nil
	}
	var apiErr *apierr.APIError
	if !errors.As(err, &apiErr) {
		return err
	}
	switch apiErr.StatusCode {
	case 401:
		return fmt.Errorf("HTTP 401 Unauthorized — verify credentials for auth_type=%s: %w",
			"(check APP_AUTH_TYPE)", err)
	case 403:
		return fmt.Errorf("HTTP 403 Forbidden — the principal lacks required Unity Catalog privileges: %w", err)
	case 404:
		return fmt.Errorf("HTTP 404 Not Found — catalog or schema does not exist, or no access: %w", err)
	case 429:
		return fmt.Errorf("HTTP 429 Too Many Requests — will retry with backoff: %w", err)
	case 503:
		return fmt.Errorf("HTTP 503 Service Unavailable — will retry with backoff: %w", err)
	}
	return err
}

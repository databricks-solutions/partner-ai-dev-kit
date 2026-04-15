# ODBC Authentication Patterns

Complete authentication patterns for ODBC integrations with Databricks, commonly used by BI tools like Tableau, Power BI, and Excel.

## Driver

| Driver | Use Case | Download |
|--------|----------|----------|
| Databricks ODBC Driver (Simba) | BI tools, desktop apps | [Download](https://www.databricks.com/spark/odbc-drivers-download) |

---

## Common Connection Fields

| Field | Description | Example |
|-------|-------------|---------|
| `Host` | Databricks workspace hostname | `myworkspace.cloud.databricks.com` |
| `Port` | Connection port | `443` |
| `HTTPPath` | SQL Warehouse path | `/sql/1.0/warehouses/abc123` |
| `SSL` | Enable SSL | `1` |
| `ThriftTransport` | Transport mode | `2` (HTTP) |

---

## User-Agent Best Practices (Required)

### Format

```
<isv-name>_<product-name>/<product-version>
```

### DSN Configuration

```ini
UserAgentEntry=YourCompany_YourProduct/1.0.0
```

### Validation

```sql
SELECT event_time, user_agent, action_name
FROM system.access.audit
WHERE event_time > current_timestamp() - INTERVAL 1 HOUR
  AND lower(user_agent) LIKE '%yourcompany%'
ORDER BY event_time DESC;
```

---

## Auth Type 1: Personal Access Token (PAT)

**Use case**: Testing, development  
**Status**: Limited - not sufficient alone for validation

### DSN Configuration (Linux/Mac)

In `~/.odbc.ini` or `/etc/odbc.ini`:

```ini
[DatabricksPAT]
Driver=/opt/simba/spark/lib/64/libsparkodbc_sb64.so
Host=myworkspace.cloud.databricks.com
Port=443
HTTPPath=/sql/1.0/warehouses/abc123
SSL=1
ThriftTransport=2
AuthMech=3
UID=token
PWD=dapi...
UserAgentEntry=YourCompany_YourProduct/1.0.0
```

### DSN Configuration (Windows Registry)

```
[HKEY_CURRENT_USER\Software\ODBC\ODBC.INI\DatabricksPAT]
"Driver"="C:\\Program Files\\Simba Spark ODBC Driver\\lib\\64\\SparkODBC64.dll"
"Host"="myworkspace.cloud.databricks.com"
"Port"="443"
"HTTPPath"="/sql/1.0/warehouses/abc123"
"SSL"="1"
"ThriftTransport"="2"
"AuthMech"="3"
"UID"="token"
"PWD"="dapi..."
"UserAgentEntry"="YourCompany_YourProduct/1.0.0"
```

### Connection String (DSN-less)

```
Driver=/opt/simba/spark/lib/64/libsparkodbc_sb64.so;
Host=myworkspace.cloud.databricks.com;
Port=443;
HTTPPath=/sql/1.0/warehouses/abc123;
SSL=1;
ThriftTransport=2;
AuthMech=3;
UID=token;
PWD=dapi...;
UserAgentEntry=YourCompany_YourProduct/1.0.0;
```

### Python (pyodbc)

```python
import pyodbc

def connect_with_pat(host, http_path, token, user_agent):
    conn_str = (
        f"Driver={{Simba Spark ODBC Driver}};"
        f"Host={host};"
        f"Port=443;"
        f"HTTPPath={http_path};"
        f"SSL=1;"
        f"ThriftTransport=2;"
        f"AuthMech=3;"
        f"UID=token;"
        f"PWD={token};"
        f"UserAgentEntry={user_agent};"
    )
    
    return pyodbc.connect(conn_str)

# Usage
conn = connect_with_pat(
    host="myworkspace.cloud.databricks.com",
    http_path="/sql/1.0/warehouses/abc123",
    token="dapi...",
    user_agent="YourCompany_YourProduct/1.0.0"
)

cursor = conn.cursor()
cursor.execute("SELECT 1")
print(cursor.fetchall())
cursor.close()
conn.close()
```

### UI Fields

| Field | Type | Required | Validation |
|-------|------|----------|------------|
| Token | Password | Yes | Non-empty, starts with `dapi` |

---

## Auth Type 2: OAuth M2M (Client Credentials)

**Use case**: Automated jobs, service-to-service, production  
**Status**: Recommended for production

### DSN Configuration

```ini
[DatabricksOAuthM2M]
Driver=/opt/simba/spark/lib/64/libsparkodbc_sb64.so
Host=myworkspace.cloud.databricks.com
Port=443
HTTPPath=/sql/1.0/warehouses/abc123
SSL=1
ThriftTransport=2
AuthMech=11
Auth_Flow=1
OAuth2ClientId=<service-principal-uuid>
OAuth2Secret=<oauth-secret>
UserAgentEntry=YourCompany_YourProduct/1.0.0
```

### Connection String

```
Driver={Simba Spark ODBC Driver};
Host=myworkspace.cloud.databricks.com;
Port=443;
HTTPPath=/sql/1.0/warehouses/abc123;
SSL=1;
ThriftTransport=2;
AuthMech=11;
Auth_Flow=1;
OAuth2ClientId=<service-principal-uuid>;
OAuth2Secret=<oauth-secret>;
UserAgentEntry=YourCompany_YourProduct/1.0.0;
```

### Python (pyodbc)

```python
import pyodbc

def connect_with_oauth_m2m(host, http_path, client_id, client_secret, user_agent):
    conn_str = (
        f"Driver={{Simba Spark ODBC Driver}};"
        f"Host={host};"
        f"Port=443;"
        f"HTTPPath={http_path};"
        f"SSL=1;"
        f"ThriftTransport=2;"
        f"AuthMech=11;"
        f"Auth_Flow=1;"
        f"OAuth2ClientId={client_id};"
        f"OAuth2Secret={client_secret};"
        f"UserAgentEntry={user_agent};"
    )
    
    return pyodbc.connect(conn_str)

# Usage
conn = connect_with_oauth_m2m(
    host="myworkspace.cloud.databricks.com",
    http_path="/sql/1.0/warehouses/abc123",
    client_id="<service-principal-uuid>",
    client_secret="<oauth-secret>",
    user_agent="YourCompany_YourProduct/1.0.0"
)
```

### C# (.NET)

```csharp
using System.Data.Odbc;

public class DatabricksODBC
{
    public static OdbcConnection ConnectWithOAuthM2M(
        string host,
        string httpPath,
        string clientId,
        string clientSecret,
        string userAgent)
    {
        var connStr = $@"
            Driver={{Simba Spark ODBC Driver}};
            Host={host};
            Port=443;
            HTTPPath={httpPath};
            SSL=1;
            ThriftTransport=2;
            AuthMech=11;
            Auth_Flow=1;
            OAuth2ClientId={clientId};
            OAuth2Secret={clientSecret};
            UserAgentEntry={userAgent};
        ";
        
        var conn = new OdbcConnection(connStr);
        conn.Open();
        return conn;
    }
}

// Usage
var conn = DatabricksODBC.ConnectWithOAuthM2M(
    "myworkspace.cloud.databricks.com",
    "/sql/1.0/warehouses/abc123",
    "<service-principal-uuid>",
    "<oauth-secret>",
    "YourCompany_YourProduct/1.0.0"
);

using (var cmd = new OdbcCommand("SELECT 1", conn))
using (var reader = cmd.ExecuteReader())
{
    while (reader.Read())
    {
        Console.WriteLine(reader[0]);
    }
}
```

### UI Fields

| Field | Type | Required | Validation |
|-------|------|----------|------------|
| Client ID | Text | Yes | UUID format |
| Client Secret | Password | Yes | Non-empty |

---

## Auth Type 3: OAuth U2M (Browser-based)

**Use case**: Desktop apps, interactive user sessions  
**Status**: Supported for local applications

### DSN Configuration

```ini
[DatabricksOAuthU2M]
Driver=/opt/simba/spark/lib/64/libsparkodbc_sb64.so
Host=myworkspace.cloud.databricks.com
Port=443
HTTPPath=/sql/1.0/warehouses/abc123
SSL=1
ThriftTransport=2
AuthMech=11
Auth_Flow=2
TokenCachePassPhrase=<passphrase>
EnableTokenCache=1
UserAgentEntry=YourCompany_YourProduct/1.0.0
```

### Connection String

```
Driver={Simba Spark ODBC Driver};
Host=myworkspace.cloud.databricks.com;
Port=443;
HTTPPath=/sql/1.0/warehouses/abc123;
SSL=1;
ThriftTransport=2;
AuthMech=11;
Auth_Flow=2;
TokenCachePassPhrase=<passphrase>;
EnableTokenCache=1;
UserAgentEntry=YourCompany_YourProduct/1.0.0;
```

### UI Fields

| Field | Type | Required | Validation |
|-------|------|----------|------------|
| Cache Passphrase | Password | Yes | Min 8 characters |
| Enable Token Cache | Checkbox | No | Default: true |
| Redirect URL | Text | **No (optional)** | Only when your app implements U2M with a custom OAuth app. Omit for PAT, M2M, and driver built-in U2M flow. |

### Notes

- Opens browser for user authentication
- Automatically refreshes expired tokens
- Only works for desktop/local applications
- **Redirect URL** is configurable; default for local testing: `http://localhost:8080/callback`. Register in the Databricks OAuth app. U2M is app-implemented only (no CLI, no profile). Not used for PAT or M2M.

---

## Auth Type 4: OAuth Token Pass-through

**Use case**: When you already have an OAuth token  
**Status**: Supported

### DSN Configuration

```ini
[DatabricksOAuthToken]
Driver=/opt/simba/spark/lib/64/libsparkodbc_sb64.so
Host=myworkspace.cloud.databricks.com
Port=443
HTTPPath=/sql/1.0/warehouses/abc123
SSL=1
ThriftTransport=2
AuthMech=11
Auth_Flow=0
Auth_AccessToken=eyJ...
UserAgentEntry=YourCompany_YourProduct/1.0.0
```

### Connection String

```
Driver={Simba Spark ODBC Driver};
Host=myworkspace.cloud.databricks.com;
Port=443;
HTTPPath=/sql/1.0/warehouses/abc123;
SSL=1;
ThriftTransport=2;
AuthMech=11;
Auth_Flow=0;
Auth_AccessToken=eyJ...;
UserAgentEntry=YourCompany_YourProduct/1.0.0;
```

### UI Fields

| Field | Type | Required | Validation |
|-------|------|----------|------------|
| Access Token | Password | Yes | Valid JWT |

---

## BI Tool Configuration

### Tableau

1. Open Tableau Desktop
2. Connect → More → Databricks
3. Enter:
   - Server: `myworkspace.cloud.databricks.com`
   - HTTP Path: `/sql/1.0/warehouses/abc123`
   - Authentication: OAuth (or PAT for testing)
4. For partner telemetry, use ODBC connection with custom DSN

### Power BI

1. Get Data → Databricks
2. Enter:
   - Server Hostname: `myworkspace.cloud.databricks.com`
   - HTTP Path: `/sql/1.0/warehouses/abc123`
3. Authentication: Azure Active Directory or PAT
4. For partner telemetry, use ODBC data source with custom connection string

### Excel

1. Data → Get Data → From ODBC
2. Select your configured Databricks DSN
3. Enter credentials when prompted

---

## Connection Parameters Reference

### Authentication Parameters

| Parameter | Value | Description |
|-----------|-------|-------------|
| `AuthMech` | `3` | PAT authentication |
| `AuthMech` | `11` | OAuth authentication |
| `Auth_Flow` | `0` | Token pass-through |
| `Auth_Flow` | `1` | M2M (client credentials) |
| `Auth_Flow` | `2` | U2M (browser-based) |

### PAT Parameters

| Parameter | Value | Description |
|-----------|-------|-------------|
| `UID` | `token` | Fixed value |
| `PWD` | `dapi...` | Personal access token |

### OAuth M2M Parameters

| Parameter | Description |
|-----------|-------------|
| `OAuth2ClientId` | Service Principal UUID |
| `OAuth2Secret` | OAuth secret |

### OAuth U2M Parameters

| Parameter | Description |
|-----------|-------------|
| `TokenCachePassPhrase` | Encryption passphrase |
| `EnableTokenCache` | `0` or `1` |

### OAuth Token Parameters

| Parameter | Description |
|-----------|-------------|
| `Auth_AccessToken` | Pre-obtained OAuth token |

---

## Authentication Method Comparison

| Method | Production Ready | Secrets Required | Auto-Refresh | Use Case |
|--------|-----------------|------------------|--------------|----------|
| PAT | No | Yes (token) | No | Testing only |
| OAuth M2M | **Yes** | Yes (secret) | Yes | Automated/service |
| OAuth U2M | Yes | No | Yes | Desktop apps |
| OAuth Token | Yes | Yes (token) | No | Pre-obtained tokens |

---

## Troubleshooting

| Error | Cause | Solution |
|-------|-------|----------|
| `Driver not found` | Missing driver | Install ODBC driver |
| `Connection failed` | Network/host issues | Verify host and firewall |
| `Authentication failed` | Invalid credentials | Check token/secret |
| `Permission denied` | Missing access | Grant SQL Warehouse access |
| `SSL error` | Certificate issues | Update CA certificates |

---

## Driver Installation

### Linux

```bash
# Download driver from Databricks
# Extract and install
sudo dpkg -i simba-spark-odbc-*.deb  # Debian/Ubuntu
sudo rpm -i simba-spark-odbc-*.rpm    # RHEL/CentOS

# Configure driver
echo "[Simba Spark ODBC Driver]
Driver=/opt/simba/spark/lib/64/libsparkodbc_sb64.so" >> /etc/odbcinst.ini
```

### macOS

```bash
# Download and install driver
# Configure in /usr/local/etc/odbcinst.ini
```

### Windows

1. Download installer from Databricks
2. Run installer with admin privileges
3. Driver auto-registers in ODBC Data Source Administrator

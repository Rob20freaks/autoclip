# Remote AutoClip MCP

AutoClip keeps its existing stdio MCP transport and also exposes a Streamable HTTP endpoint at `/mcp` for remote MCP clients.

## Required deployment settings

Set these as Railway service variables (never commit actual credentials):

- `AUTOCLIP_REQUIRE_WEB_AUTH=true`: require HTTP Basic authentication for the web UI and all API routes except health checks and `/mcp`.
- `AUTOCLIP_WEB_AUTH_USERNAME`: a unique username.
- `AUTOCLIP_WEB_AUTH_PASSWORD`: a long, randomly generated password.
- `AUTOCLIP_MCP_BEARER_TOKEN`: an independent, randomly generated bearer token (at least 32 random bytes).
- `AUTOCLIP_MCP_ALLOWED_HOSTS`: exact public hostname allowlist, including the port wildcard, e.g. `your-service.up.railway.app:*`.

The remote MCP route fails closed with HTTP 503 until both the bearer token and a public host allowlist are configured. It accepts only `Authorization: Bearer <token>`. The remaining web/API surface requires HTTP Basic authentication when `AUTOCLIP_REQUIRE_WEB_AUTH=true`.

Health endpoints remain unauthenticated for Railway health checks. The MCP route uses Streamable HTTP, stateless request handling, and DNS-rebinding host validation. Browser origins are not allowed by default; native MCP clients do not need browser CORS.

## Gemini CLI (local stdio)

The existing local MCP server remains available and does not require a public domain. From the repository root, install the project dependencies and register the server with Gemini CLI:

```bash
gemini mcp add autoclip -- python -m backend.mcp_server
```

Run Gemini CLI from the AutoClip repository environment so it can import the `backend` package and access the configured media/data directories.

## Remote MCP clients

Once a Railway public domain and the required secrets are configured, use:

```
https://YOUR_PUBLIC_HOST/mcp
```

Configure the client to send the bearer token as an Authorization header. Do not paste the token into a public prompt, source file, or Git commit.

## Important

Do not attach a public domain or deploy this branch until the production authentication variables are set. A public AutoClip instance can access uploaded media, projects, model settings, and publishing integrations; keep the whole web/API surface protected, not just the MCP route.

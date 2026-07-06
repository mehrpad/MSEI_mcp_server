# 14 · Restrict who can use the server (username allowlist)

> Goal: only let a **fixed list of people** use the MCP server, and turn
> everyone else away — based on their **IDM username**.

By default the server uses an **allowlist**: it checks each request's username
against the mounted member list and returns **403 Forbidden** to anyone not on
it. If the list file is missing or empty, the server fails closed instead of
accepting everyone.

---

## ⚠️ First, understand how strong this is

The username comes from the **`X-User` header**, which each user types into their
own OpenCode config. It is **self-declared** — like a name tag, not a password.
So the allowlist:

- ✅ **blocks** anyone whose `X-User` isn't on the list — accidental users, people
  from other groups, anyone who doesn't know a valid IDM username; and
- ❌ does **not** stop a determined person on your subnet who sets `X-User` to a
  colleague's IDM username on purpose.

For this deployment that's usually fine, because it's **one layer on top of the
firewall** (only the MSEI subnet can reach the VM at all — [docs/06](06-run-mcp-server.md)).
Two layers: *you must be on the subnet* **and** *your username must be on the list*.

**If you need real enforcement** (unguessable per-user secrets, so nobody can
impersonate anyone), use **API-token auth** instead — [docs/10](10-api-token-auth.md).
The two can even be combined. Use the allowlist when you want a simple "these 23
people, nobody else" gate without handing out and managing secret tokens.

---

## What the list looks like

Any of these work as the source file:

- **The faculty CSV export** as-is — a header line then rows, with a **`Name`**
  column of IDM usernames (the `DisplayName,Name` file you already have):

  ```
  DisplayName,Name
  "Göken, Mathias",di23coxo
  "Monajem, Mehrpad",hu26hase
  ...
  ```
  The server reads only the `Name` column (real CSV parsing, so commas inside
  `"Last, First"` are handled correctly).

- **A plain text file**, one username per line (`#` comments and blank lines
  ignored):

  ```
  di23coxo
  hu26hase
  hoeppel
  ```

Matching is **case-insensitive**.

---

## Turn it on (VM)

1. **Put the list file on the VM.** If you already have `Mitglieder_detail.csv`
   in the repo folder, you're set (it stays out of git — it holds personal data).

2. **Mount it into the container.** `docker-compose.yml` does this by default:

   ```yaml
       - type: bind
         source: ${ALLOWED_USERS_HOST_FILE:-./Mitglieder_detail.csv}
         target: /config/allowed_users.csv
         read_only: true
         bind:
           create_host_path: false
   ```

3. **Point the server at it.** `.env.example` now sets this by default:

   ```dotenv
   ALLOWLIST_ENABLED=on
   ALLOWED_USERS_FILE=/config/allowed_users.csv
   # optional: also allow an admin username not in the CSV
   # ALLOWED_USERS=admin.ops
   ```

4. **Restart** (no rebuild needed — it's a mount + env change):

   ```bash
   docker compose up -d mcp
   docker compose logs mcp | grep -i allowlist
   ```

   You want the startup line to show the count, e.g.:

   ```
   ... | auth=open (IP + X-User) | allowlist=on (23 users)
   ```

---

## ‼️ Every user must set X-User to their IDM username

Once the allowlist is on, the friendly nicknames stop working. Each user edits
their OpenCode config so `X-User` is **exactly their IDM username** from the
`Name` column:

```json
  "mcp": {
    "msei-publications": {
      "type": "remote",
      "url": "http://10.76.33.35:8080/mcp",
      "enabled": true,
      "headers": { "X-User": "hu26hase" }
    }
  }
```

> Admins too. If your own client still sends `X-User: mehrpad`, change it to your
> IDM username (`hu26hase`) or you'll 403 yourself. Restart OpenCode after editing.

---

## Verify

From an allowed machine (or the VM), a request with a good username passes and a
bad one is refused:

```bash
# allowed → normal MCP response
curl -s -X POST http://localhost:8080/mcp -H "X-User: hu26hase" -H "Content-Type: application/json" -d '{}' -o /dev/null -w "%{http_code}\n"

# not on the list → 403
curl -s -X POST http://localhost:8080/mcp -H "X-User: nobody123" -o /dev/null -w "%{http_code}\n"
```

Denied attempts are logged so you can see who was turned away:

```bash
docker compose logs mcp | grep denied-user
# {"ts": "...", "ip": "10.131.233.7", "user": "nobody123", ... "auth": "denied-user"}
```

`/health` is **never** blocked, so monitoring keeps working.

---

## Add or remove people later

1. Edit the CSV/text file on the VM (add or delete a username).
2. `docker compose up -d mcp` (or `docker compose restart mcp`) to reload it.

That's it — no rebuild, no image change.

---

## Turn it off for maintenance

Set `ALLOWLIST_ENABLED=off` in `.env`, then `docker compose up -d mcp`. Leave it
on for normal operation.

---

⬅️ Back: [10 · API-token auth](10-api-token-auth.md)  ·
Related: [06 · Run the MCP server](06-run-mcp-server.md) · [07 · Connect OpenCode](07-connect-opencode.md)

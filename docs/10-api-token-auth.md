# 10 · Optional: API-token authentication

> **Advanced / optional.** By default the server is **open** on the private
> network: it trusts anyone who can reach it and identifies them by IP + the
> `X-User` name they declare. That's the right setup for a trusted faculty LAN.
>
> Turn this on if you want **real per-user accountability** — a token each person
> must present, so usernames can't simply be made up, and access can be revoked.

This is fully built in and **disabled until you set `MCP_AUTH_TOKENS_FILE` (or
`MCP_AUTH_TOKENS`)**. Nothing changes for existing users until you do.

---

## How it works

- You create one **token** per user and map it to their name.
- Each user puts their token in OpenCode as an `Authorization: Bearer <token>`
  header.
- The server checks every request: no/invalid token → `401 Unauthorized`; valid
  token → the request proceeds and is logged under that user's **mapped** name
  (not a self-declared one).
- `/health` stays open (so monitoring keeps working).

---

There are two ways to supply the tokens. **Recommended: the member CSV** — you
keep one file (names + tokens), the server reads it directly, and you hand each
person their own token. The inline `.env` list still works for a handful of users.

---

## Recommended — tokens from the member CSV

You have `Mitglieder_detail.csv` with `DisplayName,Name` (Name = IDM username).
Add a **`Token`** column and point the server at the file.

### Step 1 — Generate a token per person (on the VM)

```bash
python3 scripts/make-tokens.py            # defaults to Mitglieder_detail.csv
```

This adds a random `Token` to every row that doesn't have one yet. It's safe to
re-run — **existing tokens are kept**, only new people get one. Result:

```
DisplayName,Name,Token
"Monajem, Mehrpad",hu26hase,3f9c…（48 hex chars）
"Höppel, Heinz Werner",hoeppel,87be…
...
```

> 🔒 This file is now your **master key list**. It's git-ignored and the script
> sets it to `chmod 600`. Never commit it, never put it on a shared drive, and
> hand out tokens **one per person** — don't forward the whole file.

### Step 2 — Mount the CSV and enable it

In `docker-compose.yml`, under the `mcp` service `volumes:`, uncomment:

```yaml
    - ./Mitglieder_detail.csv:/config/members.csv:ro
```

In `.env`:

```dotenv
MCP_AUTH_TOKENS_FILE=/config/members.csv
```

Restart:

```bash
docker compose up -d mcp
docker compose logs mcp | grep -i auth      # auth=token (23 keys)
curl http://localhost:8080/health           # "auth": "token"
```

### Step 3 — Give each person their token

From the CSV, send each person **their own** `Token` value (privately). When you
install OpenCode for them, put it in the config (Step 3 below). To **add/remove**
people later: edit the CSV (add a row + re-run the script, or delete a row) then
`docker compose up -d mcp`.

---

## Alternative — inline tokens in `.env` (small groups)

### Step 1 — Generate tokens

```bash
openssl rand -hex 24        # run once per person
```

### Step 2 — Enable it in `.env`

Set `MCP_AUTH_TOKENS` to comma-separated `token=username` pairs:

```
MCP_AUTH_TOKENS=2f9a3c...e1=anna.k,7c3b88...90=ben.r
```

Restart the server:

```bash
docker compose up -d mcp
curl http://localhost:8080/health      # "auth": "token"
```

The startup log shows `auth=token (N keys)`. (If both `MCP_AUTH_TOKENS_FILE` and
`MCP_AUTH_TOKENS` are set, they merge; inline wins on conflicts.)

> Using the **second corpus** server too? It reads the same `.env`, so the same
> tokens work there. Restart it with `docker compose --profile second up -d`.

---

## Step 3 — Each user adds their token to OpenCode

In their `opencode.json`, add an `Authorization` header alongside (or instead of)
`X-User`:

```json
{
  "mcp": {
    "msei-publications": {
      "type": "remote",
      "url": "http://10.76.33.35:8080/mcp",
      "enabled": true,
      "headers": {
        "Authorization": "Bearer 2f9a3c...e1"
      }
    }
  }
}
```

That's the only change on the user side. (With tokens on, the audit log uses the
name mapped to the token, so `X-User` becomes optional.)

---

## Verify

```bash
# No token → rejected:
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8080/mcp
# → 401

# Valid token → accepted (you'll get an MCP protocol response, not 401):
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8080/mcp \
  -H "Authorization: Bearer 2f9a3c...e1"
# → 200 (or a normal MCP error, but NOT 401)
```

The audit log shows the mapped user and flags rejected attempts:

```json
{"ts":"...","ip":"10.12.0.42","user":"anna.k","path":"/mcp","auth":"token"}
{"ts":"...","ip":"10.12.0.99","user":"?","path":"/mcp","auth":"denied"}
```

---

## Member list as an Excel workbook (one tab per chair)

Instead of the CSV, the member list can be an Excel file (`Mitglieder.xlsx`)
with **one tab per group** — e.g. `WW1`, `WW2`, `WW3`. Every tab has the same
header row `DisplayName | Name | Token`; the tab name becomes the user's group
and appears as `"group"` in the audit log. A new chair = a new tab.

The server detects Excel by the file's content, so just point both settings at
the workbook and mount it (VM `docker-compose.override.yml`):

```yaml
services:
  mcp:
    environment:
      ALLOWED_USERS_FILE: /config/members.xlsx
      MCP_AUTH_TOKENS_FILE: /config/members.xlsx
    volumes:
      - ./Mitglieder.xlsx:/config/members.xlsx:ro
```

To add someone: type their DisplayName and Name on the right tab, leave Token
empty, then run `python3 scripts/make-tokens.py Mitglieder.xlsx` (fills every
empty Token on every tab, keeps existing ones), copy the file to the VM and
`docker compose restart mcp`. The Token column is formatted as text so Excel
never turns a token into a number.

---

## Managing the member list from the terminal (VM)

Everything below is done **on the VM**, in the repo folder
(`cd ~/MSEI_mcp_server`). The file is `Mitglieder_detail.csv` — the columns are
`DisplayName,Name,Token`.

### Look at the current list

```bash
# names + usernames only (never print the whole file into a shared screen —
# the Token column is secret). This shows just the first two columns:
cut -d, -f1,2 Mitglieder_detail.csv
```

### ➕ Add a new person

You only need their **display name** and **IDM username**. Two ways:

```bash
# 1) Append one row. Quote the DisplayName because it contains a comma.
echo '"Neumann, Lisa",xy99abcd' >> Mitglieder_detail.csv

# 2) Mint the token for the new row (existing tokens are left untouched):
python3 scripts/make-tokens.py

# 3) Reload the server so the new token is live:
docker compose up -d mcp
```

Editing by hand instead? Open it with `nano Mitglieder_detail.csv`, add the line,
save (`Ctrl+O`, `Enter`, `Ctrl+X`), then run steps 2–3.

> To add several people, paste multiple `"Last, First",username` lines, then run
> the script once — it fills every row that has no token.

### ➖ Remove a person (revoke access)

Delete their line, then restart. Their token stops working immediately.

```bash
# Remove by IDM username (here: xy99abcd). Makes a .bak backup first.
sed -i.bak '/,xy99abcd/d' Mitglieder_detail.csv
docker compose up -d mcp

# check they're gone, then remove the backup (it still holds their old token):
cut -d, -f1,2 Mitglieder_detail.csv
shred -u Mitglieder_detail.csv.bak   # or: rm Mitglieder_detail.csv.bak
```

Prefer to keep the person but kill only their key? Blank the token cell instead
of deleting the row (edit in `nano`, remove the hex after the last comma), then
`python3 scripts/make-tokens.py` to issue a fresh one and restart.

### 🔁 Rotate one person's token

```bash
nano Mitglieder_detail.csv          # delete the hex after the last comma on their row
python3 scripts/make-tokens.py      # mints a new token only for that row
docker compose up -d mcp            # activate
```

Give them the new token (old one is now dead).

---

## Download the CSV to your PC (to hand out the tokens)

The tokens live only on the VM. To read off each person's token and distribute
them, copy the file to your own computer with **`scp`** (secure copy over SSH).

**Windows (PowerShell)** — `scp` ships with Windows 10/11:

```powershell
# from YOUR PC. Replace root@… with how you SSH to the VM.
scp root@10.76.33.35:~/MSEI_mcp_server/Mitglieder_detail.csv "$env:USERPROFILE\Desktop\Mitglieder_detail.csv"
```

Behind the proxy / not on the office LAN? Use the same SSH path you already use to
reach the VM (VPN or jump host) — `scp` follows your `~/.ssh/config`. If you tunnel,
`scp -P <port> root@127.0.0.1:~/MSEI_mcp_server/Mitglieder_detail.csv .`

**macOS / Linux:**

```bash
scp root@10.76.33.35:~/MSEI_mcp_server/Mitglieder_detail.csv ~/Desktop/
```

Then open it in Excel: the `Token` column is each person's key. Send each person
**only their own** token (e.g. one short email each, or hand it over in person) —
do **not** forward the whole file to the group.

> 🔒 After you've handed out the keys, delete the copy from your PC (empty the
> Recycle Bin / Trash too). The authoritative secret list stays on the VM only.

---

## Managing inline tokens (`.env` method)

- **Add / revoke:** append or remove a `token=name` pair in `MCP_AUTH_TOKENS`, restart.
- **Rotate:** generate a new token (`openssl rand -hex 24`), swap it in, restart,
  give the user the new one.

---

## Important security note

Bearer tokens are sent in the request. Over plain `http://` on a trusted private
LAN that's acceptable. If this server is ever reachable over an **untrusted**
network, put it behind **TLS** (e.g. a Caddy reverse proxy terminating HTTPS) so
tokens aren't sent in the clear. Ask and this can be added to the compose stack.

---

## Turning it back off

Comment out / remove `MCP_AUTH_TOKENS` in `.env`, then `docker compose up -d mcp`.
The server returns to open (IP + `X-User`) mode.

---

⬅️ Back: [09 · Operations](09-operations-troubleshooting.md)  ·  🏠 [Overview](00-overview.md)

# powerbi-dax — A Claude Skill for Power BI / Fabric

Lets Claude query your Power BI semantic models with DAX, so you can ask natural-language questions and get answers from your real data.

```
You:    "What were our top 5 customers by revenue last quarter?"
Claude: [reads skill → introspects schema → writes DAX → executes → answers]
        "Your top 5 customers in Q1 2026 were: ..."
```

---

## What this is

A Claude Code skill. Drop it next to your project, and Claude (in VS Code or terminal) will use it whenever you ask a data question that needs your Power BI dataset.

## Requirements

- Python 3.9+
- A Power BI / Microsoft Fabric workspace with at least one semantic model you have access to
- An Entra ID (Azure AD) **public client** app registration with `Dataset.Read.All` delegated permission (steps below)
- Claude Code CLI (for VS Code usage) — install from https://docs.claude.com

## One-time setup

### 1. Clone this repo into your project

Recommended: put it under `.claude/skills/` so Claude Code auto-discovers it.

```bash
cd your-project
mkdir -p .claude/skills
cd .claude/skills
git clone <this-repo-url> powerbi-dax
cd powerbi-dax
```

### 2. Create an Entra ID app registration (one-time, ~5 min)

You need a "public client" app reg so device code flow works. If your tenant admin has already created one for Power BI use, skip to step 2c.

**2a. Create the app:**
1. Go to https://portal.azure.com → **Microsoft Entra ID** → **App registrations** → **New registration**
2. Name: `Claude PowerBI Skill` (or anything)
3. Supported account types: **Accounts in this organizational directory only**
4. Redirect URI: leave blank
5. Click **Register**
6. Copy the **Application (client) ID** and **Directory (tenant) ID** from the Overview page — you'll need these.

**2b. Enable public client flows:**
1. In the new app, go to **Authentication**
2. Scroll to **Advanced settings** → **Allow public client flows** → set to **Yes**
3. Save

**2c. Add Power BI permissions:**
1. Go to **API permissions** → **Add a permission** → **Power BI Service** → **Delegated permissions**
2. Check `Dataset.Read.All` (and `Workspace.Read.All` if you want to list workspaces)
3. Click **Add permissions**
4. Click **Grant admin consent** if you have admin rights, or ask your tenant admin to consent

**2d. Make sure you have access to the workspace** — in app.powerbi.com, you need at least Viewer access on the workspace whose dataset you're querying. Your user account drives all access; the app registration just brokers the auth flow.

### 3. Install Python dependencies

```bash
pip install -r requirements.txt
```

(Or `python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt` if you prefer a virtual env.)

### 4. Configure your credentials

```bash
cp .env.example .env
```

Edit `.env`:

```env
PBI_TENANT_ID=<your-tenant-id-from-step-2a>
PBI_CLIENT_ID=<your-client-id-from-step-2a>
# These are optional — defaults are baked in:
# PBI_WORKSPACE_ID=9d565c26-a49b-4449-8096-94c47b172bc0
# PBI_DATASET_ID=08a78a76-18f2-4c03-ac5e-1a434ba6b6b8
```

### 5. First-time login

Run any script to trigger device-code login:

```bash
python scripts/introspect_schema.py
```

You'll see something like:

```
To sign in, use a web browser to open https://microsoft.com/devicelogin
and enter the code ABCD-EFGH to authenticate.
```

Open the URL, enter the code, sign in with the same account you use for Power BI. The token caches to `~/.powerbi-dax/token_cache.bin` and reuses automatically. Refresh tokens keep you logged in for ~90 days.

---

## Using it from Claude Code in VS Code

Once installed under `.claude/skills/powerbi-dax/`, Claude Code will see the skill automatically. Just ask:

> What measures are defined in my sales model?

> Show me revenue by month for 2025.

> Top 10 products by unit volume last quarter.

Claude will load `SKILL.md`, run the right helper script, and answer.

## Using it from Claude.ai web

Web Claude **cannot directly query Power BI** — its sandbox has no network access to your tenant. What it can do:

- Help you write and refine DAX queries
- Interpret results you paste in
- Explain your schema if you upload the `.cache/schema.json` dump

For real querying, use Claude Code in VS Code (recommended) or your terminal.

## Troubleshooting

**"AADSTS65001: The user or administrator has not consented to use the application"**
→ Admin consent missing on the app registration. Step 2c.

**"AADSTS7000218: The request body must contain client_assertion or client_secret"**
→ Public client flows not enabled. Step 2b.

**"DatasetExecuteQueriesError: The query referenced object 'X' could not be found"**
→ Wrong table/column/measure name. Run `python scripts/introspect_schema.py` and check the exact names.

**"401 Unauthorized" after a while working fine**
→ Token expired. Delete `~/.powerbi-dax/token_cache.bin` and re-run any script to re-authenticate.

**"403 Forbidden"**
→ Your user doesn't have access to that workspace, or the dataset is from a workspace that requires a Premium/Fabric capacity for XMLA endpoint queries. Check workspace access in app.powerbi.com.

## Files

```
powerbi-dax/
├── SKILL.md                     # Claude's instructions
├── README.md                    # this file
├── .env.example                 # credential template
├── .gitignore                   # keeps secrets out of git
├── requirements.txt             # Python deps
└── scripts/
    ├── auth.py                  # device code flow + token cache
    ├── introspect_schema.py     # dump tables, columns, measures
    ├── query_dax.py             # execute DAX, return results
    └── list_workspaces.py       # discover what's available
```

## Security notes

- `.env` and `~/.powerbi-dax/token_cache.bin` are gitignored. **Never commit them.**
- The token cache is unencrypted by default. On shared machines, encrypt your home directory or move the cache to an encrypted volume and set `PBI_TOKEN_CACHE_PATH`.
- Permissions are tied to your user account — the skill can only see/query what you can see/query in Power BI.

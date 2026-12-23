# NWC on Google Cloud (free tier)

Infrastructure as code for running NWC on GCP. The AWS deployment
(`scripts/deploy/`, the Lambda handlers, Bedrock) is untouched; the code picks
the cloud through configuration:

| Setting | AWS | GCP (this stack) |
|---|---|---|
| `LLM_PROVIDER` | `bedrock` (default) | `anthropic` (Claude Haiku 5.5) |
| Secrets | `APP_ENV=production/staging` (Secrets Manager / SSM) | `APP_ENV=gcp`: Secret Manager values injected as environment variables |
| Scheduled work | Lambda + EventBridge | Cloud Run jobs + Cloud Scheduler, same handlers |
| Company save | (local only) | Cloud Storage bucket mounted into the board |

## What it creates

| Resource | Purpose | Free-tier fit |
|---|---|---|
| Artifact Registry `nwc` | the one container image | 0.5 GB free; a cleanup policy keeps the 2 newest images |
| Cloud Run service `nwc-board` | the dispatch board | scales to 0, max 1 instance, CPU only during requests |
| Cloud Run jobs `nwc-cargo-cycle`, `nwc-expiry`, `nwc-cargo-agent`, `nwc-flight-agent` | the old Lambda handlers | a few minutes of CPU a day |
| Cloud Scheduler (optional) | expiry daily, both agents every 6 h | 3 jobs per billing account are free; exactly 3 are scheduled |
| Cloud Storage bucket `<project>-nwc-company` | company save, with old versions as backups | 5 GB free in us-central1/us-east1/us-west1 |
| Secret Manager: 6 secrets | Anthropic key, Neo4j URI/user/password; the board's Navigraph client and login | 6 active versions free (one each) |
| Billing budget (optional) | e-mail at 50/90/100 % of `budget_amount` (in the billing account's currency) | free; it warns, it does not stop spending |

The board is **private**: nobody on the internet can open it (the repository
is public, so its URL would be guessable). You reach it through a local proxy
signed in as you.

Not free: the Claude API itself, billed per token by Anthropic (separate from
a Claude Pro plan). With Haiku 5.5 the two agents every 6 hours cost roughly
$1 a month; run by hand, a few cents.

## Steps

All commands run from the repository root in PowerShell.

### 1. Once: tools and sign-in

Terraform is needed (`winget install Hashicorp.Terraform`). gcloud is already
installed. A GCP project with a billing account linked is required.

```powershell
gcloud auth login
gcloud auth application-default login
gcloud config set project YOUR_PROJECT_ID
```

### 2. Base resources

Create `infra/gcp/terraform/terraform.tfvars` (git-ignored). Only
`project_id` is required; every other setting is described, with its
default, in `variables.tf`:

```
project_id      = "your-project-id"
billing_account = "XXXXXX-XXXXXX-XXXXXX" # optional: enables the budget alert
budget_amount   = 2                      # in the billing account's currency
image_tag       = ""                     # set in step 4
```

```powershell
terraform -chdir=infra/gcp/terraform init
terraform -chdir=infra/gcp/terraform apply
```

This enables the APIs and creates the registry, bucket, empty secrets and
service accounts. No services yet (`image_tag` is empty).

### 3. Build the image

```powershell
$repo = terraform -chdir=infra/gcp/terraform output -raw image_repository
gcloud builds submit --config infra/gcp/cloudbuild.yaml --substitutions "_IMAGE=${repo}:v1" .
```

Bump the tag (`v2`, `v3`, ...) on every rebuild.

### 4. Upload your company save (optional) and start the board

```powershell
$bucket = terraform -chdir=infra/gcp/terraform output -raw company_bucket
gcloud storage cp data/company/nwc_company.json "gs://$bucket/nwc_company.json"
```

Without it the board starts a new company. Set `image_tag = "v1"` in
`terraform.tfvars`, then `terraform -chdir=infra/gcp/terraform apply`.

Open the board. Once, in a PowerShell opened with **Run as administrator**
(gcloud lives under Program Files), install the proxy add-on:

```powershell
gcloud components install cloud-run-proxy
```

Then, in a normal terminal:

```powershell
gcloud run services proxy nwc-board --project nwc-virtual-airline --region us-central1 --port 8767
# or, for daily use: acars\start.cmd opens the board there and runs ACARS as well
```

and browse to http://localhost:8767 (Ctrl+C stops the proxy). Port 8767,
because 8766 is the local board's. The proxy only forwards: it prints
`http://127.0.0.1:8767 proxies to https://nwc-board-...run.app`, and every
click shows up in Cloud Run > nwc-board > Logs. Opening the `run.app`
address directly gives 403, because the board is private.

The cloud board and the local board each have their own copy of the save;
play on one of them, or copy the save across with `gcloud storage cp`.

If Terraform or client libraries warn about the "quota project", point
them at this project once:

```powershell
gcloud auth application-default set-quota-project nwc-virtual-airline
```

### 4a. Navigraph sign-in for SimBrief plans (optional)

Without it the cloud board opens SimBrief's dispatch form pre-filled, and you
press Generate there. With it the board generates the plans itself, like the
local board. The cloud board has **its own Navigraph login**, separate from
the one in your local `.env`: Navigraph replaces the refresh token on every
use, so the two boards can't share one.

1. Put the Navigraph client ID and secret (the same ones as in your `.env`)
   into the secret `nwc-navigraph-client`, as JSON, in the Cloud Console:
   Security > Secret Manager > `nwc-navigraph-client` > New version, value:

   ```json
   {"client_id": "...", "client_secret": "..."}
   ```

2. Open the cloud board and press **Sign in to Navigraph**. It shows a link
   to Navigraph's own sign-in page; approve NWC there. The board stores its
   login in `nwc-navigraph-token` itself and keeps it current: nobody copies
   a token, and it never reaches the browser.

If Navigraph ever refuses the login, the board falls back to the forms and
shows the sign-in button again. The board may only read these two secrets,
and add or destroy versions of `nwc-navigraph-token` (it keeps one).

### 5. The LLM agents and jobs (needs Neo4j)

1. Create an API key in the Claude Console (platform.claude.com, API keys; it
   has its own billing, separate from Claude Pro).
2. Put the values into Secret Manager in the Cloud Console (Security >
   Secret Manager > secret > New version): `nwc-anthropic-api-key`,
   `nwc-neo4j-uri`, `nwc-neo4j-user`, `nwc-neo4j-password`. Pasting them there
   keeps them out of the shell history and out of the Terraform state.
3. Set `deploy_jobs = true`, apply, then run a job by hand:

```powershell
gcloud run jobs execute nwc-expiry --region us-central1 --wait
gcloud run jobs execute nwc-cargo-agent --region us-central1 --wait
```

4. When they work, `enable_schedules = true` and apply again.

### Changing the model

`llm_model` and `llm_effort` in `terraform.tfvars` (default
`claude-haiku-5-5`, `medium`). A Gemini adapter is not built yet
(`LLM_PROVIDER=gemini` stops with a clear error).

### Removing it

`terraform -chdir=infra/gcp/terraform destroy`. The save bucket is protected
(`force_destroy = false`): download the save first, then empty the bucket.

## Files

- `terraform/`: the stack (`main.tf` base resources, `run.tf` services, jobs
  and schedules, `budget.tf`, `variables.tf`).
- `docker/Dockerfile`, `docker/requirements.txt`: the image.
- `docker/run.py`: entry point; `NWC_ROLE` picks the board or a job. The agent
  jobs start the MCP tool server inside the container, so no MCP endpoint is
  exposed.
- `terraform/tests/stack.tftest.hcl`: offline checks of what each switch
  creates (`terraform -chdir=infra/gcp/terraform test`, no GCP account needed).
- `cloudbuild.yaml`: builds the image in Cloud Build.
- `../../.gcloudignore`, `../../.dockerignore`: whitelist of what is uploaded
  for a build; `.env`, `*.pem` keys and saves never leave the machine.

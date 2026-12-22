# NWC on Google Cloud, sized for the free tier.
# Separate from the AWS deployment (scripts/deploy/), which is unchanged.

locals {
  services = [
    "run.googleapis.com",
    "artifactregistry.googleapis.com",
    "secretmanager.googleapis.com",
    "cloudbuild.googleapis.com",
    "cloudscheduler.googleapis.com",
    "storage.googleapis.com",
    "iam.googleapis.com",
    "billingbudgets.googleapis.com",
    "cloudresourcemanager.googleapis.com", # project lookup for the budget
  ]
  image = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.nwc.repository_id}/nwc:${var.image_tag}"

  # Secret Manager: 6 active secret versions are free; these use 4, and the
  # two Navigraph secrets below one each.
  secrets = {
    ANTHROPIC_API_KEY = "nwc-anthropic-api-key"
    NEO4J_URI         = "nwc-neo4j-uri"
    NEO4J_USER        = "nwc-neo4j-user"
    NEO4J_PASSWORD    = "nwc-neo4j-password"
  }
}

resource "google_project_service" "apis" {
  for_each           = toset(local.services)
  service            = each.value
  disable_on_destroy = false
}

# ── Container images (free: 0.5 GB) ─────────────────────────────────────────
resource "google_artifact_registry_repository" "nwc" {
  repository_id = "nwc"
  location      = var.region
  format        = "DOCKER"
  description   = "NWC images; only the 2 newest are kept to stay under 0.5 GB"

  cleanup_policy_dry_run = false
  cleanup_policies {
    id     = "keep-two-newest"
    action = "KEEP"
    most_recent_versions {
      keep_count = 2
    }
  }
  cleanup_policies {
    id     = "delete-the-rest"
    action = "DELETE"
    condition {
      tag_state = "ANY"
    }
  }
  depends_on = [google_project_service.apis]
}

# ── Company save file (free: 5 GB in a US region) ───────────────────────────
resource "google_storage_bucket" "company" {
  name                        = "${var.project_id}-nwc-company"
  location                    = upper(var.region)
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  # Keep a few old copies of the save as backups, then drop them.
  versioning {
    enabled = true
  }
  lifecycle_rule {
    condition {
      num_newer_versions = 10
      with_state         = "ARCHIVED"
    }
    action {
      type = "Delete"
    }
  }
  depends_on = [google_project_service.apis]
}

# ── Secrets: containers only. Values are added with gcloud, never in Terraform
#    (they would otherwise sit in the state file in plain text).
resource "google_secret_manager_secret" "app" {
  for_each  = local.secrets
  secret_id = each.value
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

# ── Identities ──────────────────────────────────────────────────────────────
resource "google_service_account" "runtime" {
  account_id   = "nwc-runtime"
  display_name = "NWC board and jobs"
  depends_on   = [google_project_service.apis]
}

resource "google_service_account" "scheduler" {
  account_id   = "nwc-scheduler"
  display_name = "NWC Cloud Scheduler caller"
  depends_on   = [google_project_service.apis]
}

resource "google_storage_bucket_iam_member" "runtime_company" {
  bucket = google_storage_bucket.company.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.runtime.email}"
}

resource "google_secret_manager_secret_iam_member" "runtime_secrets" {
  for_each  = google_secret_manager_secret.app
  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.runtime.email}"
}

# ── Navigraph login for the cloud board (src/integrations/navigraph_store.py)
#    nwc-navigraph-client: {"client_id": ..., "client_secret": ...}, added by
#    you with gcloud. nwc-navigraph-token: written only by the board (sign-in
#    on the page, then every rotation; older versions destroyed).
resource "google_secret_manager_secret" "navigraph" {
  for_each  = toset(["nwc-navigraph-client", "nwc-navigraph-token"])
  secret_id = each.value
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_iam_member" "runtime_navigraph_read" {
  for_each  = google_secret_manager_secret.navigraph
  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.runtime.email}"
}

# add, list and destroy versions: the token secret only
resource "google_secret_manager_secret_iam_member" "runtime_navigraph_token_write" {
  secret_id = google_secret_manager_secret.navigraph["nwc-navigraph-token"].id
  role      = "roles/secretmanager.secretVersionManager"
  member    = "serviceAccount:${google_service_account.runtime.email}"
}

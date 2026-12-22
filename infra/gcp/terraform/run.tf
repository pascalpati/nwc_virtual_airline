# Cloud Run: one image, picked per service/job by NWC_ROLE.
# Free tier: 180,000 vCPU-s, 360,000 GiB-s and 2M requests a month.
# Everything scales to zero and is billed only while handling work.

locals {
  have_image = var.image_tag != ""
  jobs = {
    cargo-cycle  = { role = "cargo-cycle", schedule = "0 0 */3 * *", llm = false }  # every 3 days
    expiry       = { role = "expiry", schedule = "0 0 * * *", llm = false }         # daily
    cargo-agent  = { role = "cargo-agent", schedule = "0 */6 * * *", llm = true }   # every 6 h
    flight-agent = { role = "flight-agent", schedule = "10 */6 * * *", llm = true } # 10 min later
  }
  # Cloud Scheduler: 3 jobs per billing account are free. The plain cargo
  # cycle and the LLM cargo agent do the same work, so only the agent is
  # scheduled by default.
  scheduled = toset(["expiry", "cargo-agent", "flight-agent"])
}

# ── Dispatch board ──────────────────────────────────────────────────────────
resource "google_cloud_run_v2_service" "board" {
  count               = local.have_image ? 1 : 0
  name                = "nwc-board"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  template {
    service_account                  = google_service_account.runtime.email
    execution_environment            = "EXECUTION_ENVIRONMENT_GEN2" # needed for the bucket mount
    max_instance_request_concurrency = 20
    scaling {
      min_instance_count = 0
      max_instance_count = 1 # one writer for the save file
    }
    containers {
      image = local.image
      env {
        name  = "NWC_ROLE"
        value = "board"
      }
      env {
        name  = "NWC_SAVE_FILE"
        value = "/mnt/company/nwc_company.json"
      }
      env {
        name  = "NWC_NAVIGRAPH_STORE" # Navigraph login in Secret Manager
        value = "secretmanager"
      }
      env {
        name  = "NWC_GCP_PROJECT"
        value = var.project_id
      }
      # The economy code imports the graph client, and src/config/secrets.py
      # requires these names at import time. The board never connects to
      # Neo4j, so it gets empty values instead of the real secrets.
      dynamic "env" {
        for_each = toset(["NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD"])
        content {
          name  = env.value
          value = ""
        }
      }
      resources {
        limits = {
          cpu    = "1"
          memory = "1Gi"
        }
        cpu_idle          = true # CPU only while a request runs
        startup_cpu_boost = false
      }
      volume_mounts {
        name       = "company"
        mount_path = "/mnt/company"
      }
    }
    volumes {
      name = "company"
      gcs {
        bucket    = google_storage_bucket.company.name
        read_only = false
      }
    }
  }
  depends_on = [google_storage_bucket_iam_member.runtime_company,
  google_secret_manager_secret_iam_member.runtime_navigraph_token_write]
}

resource "google_cloud_run_v2_service_iam_member" "board_public" {
  count    = local.have_image && var.board_public ? 1 : 0
  name     = google_cloud_run_v2_service.board[0].name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# ── Jobs (the AWS Lambda handlers, unchanged) ───────────────────────────────
resource "google_cloud_run_v2_job" "jobs" {
  for_each            = local.have_image && var.deploy_jobs ? local.jobs : {}
  name                = "nwc-${each.key}"
  location            = var.region
  deletion_protection = false

  template {
    task_count = 1
    template {
      service_account = google_service_account.runtime.email
      max_retries     = 0
      timeout         = "900s"
      containers {
        image = local.image
        env {
          name  = "NWC_ROLE"
          value = each.value.role
        }
        env {
          name  = "APP_ENV"
          value = "gcp" # src/config/secrets.py reads plain environment variables
        }
        env {
          name  = "LLM_PROVIDER"
          value = "anthropic"
        }
        env {
          name  = "LLM_MODEL"
          value = var.llm_model
        }
        env {
          name  = "LLM_EFFORT"
          value = var.llm_effort
        }
        dynamic "env" {
          for_each = { for k, v in local.secrets : k => v if each.value.llm || k != "ANTHROPIC_API_KEY" }
          content {
            name = env.key
            value_source {
              secret_key_ref {
                secret  = google_secret_manager_secret.app[env.key].secret_id
                version = "latest"
              }
            }
          }
        }
        resources {
          limits = {
            cpu    = "1"
            memory = "1Gi"
          }
        }
      }
    }
  }
  depends_on = [google_secret_manager_secret_iam_member.runtime_secrets]
}

# ── Schedules ───────────────────────────────────────────────────────────────
resource "google_cloud_run_v2_job_iam_member" "scheduler_runs" {
  for_each = local.have_image && var.deploy_jobs && var.enable_schedules ? local.scheduled : toset([])
  name     = google_cloud_run_v2_job.jobs[each.key].name
  location = var.region
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.scheduler.email}"
}

resource "google_cloud_scheduler_job" "jobs" {
  for_each  = local.have_image && var.deploy_jobs && var.enable_schedules ? local.scheduled : toset([])
  name      = "nwc-${each.key}"
  region    = var.region
  schedule  = local.jobs[each.key].schedule
  time_zone = "Etc/UTC"

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.project_id}/locations/${var.region}/jobs/${google_cloud_run_v2_job.jobs[each.key].name}:run"
    oauth_token {
      service_account_email = google_service_account.scheduler.email
    }
  }
  depends_on = [google_cloud_run_v2_job_iam_member.scheduler_runs]
}

# Offline checks of what each switch creates: `terraform test` (no GCP
# account needed; the Google provider is mocked).
mock_provider "google" {
  mock_data "google_project" {
    defaults = { number = "123456789" }
  }
}

variables {
  project_id = "nwc-test"
}

run "base_only_without_image" {
  command = plan
  variables {
    billing_account = "" # terraform.tfvars may set one
    image_tag       = ""
  }
  assert {
    condition     = length(google_cloud_run_v2_service.board) == 0 && length(google_cloud_run_v2_job.jobs) == 0
    error_message = "Nothing should run before an image exists."
  }
  assert {
    condition     = length(google_secret_manager_secret.app) == 4 && length(google_billing_budget.nwc) == 0
    error_message = "Expected 4 secrets and no budget without a billing account."
  }
}

run "board_private_by_default" {
  command = plan
  variables {
    image_tag   = "v1"
    deploy_jobs = false
  }
  assert {
    condition     = length(google_cloud_run_v2_service.board) == 1 && length(google_cloud_run_v2_service_iam_member.board_public) == 0
    error_message = "Board should exist and stay private."
  }
  assert {
    condition     = google_cloud_run_v2_service.board[0].template[0].scaling[0].max_instance_count == 1
    error_message = "Board must run at most one instance (one writer for the save)."
  }
  assert {
    condition     = length(google_cloud_run_v2_job.jobs) == 0
    error_message = "Jobs need deploy_jobs = true."
  }
}

run "jobs_and_three_free_schedules" {
  command = plan
  variables {
    image_tag        = "v1"
    deploy_jobs      = true
    enable_schedules = true
    billing_account  = "000000-000000-000000"
  }
  assert {
    condition     = length(google_cloud_run_v2_job.jobs) == 4 && length(google_cloud_scheduler_job.jobs) == 3
    error_message = "Expected 4 jobs and exactly 3 (free) schedules."
  }
  assert {
    condition     = length([for e in google_cloud_run_v2_job.jobs["expiry"].template[0].template[0].containers[0].env : e if e.name == "ANTHROPIC_API_KEY"]) == 0
    error_message = "Only the LLM agents should get the Anthropic key."
  }
  assert {
    condition     = length([for e in google_cloud_run_v2_job.jobs["cargo-agent"].template[0].template[0].containers[0].env : e if e.name == "ANTHROPIC_API_KEY"]) == 1
    error_message = "The cargo agent needs the Anthropic key."
  }
  assert {
    condition     = length(google_billing_budget.nwc) == 1
    error_message = "Budget should exist with a billing account."
  }
}

run "region_outside_free_tier_rejected" {
  command = plan
  variables {
    region = "europe-west2"
  }
  expect_failures = [var.region]
}

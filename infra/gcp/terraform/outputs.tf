output "image_repository" {
  description = "Push the image here (tag it, then set image_tag)."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.nwc.repository_id}/nwc"
}

output "company_bucket" {
  value = google_storage_bucket.company.name
}

output "board_url" {
  description = "Private unless board_public = true: open it through `gcloud run services proxy nwc-board`."
  value       = local.have_image ? google_cloud_run_v2_service.board[0].uri : "(no image yet)"
}

output "secrets_to_fill" {
  value = [for s in google_secret_manager_secret.app : s.secret_id]
}

output "jobs" {
  value = [for j in google_cloud_run_v2_job.jobs : j.name]
}

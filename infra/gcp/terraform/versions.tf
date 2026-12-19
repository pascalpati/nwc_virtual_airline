terraform {
  required_version = ">= 1.6"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
  # The billing-budget API bills its quota to a project, not to the user.
  user_project_override = true
  billing_project       = var.project_id
}

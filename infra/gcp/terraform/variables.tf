variable "project_id" {
  description = "GCP project id, e.g. nwc-virtual-airline"
  type        = string
}

variable "region" {
  description = "Must be us-central1, us-east1 or us-west1 for the Cloud Storage free tier."
  type        = string
  default     = "us-central1"
  validation {
    condition     = contains(["us-central1", "us-east1", "us-west1"], var.region)
    error_message = "Use us-central1, us-east1 or us-west1: other regions fall outside the free tier."
  }
}

variable "image_tag" {
  description = "Tag of the pushed nwc image. Leave empty on the first apply: services and jobs are created only once an image exists."
  type        = string
  default     = ""
}

variable "deploy_jobs" {
  description = "Create the scheduled jobs (cargo cycle, expiry, LLM agents). Needs the Neo4j and Anthropic secrets filled in first."
  type        = bool
  default     = false
}

variable "enable_schedules" {
  description = "Run the jobs on Cloud Scheduler. Off by default; run them by hand until Neo4j is back."
  type        = bool
  default     = false
}

variable "board_public" {
  description = "Let anyone on the internet open the dispatch board. Keep false: you reach it with `gcloud run services proxy`."
  type        = bool
  default     = false
}

variable "llm_model" {
  description = "Model the LLM agents use."
  type        = string
  default     = "claude-haiku-5-5"
}

variable "llm_effort" {
  description = "low, medium or high: thinking depth of the agents."
  type        = string
  default     = "medium"
}

variable "billing_account" {
  description = "Billing account id (XXXXXX-XXXXXX-XXXXXX) for the budget alert. Empty skips the budget."
  type        = string
  default     = ""
}

variable "budget_amount" {
  description = "Monthly budget, in the billing account's currency (GBP, USD, ...), that triggers e-mail alerts at 50/90/100 percent. Alerts only: Google does not stop spending."
  type        = number
  default     = 2
}

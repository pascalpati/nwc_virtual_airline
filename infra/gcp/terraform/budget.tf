# Budget alert: e-mails the billing admins at 50, 90 and 100 percent.
# It does NOT cap spending; it is the early warning if something leaves the
# free tier.
resource "google_billing_budget" "nwc" {
  count           = var.billing_account == "" ? 0 : 1
  billing_account = var.billing_account
  display_name    = "NWC monthly budget"

  budget_filter {
    projects = ["projects/${data.google_project.this.number}"]
  }
  # No currency_code: Google uses the billing account's own currency
  # (a budget in any other currency is rejected).
  amount {
    specified_amount {
      units = tostring(var.budget_amount)
    }
  }
  threshold_rules {
    threshold_percent = 0.5
  }
  threshold_rules {
    threshold_percent = 0.9
  }
  threshold_rules {
    threshold_percent = 1.0
  }
  depends_on = [google_project_service.apis]
}

data "google_project" "this" {
  project_id = var.project_id
  # Read only after the Cloud Resource Manager API is on (new projects lack it).
  depends_on = [google_project_service.apis]
}

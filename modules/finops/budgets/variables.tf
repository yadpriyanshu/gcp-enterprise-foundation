variable "billing_account_id" {
  description = "Billing account that the budget belongs to."
  type        = string
}

variable "organization_id" {
  description = "Only spending of this organization counts."
  type        = string
}

variable "project_id" {
  description = "Project that holds the email addresses."
  type        = string
}

variable "name" {
  description = "Name shown in the budget emails."
  type        = string

  validation {
    condition     = length(var.name) <= 60
    error_message = "Google allows at most 60 characters."
  }
}

variable "amount" {
  description = "Monthly amount in whole units of the currency."
  type        = number

  validation {
    condition     = var.amount >= 1 && floor(var.amount) == var.amount
    error_message = "The amount must be a whole number of at least 1."
  }
}

variable "currency" {
  description = "Currency of the billing account, such as INR. Google refuses any other."
  type        = string
}

variable "thresholds" {
  description = "Shares of the amount at which to send an email, such as 0.5 for half."
  type        = list(number)

  validation {
    condition     = length(var.thresholds) > 0
    error_message = "Without a threshold the budget would tell nobody."
  }
}

variable "emails" {
  description = "Addresses to tell in addition to the billing account's administrators and users."
  type        = set(string)
  default     = []

  validation {
    condition     = length(var.emails) <= 5
    error_message = "Google allows at most five addresses per budget."
  }
}

variable "labels" {
  description = "Labels for the email addresses."
  type        = map(string)
  default     = {}
}

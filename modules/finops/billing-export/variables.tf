variable "project_id" {
  description = "Project that holds the dataset. It must be paid from the billing account being exported."
  type        = string
}

variable "dataset_id" {
  description = "Name of the dataset."
  type        = string
  default     = "billing_export"
}

variable "location" {
  description = "Region that Google supports for billing export. It can never change."
  type        = string
}

variable "labels" {
  description = "Labels for the dataset."
  type        = map(string)
  default     = {}
}

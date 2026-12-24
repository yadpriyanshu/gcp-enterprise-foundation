output "folder_ids" {
  description = "Numeric folder ID by folder key."
  value       = { for key, folder in merge(google_folder.top, google_folder.nested) : key => folder.folder_id }
}

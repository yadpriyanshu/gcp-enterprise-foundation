output "scopes" {
  description = "Folder or project of each grant."
  value = merge(
    { for key, grant in google_folder_iam_member.this : key => grant.folder },
    { for key, grant in google_project_iam_member.this : key => grant.project },
  )
}

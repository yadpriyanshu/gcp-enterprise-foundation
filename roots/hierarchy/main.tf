# Stage 2: the folders every later stage builds on. The bootstrap folder is not here,
# because no pipeline may manage it.
module "hierarchy" {
  source = "../../modules/organization-hierarchy"

  organization_id = var.customer.spec.organization.organization_id
  folders = merge(
    { for key, name in var.customer.spec.hierarchy.display_names : key => { display_name = name, parent = null } },
    var.customer.spec.hierarchy.additional_folders,
  )
}

# Folders that already exist are taken over as they are, instead of being created again. A
# folder must already sit under the parent that customer.yaml names: this pipeline may not
# move folders.
locals {
  existing = merge(
    { for key, id in var.customer.spec.hierarchy.existing_folder_ids : key => { id = id, nested = false } },
    { for key, folder in var.customer.spec.hierarchy.additional_folders : key => { id = folder.existing_folder_id, nested = folder.parent != null } if folder.existing_folder_id != null },
  )
}

import {
  for_each = { for key, folder in local.existing : key => folder.id if !folder.nested }
  to       = module.hierarchy.google_folder.top[each.key]
  id       = "folders/${each.value}"
}

import {
  for_each = { for key, folder in local.existing : key => folder.id if folder.nested }
  to       = module.hierarchy.google_folder.nested[each.key]
  id       = "folders/${each.value}"
}

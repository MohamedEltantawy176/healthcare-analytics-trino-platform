variable "subscription_id" {
  description = "Azure subscription ID (not a password)."
  type        = string
}

variable "location" {
  type    = string
  default = "germanywestcentral"
}

variable "name_prefix" {
  type    = string
  default = "healthcare-lab"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,19}$", var.name_prefix))
    error_message = "Use 3-20 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "vault_name" {
  description = "Globally unique Key Vault name; choose a different name if already taken."
  type        = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,22}[a-z0-9]$", var.vault_name)) && !strcontains(var.vault_name, "--")
    error_message = "Use a valid 3-24 character Azure Key Vault name."
  }
}

variable "allowed_ssh_cidr" {
  description = "Your current public IPv4 address with /32, not a private LAN address."
  type        = string
  validation {
    condition     = can(cidrnetmask(var.allowed_ssh_cidr)) && endswith(var.allowed_ssh_cidr, "/32")
    error_message = "Only a single IPv4 address (/32) is allowed."
  }
}

variable "ssh_public_key_path" {
  type    = string
  default = "~/.ssh/healthcare_azure.pub"
}

variable "vm_size" {
  description = "Example 4 vCPU/16 GiB size. Check regional availability and cost first."
  type        = string
  default     = "Standard_D4as_v5"
}

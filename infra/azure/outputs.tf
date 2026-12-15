output "resource_group" {
  value = azurerm_resource_group.lab.name
}

output "vm_name" {
  value = azurerm_linux_virtual_machine.app.name
}

output "public_ip" {
  value = azurerm_public_ip.app.ip_address
}

output "vault_name" {
  value = azurerm_key_vault.lab.name
}

output "ssh_command" {
  value = "ssh -i ${trimsuffix(var.ssh_public_key_path, ".pub")} azureuser@${azurerm_public_ip.app.ip_address}"
}

output "scanner_private_ip" {
  description = "Private IP cua may Audit Scanner (khong co IP cong khai)"
  value       = aws_instance.scanner.private_ip
}

output "primary_private_ip" {
  description = "Private IP cua may PostgreSQL Primary"
  value       = aws_instance.primary.private_ip
}

output "standby_private_ip" {
  description = "Private IP cua may PostgreSQL Standby"
  value       = aws_instance.standby.private_ip
}

variable "aws_region" {
  description = "AWS region for Lab 3 serverless resources"
  type        = string
  default     = "eu-north-1"
}

variable "project_prefix" {
  description = "Prefix for naming Lab 3 resources"
  type        = string
  default     = "iot-lab3"
}
variable "db_username" {
  type    = string
  default = "iotadmin"
}

variable "db_password" {
  type      = string
  sensitive = true
}

variable "db_name" {
  type    = string
  default = "iot"
}

# Необов'язково: твоя IP-адреса, щоб підключитись до бази й показати дані
variable "my_ip" {
  type    = string
  default = ""
}
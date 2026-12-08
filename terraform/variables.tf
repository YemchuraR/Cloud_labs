variable "region" {
  type    = string
  default = "eu-north-1"
}

variable "db_username" {
  type    = string
  default = "bankadmin"
}

variable "db_password" {
  type      = string
  sensitive = true
}

variable "db_name" {
  type    = string
  default = "online_banking"
}

variable "image_tag" {
  type    = string
  default = "v1"
}

# Optional: your IP address, to connect to the DB directly and show the data
variable "my_ip" {
  type    = string
  default = ""
}
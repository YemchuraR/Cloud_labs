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
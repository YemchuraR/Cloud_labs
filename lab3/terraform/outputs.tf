output "ingest_url" {
  description = "Public HTTP endpoint for sending sensor measurements"
  value       = "${aws_apigatewayv2_api.iot.api_endpoint}/measurements"
}

output "api_key" {
  description = "API key expected in x-api-key header"
  value       = random_password.api_key.result
  sensitive   = true
}

output "sqs_queue_url" {
  description = "URL of the SQS telemetry queue"
  value       = aws_sqs_queue.telemetry.url
}
output "db_endpoint" {
  value = aws_db_instance.iot.address
}

output "dlq_url" {
  value = aws_sqs_queue.dlq.url
}
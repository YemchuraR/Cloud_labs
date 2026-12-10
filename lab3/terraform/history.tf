data "archive_file" "history_zip" {
  type        = "zip"
  source_dir  = "${path.module}/../functions/build/history"
  output_path = "${path.module}/.build/history.zip"
}

resource "aws_iam_role" "history" {
  name               = "${var.project_prefix}-history-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "history_vpc" {
  role       = aws_iam_role.history.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_cloudwatch_log_group" "history" {
  name              = "/aws/lambda/${var.project_prefix}-history"
  retention_in_days = 7
}

resource "aws_lambda_function" "history" {
  function_name    = "${var.project_prefix}-history"
  role             = aws_iam_role.history.arn
  handler          = "handler.lambda_handler"
  runtime          = "python3.12"
  filename         = data.archive_file.history_zip.output_path
  source_code_hash = data.archive_file.history_zip.output_base64sha256
  memory_size      = 256
  timeout          = 15

  vpc_config {
    subnet_ids         = data.aws_subnets.default.ids
    security_group_ids = [aws_security_group.processor.id]
  }

  environment {
    variables = {
      API_KEY     = random_password.api_key.result
      DB_HOST     = aws_db_instance.iot.address
      DB_PORT     = "3306"
      DB_NAME     = var.db_name
      DB_USER     = var.db_username
      DB_PASSWORD = var.db_password
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.history,
    aws_iam_role_policy_attachment.history_vpc,
  ]
}

resource "aws_apigatewayv2_integration" "history" {
  api_id                 = aws_apigatewayv2_api.iot.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.history.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "get_history" {
  api_id    = aws_apigatewayv2_api.iot.id
  route_key = "GET /sensors/{sensor_id}/history"
  target    = "integrations/${aws_apigatewayv2_integration.history.id}"
}

resource "aws_lambda_permission" "apigw_history" {
  statement_id  = "AllowExecutionFromAPIGatewayHistory"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.history.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.iot.execution_arn}/*/*"
}

output "history_url" {
  description = "Base URL of the history endpoint; replace {sensor_id} with a sensor id"
  value       = "${aws_apigatewayv2_api.iot.api_endpoint}/sensors/{sensor_id}/history"
}

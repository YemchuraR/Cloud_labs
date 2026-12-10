data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

#  Черга недоставлених повідомлень 
resource "aws_sqs_queue" "dlq" {
  name                      = "${var.project_prefix}-telemetry-dlq"
  message_retention_seconds = 1209600
}

#  Мережа 
resource "aws_security_group" "processor" {
  name        = "${var.project_prefix}-processor-sg"
  description = "Processor Lambda"
  vpc_id      = data.aws_vpc.default.id
}

resource "aws_vpc_security_group_egress_rule" "processor_all" {
  security_group_id = aws_security_group.processor.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_security_group" "db" {
  name        = "${var.project_prefix}-db-sg"
  description = "MySQL access for Lab 3"
  vpc_id      = data.aws_vpc.default.id
}

resource "aws_vpc_security_group_ingress_rule" "db_from_processor" {
  security_group_id            = aws_security_group.db.id
  referenced_security_group_id = aws_security_group.processor.id
  ip_protocol                  = "tcp"
  from_port                    = 3306
  to_port                      = 3306
}

resource "aws_vpc_security_group_ingress_rule" "db_from_my_ip" {
  count             = var.my_ip == "" ? 0 : 1
  security_group_id = aws_security_group.db.id
  cidr_ipv4         = "${var.my_ip}/32"
  ip_protocol       = "tcp"
  from_port         = 3306
  to_port           = 3306
}

#  Керована база MySQL 
resource "aws_db_subnet_group" "iot" {
  name       = "${var.project_prefix}-db-subnets"
  subnet_ids = data.aws_subnets.default.ids
}

resource "aws_db_instance" "iot" {
  identifier              = "${var.project_prefix}-mysql"
  engine                  = "mysql"
  engine_version          = "8.0"
  instance_class          = "db.t3.micro"
  allocated_storage       = 20
  db_name                 = var.db_name
  username                = var.db_username
  password                = var.db_password
  db_subnet_group_name    = aws_db_subnet_group.iot.name
  vpc_security_group_ids  = [aws_security_group.db.id]
  publicly_accessible     = var.my_ip != ""
  skip_final_snapshot     = true
  backup_retention_period = 1
  apply_immediately       = true
}

#  IAM 
resource "aws_iam_role" "processor" {
  name               = "${var.project_prefix}-processor-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

# Логи і мережеві інтерфейси для Lambda у VPC
resource "aws_iam_role_policy_attachment" "processor_vpc" {
  role       = aws_iam_role.processor.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

# Читання і видалення повідомлень лише з нашої черги
data "aws_iam_policy_document" "processor_sqs" {
  statement {
    actions   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
    resources = [aws_sqs_queue.telemetry.arn]
  }
}

resource "aws_iam_role_policy" "processor_sqs" {
  name   = "${var.project_prefix}-processor-sqs"
  role   = aws_iam_role.processor.id
  policy = data.aws_iam_policy_document.processor_sqs.json
}

#  Функція 
data "archive_file" "processor_zip" {
  type        = "zip"
  source_dir  = "${path.module}/../functions/build/processor"
  output_path = "${path.module}/.build/processor.zip"
}

resource "aws_cloudwatch_log_group" "processor" {
  name              = "/aws/lambda/${var.project_prefix}-processor"
  retention_in_days = 7
}

resource "aws_lambda_function" "processor" {
  function_name    = "${var.project_prefix}-processor"
  role             = aws_iam_role.processor.arn
  handler          = "handler.lambda_handler"
  runtime          = "python3.12"
  filename         = data.archive_file.processor_zip.output_path
  source_code_hash = data.archive_file.processor_zip.output_base64sha256
  memory_size      = 256
  timeout          = 20

  vpc_config {
    subnet_ids         = data.aws_subnets.default.ids
    security_group_ids = [aws_security_group.processor.id]
  }

  environment {
    variables = {
      DB_HOST     = aws_db_instance.iot.address
      DB_PORT     = "3306"
      DB_NAME     = var.db_name
      DB_USER     = var.db_username
      DB_PASSWORD = var.db_password
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.processor,
    aws_iam_role_policy_attachment.processor_vpc,
    aws_iam_role_policy.processor_sqs,
  ]
}

#  Тригер від черги 
resource "aws_lambda_event_source_mapping" "processor" {
  event_source_arn                   = aws_sqs_queue.telemetry.arn
  function_name                      = aws_lambda_function.processor.arn
  batch_size                         = 10
  maximum_batching_window_in_seconds = 1
  function_response_types            = ["ReportBatchItemFailures"]

  scaling_config {
    maximum_concurrency = 2
  }
}
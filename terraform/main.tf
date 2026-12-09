terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.region
}

data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

locals {
  project_root = abspath("${path.module}/..")
  registry     = split("/", aws_ecr_repository.app.repository_url)[0]
  image        = "${aws_ecr_repository.app.repository_url}:${var.image_tag}"
}


resource "aws_ecr_repository" "app" {
  name         = "bank-api"
  force_delete = true # щоб terraform destroy видаляв реєстр разом з образами
}

# Збірка і пуш образу локальним Docker (потрібен запущений Docker Desktop)
resource "terraform_data" "image" {
  triggers_replace = [var.image_tag, aws_ecr_repository.app.repository_url]

  provisioner "local-exec" {
    interpreter = ["PowerShell", "-Command"]
    command     = <<-EOT
      $pw = aws ecr get-login-password --region ${var.region}
      if ($LASTEXITCODE -ne 0) { exit 1 }
      docker login --username AWS --password $pw ${local.registry}
      if ($LASTEXITCODE -ne 0) { exit 1 }
      docker build --platform linux/amd64 -t ${local.image} "${local.project_root}"
      if ($LASTEXITCODE -ne 0) { exit 1 }
      docker push ${local.image}
      if ($LASTEXITCODE -ne 0) { exit 1 }
    EOT
  }
}

# ---------- Мережеві правила ----------
resource "aws_security_group" "app" {
  name        = "bank-app-sg"
  description = "Allow HTTP 8080 to the app"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    from_port       = 8080
    to_port         = 8080
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "db" {
  name        = "bank-db-sg"
  description = "MySQL access from the app"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    from_port       = 3306
    to_port         = 3306
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }

  dynamic "ingress" {
    for_each = var.my_ip == "" ? [] : [1]
    content {
      from_port   = 3306
      to_port     = 3306
      protocol    = "tcp"
      cidr_blocks = ["${var.my_ip}/32"]
    }
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# ---------- Керована база MySQL ----------
resource "aws_db_subnet_group" "db" {
  name       = "bank-db-subnets"
  subnet_ids = data.aws_subnets.default.ids
}

resource "aws_db_instance" "db" {
  identifier              = "bank-mysql"
  engine                  = "mysql"
  engine_version          = "8.0"
  instance_class          = "db.t3.micro"
  allocated_storage       = 20
  db_name                 = var.db_name
  username                = var.db_username
  password                = var.db_password
  db_subnet_group_name    = aws_db_subnet_group.db.name
  vpc_security_group_ids  = [aws_security_group.db.id]
  publicly_accessible     = var.my_ip != ""
  skip_final_snapshot     = true
  backup_retention_period = 1
  apply_immediately       = true
}

# ---------- Запуск контейнера (ECS Fargate) ----------
resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/bank-api"
  retention_in_days = 7
}

data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "task_execution" {
  name               = "bank-task-execution-role"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

resource "aws_iam_role_policy_attachment" "task_execution" {
  role       = aws_iam_role.task_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_ecs_cluster" "main" {
  name = "bank-lab"

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_ecs_task_definition" "app" {
  family                   = "bank-api"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.task_execution.arn

  container_definitions = jsonencode([
    {
      name         = "api"
      image        = local.image
      essential    = true
      portMappings = [{ containerPort = 8080, protocol = "tcp" }]
      environment = [
        { name = "DB_HOST", value = aws_db_instance.db.address },
        { name = "DB_PORT", value = "3306" },
        { name = "DB_USER", value = var.db_username },
        { name = "DB_PASSWORD", value = var.db_password },
        { name = "DB_NAME", value = var.db_name },
        { name = "DB_SSL", value = "false" },
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.app.name
          "awslogs-region"        = var.region
          "awslogs-stream-prefix" = "api"
        }
      }
    }
  ])
}

resource "aws_ecs_service" "app" {
  name                              = "bank-api"
  cluster                           = aws_ecs_cluster.main.id
  task_definition                   = aws_ecs_task_definition.app.arn
  desired_count                     = 1
  launch_type                       = "FARGATE"
  health_check_grace_period_seconds = 90

  network_configuration {
    subnets          = data.aws_subnets.default.ids
    security_groups  = [aws_security_group.app.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.app.arn
    container_name   = "api"
    container_port   = 8080
  }

  depends_on = [
    terraform_data.image,
    aws_iam_role_policy_attachment.task_execution,
    aws_lb_listener.http,
  ]

  lifecycle {
    ignore_changes = [desired_count]
  }
}
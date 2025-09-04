
provider "aws" {
  region = var.aws_region

  default_tags {
    tags = merge({
      Project     = var.project_name
      Environment = var.environment
      ManagedBy   = "terraform"
      CreatedBy   = "Margaret Fafa Amanfu"
    }, var.tags)
  }
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

resource "random_id" "suffix" {
  byte_length = 4
}

locals {
  name_prefix    = "${var.project_name}-${var.environment}"
  bucket_suffix  = random_id.suffix.hex
  account_id     = data.aws_caller_identity.current.account_id
  region         = data.aws_region.current.name
  
  common_tags = {
    Name        = "${var.project_name}-${var.environment}"
    Environment = var.environment
    Project     = var.project_name
    ManagedBy   = "terraform"
    CreatedAt   = timestamp()
  }
}

# S3 Bucket for translation requests (input)
resource "aws_s3_bucket" "request_bucket" {
  bucket        = "${local.name_prefix}-request-bucket-${local.bucket_suffix}"
  force_destroy = var.environment != "prod"

  tags = merge(local.common_tags, {
    Name        = "FafaLingo Request Bucket"
    Purpose     = "translation-input"
    BucketType  = "request"
  })
}

# S3 Bucket for translation responses (output)
resource "aws_s3_bucket" "response_bucket" {
  bucket        = "${local.name_prefix}-response-bucket-${local.bucket_suffix}"
  force_destroy = var.environment != "prod"

  tags = merge(local.common_tags, {
    Name        = "FafaLingo Response Bucket"
    Purpose     = "translation-output"
    BucketType  = "response"
  })
}

# S3 bucket versioning for request bucket
resource "aws_s3_bucket_versioning" "request_bucket_versioning" {
  bucket = aws_s3_bucket.request_bucket.id
  versioning_configuration {
    status = var.enable_versioning ? "Enabled" : "Suspended"
  }
}

# S3 bucket versioning for response bucket
resource "aws_s3_bucket_versioning" "response_bucket_versioning" {
  bucket = aws_s3_bucket.response_bucket.id
  versioning_configuration {
    status = var.enable_versioning ? "Enabled" : "Suspended"
  }
}

# S3 bucket encryption for request bucket
resource "aws_s3_bucket_server_side_encryption_configuration" "request_bucket_encryption" {
  bucket = aws_s3_bucket.request_bucket.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = true
  }
}

# S3 bucket encryption for response bucket
resource "aws_s3_bucket_server_side_encryption_configuration" "response_bucket_encryption" {
  bucket = aws_s3_bucket.response_bucket.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = true
  }
}

# S3 bucket lifecycle policy for request bucket
resource "aws_s3_bucket_lifecycle_configuration" "request_bucket_lifecycle" {
  bucket = aws_s3_bucket.request_bucket.id

  rule {
    id     = "delete_old_versions_and_objects"
    status = "Enabled"

    noncurrent_version_expiration {
      noncurrent_days = 30
    }

    expiration {
      days = var.s3_lifecycle_days
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

# S3 bucket lifecycle policy for response bucket
resource "aws_s3_bucket_lifecycle_configuration" "response_bucket_lifecycle" {
  bucket = aws_s3_bucket.response_bucket.id

  rule {
    id     = "delete_old_versions_and_objects"
    status = "Enabled"

    filter {
      prefix = ""
    }
    
    noncurrent_version_expiration {
      noncurrent_days = 30
    }

    expiration {
      days = var.s3_lifecycle_days
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

# Block public access for request bucket
resource "aws_s3_bucket_public_access_block" "request_bucket_pab" {
  bucket = aws_s3_bucket.request_bucket.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Block public access for response bucket
resource "aws_s3_bucket_public_access_block" "response_bucket_pab" {
  bucket = aws_s3_bucket.response_bucket.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# IAM Role for Lambda function
resource "aws_iam_role" "lambda_translation_role" {
  name = "${local.name_prefix}-lambda-role-${local.bucket_suffix}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })

  tags = merge(local.common_tags, {
    Name     = "FafaLingo Lambda Role"
    Purpose  = "lambda-execution"
    RoleType = "service"
  })
}

# IAM Policy for Lambda function
resource "aws_iam_role_policy" "lambda_translation_policy" {
  name = "${local.name_prefix}-lambda-policy"
  role = aws_iam_role.lambda_translation_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "CloudWatchLogs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = [
          "arn:aws:logs:${local.region}:${local.account_id}:log-group:/aws/lambda/${local.name_prefix}-translator-*",
          "arn:aws:logs:${local.region}:${local.account_id}:log-group:/aws/lambda/${local.name_prefix}-translator-*:*"
        ]
      },
      {
        Sid    = "S3AccessRequestBucket"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:GetObjectVersion",
          "s3:PutObject",
          "s3:PutObjectAcl",
          "s3:ListBucket",
          "s3:GetBucketLocation"
        ]
        Resource = [
          "${aws_s3_bucket.request_bucket.arn}",
          "${aws_s3_bucket.request_bucket.arn}/*"
        ]
      },
      {
        Sid    = "S3AccessResponseBucket"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:GetObjectVersion",
          "s3:PutObject",
          "s3:PutObjectAcl",
          "s3:ListBucket",
          "s3:GetBucketLocation"
        ]
        Resource = [
          "${aws_s3_bucket.response_bucket.arn}",
          "${aws_s3_bucket.response_bucket.arn}/*"
        ]
      },
      {
        Sid    = "AWSTranslateAccess"
        Effect = "Allow"
        Action = [
          "translate:TranslateText",
          "translate:DescribeTextTranslationJob",
          "translate:ListTextTranslationJobs",
          "translate:ListLanguages"
        ]
        Resource = "*"
      }
    ]
  })
}

# Attach basic Lambda execution role policy
resource "aws_iam_role_policy_attachment" "lambda_basic_execution" {
  role       = aws_iam_role.lambda_translation_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# CloudWatch Log Group for Lambda function
resource "aws_cloudwatch_log_group" "lambda_logs" {
  name              = "/aws/lambda/${local.name_prefix}-translator-${local.bucket_suffix}"
  retention_in_days = var.log_retention_days

  tags = merge(local.common_tags, {
    Name    = "FafaLingo Lambda Logs"
    Purpose = "lambda-logging"
  })
}

# Create Lambda deployment package
data "archive_file" "lambda_zip" {
  type        = "zip"
  output_path = "${path.module}/lambda_function.zip"
  
  source {
    content = file("${path.module}/index.py")
    filename = "index.py"
  }

  source {
    content = file("${path.module}/requirements.txt")
    filename = "requirements.txt"
  }

}

# Lambda function for translation processing
resource "aws_lambda_function" "translation_processor" {
  filename         = data.archive_file.lambda_zip.output_path
  function_name    = "${local.name_prefix}-translator-${local.bucket_suffix}"
  role            = aws_iam_role.lambda_translation_role.arn
  handler         = "index.lambda_handler"
  runtime         = "python3.11"
  timeout         = var.lambda_timeout
  memory_size     = var.lambda_memory_size
  
  source_code_hash = data.archive_file.lambda_zip.output_base64sha256

  environment {
    variables = {
      REQUEST_BUCKET  = aws_s3_bucket.request_bucket.bucket
      RESPONSE_BUCKET = aws_s3_bucket.response_bucket.bucket
      LOG_LEVEL      = var.environment == "prod" ? "INFO" : "DEBUG"
      ENVIRONMENT    = var.environment
      PROJECT_NAME   = var.project_name
    }
  }

  depends_on = [
    aws_iam_role_policy.lambda_translation_policy,
    aws_iam_role_policy_attachment.lambda_basic_execution,
    aws_cloudwatch_log_group.lambda_logs,
  ]

  tags = merge(local.common_tags, {
    Name     = "FafaLingo Translator"
    Purpose  = "translation-processing"
    Runtime  = "python3.11"
  })
}

# Lambda permission for S3 to invoke function
resource "aws_lambda_permission" "allow_s3_invoke" {
  statement_id  = "AllowExecutionFromS3Bucket"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.translation_processor.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.request_bucket.arn
}

# S3 bucket notification to trigger Lambda
resource "aws_s3_bucket_notification" "bucket_notification" {
  bucket = aws_s3_bucket.request_bucket.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.translation_processor.arn
    events             = ["s3:ObjectCreated:*"]
    filter_suffix      = ".json"
  }

  depends_on = [aws_lambda_permission.allow_s3_invoke]
}

# CloudWatch Alarm for Lambda errors (Production only)
resource "aws_cloudwatch_metric_alarm" "lambda_error_alarm" {
  count = var.environment == "prod" ? 1 : 0

  alarm_name          = "${local.name_prefix}-lambda-errors"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = "2"
  metric_name        = "Errors"
  namespace          = "AWS/Lambda"
  period             = "300"
  statistic          = "Sum"
  threshold          = "5"
  alarm_description  = "This metric monitors lambda errors"
  alarm_actions      = []

  dimensions = {
    FunctionName = aws_lambda_function.translation_processor.function_name
  }

  tags = merge(local.common_tags, {
    Name    = "FafaLingo Lambda Error Alarm"
    Purpose = "monitoring"
  })
}

resource "aws_api_gateway_rest_api" "fafalingo_api" {
  name        = "${local.name_prefix}-api"
  description = "FafaLingo Translation API"
}

resource "aws_lambda_permission" "api_gateway" {
  statement_id  = "AllowExecutionFromAPIGateway"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.translation_processor.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.fafalingo_api.execution_arn}/*/*"
}


resource "aws_api_gateway_resource" "proxy" {
  rest_api_id = aws_api_gateway_rest_api.fafalingo_api.id
  parent_id   = aws_api_gateway_rest_api.fafalingo_api.root_resource_id
  path_part   = "{proxy+}"
}

resource "aws_api_gateway_method" "proxy" {
  rest_api_id   = aws_api_gateway_rest_api.fafalingo_api.id
  resource_id   = aws_api_gateway_resource.proxy.id
  http_method   = "ANY"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "lambda" {
  rest_api_id = aws_api_gateway_rest_api.fafalingo_api.id
  resource_id = aws_api_gateway_method.proxy.resource_id
  http_method = aws_api_gateway_method.proxy.http_method

  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = aws_lambda_function.translation_processor.invoke_arn
}

resource "aws_api_gateway_method" "proxy_root" {
  rest_api_id   = aws_api_gateway_rest_api.fafalingo_api.id
  resource_id   = aws_api_gateway_rest_api.fafalingo_api.root_resource_id
  http_method   = "ANY"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "lambda_root" {
  rest_api_id = aws_api_gateway_rest_api.fafalingo_api.id
  resource_id = aws_api_gateway_method.proxy_root.resource_id
  http_method = aws_api_gateway_method.proxy_root.http_method

  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = aws_lambda_function.translation_processor.invoke_arn
}

resource "aws_api_gateway_deployment" "fafalingo_deployment" {
  depends_on = [
    aws_api_gateway_integration.lambda,
    aws_api_gateway_integration.lambda_root,
  ]

  rest_api_id = aws_api_gateway_rest_api.fafalingo_api.id
  
  # Remove the deprecated stage_name attribute
  # stage_name  = "prod"  # REMOVE THIS LINE

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_api_gateway_stage" "fafalingo_stage" {
  deployment_id = aws_api_gateway_deployment.fafalingo_deployment.id
  rest_api_id   = aws_api_gateway_rest_api.fafalingo_api.id
  stage_name    = "prod"

  tags = merge(local.common_tags, {
    Name    = "FafaLingo API Stage"
    Purpose = "api-gateway-stage"
  })
}

output "request_bucket_name" {
  description = "Name of the S3 bucket for translation requests"
  value       = aws_s3_bucket.request_bucket.bucket
}

output "request_bucket_arn" {
  description = "ARN of the S3 bucket for translation requests"
  value       = aws_s3_bucket.request_bucket.arn
}

output "response_bucket_name" {
  description = "Name of the S3 bucket for translation responses"
  value       = aws_s3_bucket.response_bucket.bucket
}

output "response_bucket_arn" {
  description = "ARN of the S3 bucket for translation responses"
  value       = aws_s3_bucket.response_bucket.arn
}

output "lambda_function_name" {
  description = "Name of the Lambda function"
  value       = aws_lambda_function.translation_processor.function_name
}

output "lambda_function_arn" {
  description = "ARN of the Lambda function"
  value       = aws_lambda_function.translation_processor.arn
}

output "lambda_function_invoke_arn" {
  description = "Invoke ARN of the Lambda function"
  value       = aws_lambda_function.translation_processor.invoke_arn
}

output "iam_role_arn" {
  description = "ARN of the IAM role for Lambda"
  value       = aws_iam_role.lambda_translation_role.arn
}

output "cloudwatch_log_group_name" {
  description = "Name of the CloudWatch log group"
  value       = aws_cloudwatch_log_group.lambda_logs.name
}

output "region" {
  description = "AWS region where resources are deployed"
  value       = local.region
}

output "environment" {
  description = "Environment name"
  value       = var.environment
}

output "project_name" {
  description = "Project name used in resource naming"
  value       = var.project_name
}

output "upload_sample_command" {
  description = "AWS CLI command to upload a sample translation request"
  value       = "aws s3 cp sample_simple_translation.json s3://${aws_s3_bucket.request_bucket.bucket}/requests/sample_simple_translation.json"
}

output "upload_advanced_sample_command" {
  description = "AWS CLI command to upload an advanced sample translation request"
  value       = "aws s3 cp sample_advanced_translation.json s3://${aws_s3_bucket.request_bucket.bucket}/requests/sample_advanced_translation.json"
}

output "list_results_command" {
  description = "AWS CLI command to list translation results"
  value       = "aws s3 ls s3://${aws_s3_bucket.response_bucket.bucket}/translated/ --recursive"
}

output "download_result_command" {
  description = "AWS CLI command template to download translation results"
  value       = "aws s3 cp s3://${aws_s3_bucket.response_bucket.bucket}/translated/[filename] ./result.json"
}

output "view_logs_command" {
  description = "AWS CLI command to view Lambda logs"
  value       = "aws logs tail ${aws_cloudwatch_log_group.lambda_logs.name} --follow"
}

output "lambda_test_command" {
  description = "AWS CLI command to test Lambda function directly"
  value       = "aws lambda invoke --function-name ${aws_lambda_function.translation_processor.function_name} --payload '{}' response.json"
}

output "api_gateway_url" {
  description = "API Gateway endpoint URL for FafaLingo API"
  value       = "https://${aws_api_gateway_rest_api.fafalingo_api.id}.execute-api.${local.region}.amazonaws.com/${aws_api_gateway_stage.fafalingo_stage.stage_name}"
}

output "api_gateway_id" {
  description = "API Gateway ID"
  value       = aws_api_gateway_rest_api.fafalingo_api.id
}

output "api_gateway_stage" {
  description = "API Gateway deployment stage"
  value       = aws_api_gateway_stage.fafalingo_stage.stage_name
}
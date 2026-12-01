output "photos_bucket" {
  value = aws_s3_bucket.photos.id
}

output "app_table" {
  value = aws_dynamodb_table.app.name
}

output "cognito_user_pool_id" {
  value = data.aws_cognito_user_pool.family.id
}

output "cognito_web_client_id" {
  value = aws_cognito_user_pool_client.photos_web.id
}

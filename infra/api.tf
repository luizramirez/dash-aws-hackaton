# Backend for the web app: one Lambda (the Strands agent plus the photo routes)
# behind an HTTP API. Every route needs a Cognito sign-in token.

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "api" {
  name               = "family-photos-${var.environment}-api"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy_attachment" "api_logs" {
  role       = aws_iam_role.api.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

data "aws_iam_policy_document" "api" {
  statement {
    sid       = "FaceCollection"
    actions   = ["rekognition:CreateCollection", "rekognition:IndexFaces", "rekognition:SearchFacesByImage"]
    resources = ["arn:aws:rekognition:${var.region}:${data.aws_caller_identity.current.account_id}:collection/${var.face_collection_id}"]
  }

  statement {
    sid       = "DetectFaces"
    actions   = ["rekognition:DetectFaces"]
    resources = ["*"]
  }

  # Read photos for analysis, and write them for presigned uploads.
  statement {
    sid       = "Photos"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.photos.arn}/*"]
  }

  statement {
    sid       = "AppTable"
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.app.arn]
  }

  statement {
    sid     = "InvokeClaude"
    actions = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
    resources = [
      "arn:aws:bedrock:*::foundation-model/anthropic.claude-sonnet-5*",
      "arn:aws:bedrock:*:${data.aws_caller_identity.current.account_id}:inference-profile/us.anthropic.claude-sonnet-5*",
    ]
  }
}

resource "aws_iam_role_policy" "api" {
  name   = "family-photos-api"
  role   = aws_iam_role.api.id
  policy = data.aws_iam_policy_document.api.json
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/family-photos-${var.environment}-api"
  retention_in_days = 30
}

resource "aws_lambda_function" "api" {
  function_name    = "family-photos-${var.environment}-api"
  role             = aws_iam_role.api.arn
  runtime          = "python3.12"
  handler          = "family_faces.handler.lambda_handler"
  filename         = var.api_zip
  source_code_hash = filebase64sha256(var.api_zip)
  timeout          = 60
  memory_size      = 512

  environment {
    variables = {
      PHOTO_BUCKET       = aws_s3_bucket.photos.id
      TABLE_NAME         = aws_dynamodb_table.app.name
      MODEL_ID           = var.model_id
      FACE_COLLECTION_ID = var.face_collection_id
      FAMILY_MEMBERS     = join(",", var.family_members)
    }
  }

  depends_on = [aws_cloudwatch_log_group.api, aws_iam_role_policy_attachment.api_logs]
}

resource "aws_apigatewayv2_api" "http" {
  name          = "family-photos-${var.environment}"
  protocol_type = "HTTP"

  cors_configuration {
    allow_origins = local.web_origins
    allow_methods = ["GET", "POST", "OPTIONS"]
    allow_headers = ["authorization", "content-type"]
    max_age       = 3600
  }
}

resource "aws_apigatewayv2_integration" "api" {
  api_id                 = aws_apigatewayv2_api.http.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_authorizer" "cognito" {
  api_id           = aws_apigatewayv2_api.http.id
  authorizer_type  = "JWT"
  name             = "cognito-jwt"
  identity_sources = ["$request.header.Authorization"]

  jwt_configuration {
    # The web app sends the ID token. Its audience is the app client id.
    audience = [aws_cognito_user_pool_client.photos_web.id]
    issuer   = "https://cognito-idp.${var.cognito_region}.amazonaws.com/${var.cognito_user_pool_id}"
  }
}

resource "aws_apigatewayv2_route" "routes" {
  for_each = toset([
    "POST /api/uploads",
    "POST /api/teach",
    "POST /api/find",
    "POST /api/tags",
    "POST /api/assistant",
  ])

  api_id             = aws_apigatewayv2_api.http.id
  route_key          = each.value
  target             = "integrations/${aws_apigatewayv2_integration.api.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.http.id
  name        = "$default"
  auto_deploy = true
}

resource "aws_lambda_permission" "api_gateway" {
  statement_id  = "AllowHttpApiInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.http.execution_arn}/*/*"
}

output "api_url" {
  value = aws_apigatewayv2_api.http.api_endpoint
}

# Reuse the Cognito user pool that nuestra-historia already owns (same accounts,
# Google sign-in, and email allowlist). This stack only reads the pool; the
# nuestra-historia Terraform state remains the owner of the pool itself.
data "aws_cognito_user_pool" "family" {
  provider     = aws.cognito
  user_pool_id = var.cognito_user_pool_id
}

# A separate app client for this project, so its callback URLs stay independent.
# Public client (no secret), authorization code + PKCE, same pattern as nuestra-historia.
resource "aws_cognito_user_pool_client" "photos_web" {
  provider     = aws.cognito
  name         = "family-photos-web"
  user_pool_id = data.aws_cognito_user_pool.family.id

  generate_secret                      = false
  explicit_auth_flows                  = ["ALLOW_REFRESH_TOKEN_AUTH"]
  supported_identity_providers         = ["COGNITO", "Google"]
  callback_urls                        = concat(var.cognito_callback_urls, ["${local.amplify_origin}/auth/callback"])
  logout_urls                          = concat(var.cognito_logout_urls, ["${local.amplify_origin}/"])
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email", "profile"]
  prevent_user_existence_errors        = "ENABLED"
}

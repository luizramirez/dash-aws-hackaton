# Hosts the Next.js site. The site is built locally and uploaded as a zip
# (web/scripts/deploy_web.py), so no Git repo is needed.
resource "aws_amplify_app" "photos" {
  name     = "family-photos-${var.environment}"
  platform = "WEB"
}

resource "aws_amplify_branch" "main" {
  app_id      = aws_amplify_app.photos.id
  branch_name = "main"
}

locals {
  amplify_origin = "https://main.${aws_amplify_app.photos.default_domain}"
  web_origins    = concat(var.allowed_origins, [local.amplify_origin])
}

output "web_url" {
  value = local.amplify_origin
}

output "amplify_app_id" {
  value = aws_amplify_app.photos.id
}

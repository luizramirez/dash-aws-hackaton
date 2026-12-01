# Private bucket for uploaded family photos. No public access; the browser
# uses presigned URLs issued by the API.
resource "aws_s3_bucket" "photos" {
  bucket = "family-photos-${var.environment}-${data.aws_caller_identity.current.account_id}"
}

resource "aws_s3_bucket_public_access_block" "photos" {
  bucket                  = aws_s3_bucket.photos.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "photos" {
  bucket = aws_s3_bucket.photos.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Browser uploads go straight to S3 with a presigned PUT, so S3 needs CORS.
resource "aws_s3_bucket_cors_configuration" "photos" {
  bucket = aws_s3_bucket.photos.id

  cors_rule {
    allowed_methods = ["PUT", "GET"]
    allowed_origins = local.web_origins
    allowed_headers = ["*"]
    max_age_seconds = 3000
  }
}

# One row per photo: analysis from the agent, tags from family members, and
# generated seasonal experiences. Keyed by partition "pk" and sort "sk".
resource "aws_dynamodb_table" "app" {
  name         = "family-photos-${var.environment}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  point_in_time_recovery {
    enabled = true
  }
}

data "aws_caller_identity" "current" {}

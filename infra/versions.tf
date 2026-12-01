terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # State is local for now (terraform.tfstate in this folder). Add a remote S3
  # backend here before sharing or running from CI.
}

# Main region: storage, database, Rekognition, and Bedrock (us-east-1).
provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project = "family-photos"
      managed = "terraform"
    }
  }
}

# Cognito pools are region-bound. The shared pool lives in mx-central-1, so the
# Cognito lookup and app client use this second provider.
provider "aws" {
  alias  = "cognito"
  region = var.cognito_region
}

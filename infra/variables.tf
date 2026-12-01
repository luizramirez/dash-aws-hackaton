variable "region" {
  description = "Main AWS region for storage, database, Rekognition and Bedrock"
  type        = string
  default     = "us-east-1"
}

variable "cognito_region" {
  description = "Region of the shared Cognito user pool (fixed by where the pool was created)"
  type        = string
  default     = "mx-central-1"
}

variable "environment" {
  description = "Deployment name, used in resource names"
  type        = string
  default     = "dev"
}

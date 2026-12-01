variable "allowed_origins" {
  description = "Browser origins allowed to upload to the photo bucket (the Next.js site)"
  type        = list(string)
  default     = ["http://localhost:3000"]
}

variable "cognito_user_pool_id" {
  description = "Existing Cognito user pool shared with nuestra-historia"
  type        = string
  default     = "mx-central-1_o6sd9kiyl"
}

variable "cognito_callback_urls" {
  description = "Where Cognito sends the browser after sign-in. Must match the app's callback route."
  type        = list(string)
  default     = ["http://localhost:3000/auth/callback"]
}

variable "cognito_logout_urls" {
  type    = list(string)
  default = ["http://localhost:3000/"]
}

variable "api_zip" {
  description = "Path to the API Lambda zip, built by agent/scripts/build_lambda.sh"
  type        = string
  default     = "../agent/dist/api.zip"
}

variable "model_id" {
  description = "Bedrock model the agent uses"
  type        = string
  default     = "us.anthropic.claude-sonnet-5"
}

variable "face_collection_id" {
  description = "Name of the Rekognition face collection that holds the family's learned faces"
  type        = string
  default     = "family-photos-faces"
}

variable "family_members" {
  description = "Member ids the app can teach and tag. Also used as the photo labels."
  type        = list(string)
  default     = ["boy", "girl", "mom", "dad"]
}

# Self-serve submission: a Lambda behind an HTTP API Gateway that opens a PR
# adding an agency to registry/intake.yaml (docs/roadmap.md, Year 1). The web form
# POSTs here.
#
# Uses API Gateway (not a Lambda function URL) because this account blocks public
# (auth NONE) Lambda function URLs — the same reason infra/alerts uses API GW.
# The handler reads the standard v2 payload shape that both emit.
#
# Build the deployment package before applying, from the repository root:
#   scripts/build-lambda-package.sh infra/submit
#   terraform -chdir=infra/submit init && terraform -chdir=infra/submit apply
#
# The line this replaced was `pip install ../../pipeline -t build`, which on a
# Mac vendors macOS wheels into a package the Linux runtime unpacks and cannot
# load. This handler happens to survive that: its import chain reaches only
# PyYAML's compiled parser, which PyYAML itself falls back from
# (`__with_libyaml__ = False`), so the live Lambda is not broken today. It is
# one import away from being broken silently, and the package ships five
# unusable binaries either way, so it is built the same checked way as
# infra/program-bundle, where the same line does fail on import.

terraform {
  required_version = ">= 1.5"
  required_providers {
    aws     = { source = "hashicorp/aws", version = "~> 5.0" }
    archive = { source = "hashicorp/archive", version = "~> 2.0" }
  }
}

# Cost allocation: see the note in infra/artifacts/main.tf. `project` is the
# activated cost-allocation tag key, so untagged resources are invisible to the
# per-project budget; declaring it here covers every taggable resource in this
# module.
locals {
  default_tags = {
    project    = var.project
    component  = "submit"
    managed-by = "terraform"
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = local.default_tags
  }
}

variable "project" {
  type    = string
  default = "gtfs-scorecard"
}

variable "region" {
  type    = string
  default = "us-west-2"
}

variable "github_repo" {
  description = "owner/name of the scorecard repo the PR is opened against."
  type        = string
}

variable "github_token_ssm_parameter" {
  description = "SSM Parameter Store SecureString name holding the fine-scoped token (contents + pull_requests write)."
  type        = string
  default     = "/gtfs-scorecard/submit/github-token"

  validation {
    condition     = startswith(var.github_token_ssm_parameter, "/") && length(trimspace(var.github_token_ssm_parameter)) > 1
    error_message = "github_token_ssm_parameter must be a non-empty SSM parameter path starting with '/'."
  }
}

variable "allow_origin" {
  description = "CORS origin of the deployed web form. Never '*' for a state-changing, token-backed endpoint."
  type        = string
  default     = "https://gtfsscorecard.org"
}

variable "submit_shared_secret" {
  description = "If set, the form must send a matching X-Submit-Token header. A weak (client-visible) guard against trivial abuse; pair with a captcha for real protection."
  type        = string
  default     = ""
  sensitive   = true
}

variable "ratelimit_table" {
  description = "Shared rate-limit table (predates this module, like infra/alerts and infra/instant-score). The handler counts each day's submissions in it under its own key prefix and refuses submissions when it cannot."
  type        = string
  default     = "gtfs-scorecard-ratelimit"
}

variable "client_daily_cap" {
  description = "Submissions one client may make per UTC day. Each accepted one opens a pull request."
  type        = number
  default     = 3

  validation {
    condition     = var.client_daily_cap >= 1 && floor(var.client_daily_cap) == var.client_daily_cap
    error_message = "client_daily_cap must be a whole number of at least 1."
  }
}

variable "global_daily_cap" {
  description = "Submissions accepted from all clients together per UTC day."
  type        = number
  default     = 20

  validation {
    condition     = var.global_daily_cap >= 1 && floor(var.global_daily_cap) == var.global_daily_cap
    error_message = "global_daily_cap must be a whole number of at least 1."
  }
}

data "aws_caller_identity" "current" {}

data "aws_dynamodb_table" "ratelimit" {
  name = var.ratelimit_table
}

data "archive_file" "submit" {
  type        = "zip"
  source_dir  = "${path.module}/build"
  output_path = "${path.module}/submit.zip"
}

resource "aws_iam_role" "submit" {
  name = "${var.project}-submit"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "logs" {
  role       = aws_iam_role.submit.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# The daily limits are one conditional counter update per request, and the
# GitHub token is read once per cold start from one SSM SecureString parameter.
resource "aws_iam_role_policy" "submit" {
  name = "${var.project}-submit"
  role = aws_iam_role.submit.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "RateLimit"
        Effect   = "Allow"
        Action   = ["dynamodb:UpdateItem"]
        Resource = data.aws_dynamodb_table.ratelimit.arn
      },
      {
        Sid      = "GitHubTokenParameter"
        Effect   = "Allow"
        Action   = ["ssm:GetParameter"]
        Resource = "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter${var.github_token_ssm_parameter}"
      }
    ]
  })
}

resource "aws_lambda_function" "submit" {
  function_name    = "${var.project}-submit"
  role             = aws_iam_role.submit.arn
  runtime          = "python3.12"
  handler          = "handler.handler"
  filename         = data.archive_file.submit.output_path
  source_code_hash = data.archive_file.submit.output_base64sha256
  timeout          = 20
  memory_size      = 256

  environment {
    variables = {
      GITHUB_REPO                = var.github_repo
      GITHUB_TOKEN_SSM_PARAMETER = var.github_token_ssm_parameter
      ALLOW_ORIGIN               = var.allow_origin
      BASE_BRANCH                = "main"
      SUBMIT_SHARED_SECRET       = var.submit_shared_secret
      RATELIMIT_TABLE            = var.ratelimit_table
      SUBMIT_CLIENT_DAILY_CAP    = tostring(var.client_daily_cap)
      SUBMIT_GLOBAL_DAILY_CAP    = tostring(var.global_daily_cap)
    }
  }
}

# Public front door via API Gateway — the same workaround as infra/alerts for
# the account-level block on public Lambda function URLs.
resource "aws_apigatewayv2_api" "submit" {
  name          = "${var.project}-submit"
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "submit" {
  api_id                 = aws_apigatewayv2_api.submit.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.submit.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "default" {
  api_id    = aws_apigatewayv2_api.submit.id
  route_key = "$default"
  target    = "integrations/${aws_apigatewayv2_integration.submit.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.submit.id
  name        = "$default"
  auto_deploy = true

  # A form that sees a few submissions a week. The gateway limit only has to
  # keep a burst from reaching the function; the daily limits in handler.py
  # decide how many pull requests can be opened.
  default_route_settings {
    throttling_rate_limit  = 1
    throttling_burst_limit = 5
  }
}

resource "aws_lambda_permission" "apigw" {
  statement_id  = "AllowApiGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.submit.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.submit.execution_arn}/*/*"
}

output "submit_url" {
  description = "Set this as SCORECARD_SUBMIT_URL in web/src/config.js."
  value       = aws_apigatewayv2_stage.default.invoke_url
}

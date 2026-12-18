# One application inference profile per advisory model, copied from the US
# system profile. Converse names these, so the runtime role may invoke a model
# only through PRR's own profiles (docs/advisory-ai.md).
locals {
  # CDK's names: every non-alphanumeric becomes a hyphen.
  advisory_profile_names = { for m in var.advisory_models : m => "${var.repo}-${var.environment}-${replace(m, "/[^a-zA-Z0-9]/", "-")}" }
}

resource "aws_bedrock_inference_profile" "advisory" {
  for_each = toset(var.advisory_models)

  name        = local.advisory_profile_names[each.value]
  description = "PRR ${var.environment} advisory calls to ${each.value}"

  model_source {
    copy_from = "arn:aws:bedrock:us-west-2:${var.account_id}:inference-profile/${each.value}"
  }
}

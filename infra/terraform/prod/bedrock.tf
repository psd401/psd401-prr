# Advisory AI calls go through the app's own application inference profiles,
# each a copy of a US cross-region system profile: psd-aws-infra's instance
# boundary allows Bedrock only through profiles tagged psd:repo = psd401-prr.
# Keep this list in step with docs/advisory-ai.md and the settings the app
# offers (apps/records/tests/test_advisory_models.py checks the two agree).
# The app maps each system profile id to its copy through
# PRR_BEDROCK_PROFILE_ARNS (config/bedrock_profiles.py), which the release
# command passes to the containers.
locals {
  advisory_models = {
    "us.amazon.nova-2-lite-v1:0"     = "amazon.nova-2-lite-v1:0"
    "us.anthropic.claude-opus-5-5"   = "anthropic.claude-opus-5-5"
    "us.anthropic.claude-fable-5-1"  = "anthropic.claude-fable-5-1"
    "us.anthropic.claude-sonnet-5-5" = "anthropic.claude-sonnet-5-5"
    "us.anthropic.claude-haiku-5-5"  = "anthropic.claude-haiku-5-5"
    "us.openai.gpt-6.1-sol"          = "openai.gpt-6.1-sol"
    "us.openai.gpt-6.1-terra"        = "openai.gpt-6.1-terra"
  }

  # Each system profile routes only among these US Regions, so request and
  # record text stays in the United States.
  advisory_destination_regions = ["us-east-1", "us-east-2", "us-west-2"]
}

resource "aws_bedrock_inference_profile" "advisory" {
  for_each = local.advisory_models

  # us.anthropic.claude-opus-5-5 -> psd401-prr-prod-anthropic-claude-opus-5-5
  name        = "${local.name}-${replace(trimprefix(each.key, "us."), "/[^A-Za-z0-9-]/", "-")}"
  description = "psd401-prr advisory AI through ${each.key}"

  model_source {
    copy_from = "arn:${local.partition}:bedrock:${local.region}:${local.account_id}:inference-profile/${each.key}"
  }
}

locals {
  bedrock_profile_arns = { for id, profile in aws_bedrock_inference_profile.advisory : id => profile.arn }
}

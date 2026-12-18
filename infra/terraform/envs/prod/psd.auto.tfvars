# Committed: non-secret identity and placement values. Nothing here is a
# credential.
repo                     = "psd401-prr"
application              = "psd401-prr"
environment              = "prod"
owner                    = "krishagel"
data_classification      = "student-pii"
account_id               = "338414773271"
vpc_id                   = "vpc-020d508e4786a5803"
subnet_id                = "subnet-02ccab0368061c253"
elastic_ip_allocation_id = "eipalloc-0f263927cd1983f48"
alarm_email              = "techalerts@psd401.net"
advisory_models = [
  "us.amazon.nova-2-lite-v1:0",
  "us.anthropic.claude-opus-5-5",
  "us.anthropic.claude-fable-5-1",
  "us.anthropic.claude-sonnet-5-5",
  "us.anthropic.claude-haiku-5-5",
  "us.openai.gpt-6.1-sol",
  "us.openai.gpt-6.1-terra",
]
host_ami    = "ami-0ac74609c6396bed3"
instance_id = "i-016ee26e06547aa82"

# From the stack's resource list (aws cloudformation describe-stack-resources,
# read 2026-12-18).
instance_profile_name      = "psd401-prr-prod-InstanceInstanceProfileAB5AEF02-oLfetilXkFEO"
legacy_runtime_secret_arn  = "arn:aws:secretsmanager:us-west-2:338414773271:secret:psd401-prr/prod/runtime-CsUM5e"
application_association_id = "ef9cc168-2881-45f3-ab19-e955fc6d8037"
alarm_subscription_arn     = "arn:aws:sns:us-west-2:338414773271:psd401-prr-prod-alarms:3add0e50-1dc0-43d2-9b94-df6c0619a1b6"

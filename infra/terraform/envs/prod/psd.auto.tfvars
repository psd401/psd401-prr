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

# From the stack's resource list (aws cloudformation describe-stack-resources),
# read before the stack was deleted.
instance_profile_name      = "PENDING-stack-resource-list"
legacy_runtime_secret_arn  = "PENDING-stack-resource-list"
application_association_id = "PENDING-stack-resource-list"
alarm_subscription_arn     = "PENDING-stack-resource-list"

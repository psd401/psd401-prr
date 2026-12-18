# Offline checks of the adopted production shape: mock AWS, no credentials,
# no calls. The real check is CI's plan of envs/prod, which must show imports
# only.

mock_provider "aws" {
  mock_data "aws_key_pair" {
    defaults = {
      key_name   = "psd401-prr-prod"
      public_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIMockKeyMockKeyMockKeyMockKeyMockKey"
    }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

variables {
  repo                      = "psd401-prr"
  application               = "psd401-prr"
  environment               = "prod"
  owner                     = "krishagel"
  data_classification       = "student-pii"
  account_id                = "338414773271"
  vpc_id                    = "vpc-020d508e4786a5803"
  subnet_id                 = "subnet-02ccab0368061c253"
  elastic_ip_allocation_id  = "eipalloc-0f263927cd1983f48"
  alarm_email               = "alerts@example.org"
  legacy_runtime_secret_arn = "arn:aws:secretsmanager:us-west-2:338414773271:secret:psd401-prr/prod/runtime-AbCdEf"
  instance_profile_name     = "psd401-prr-prod-InstanceInstanceProfileAB5AEF02-Example"
  host_ami                  = "ami-0ac74609c6396bed3"
  release_id                = "0123456789abcdef0123456789abcdef01234567"
  release_archive           = "tests/fixtures/release.zip"
  release_request           = "123456789-1"
  advisory_models = [
    "us.amazon.nova-2-lite-v1:0",
    "us.anthropic.claude-opus-5-5",
    "us.openai.gpt-6.1-terra",
  ]
}

run "host_shape" {
  command = plan

  assert {
    condition     = aws_instance.host.metadata_options[0].http_tokens == "required" && aws_instance.host.metadata_options[0].http_put_response_hop_limit == 2
    error_message = "The host must stay IMDSv2-only with hop limit 2."
  }
  assert {
    condition     = aws_instance.host.root_block_device[0].encrypted && !aws_instance.host.root_block_device[0].delete_on_termination
    error_message = "The root volume holds PostgreSQL: encrypted, and kept if the instance ends."
  }
  assert {
    condition     = aws_instance.host.disable_api_termination
    error_message = "Termination protection must stay on."
  }
  assert {
    condition = (
      aws_vpc_security_group_ingress_rule.http.from_port == 80 &&
      aws_vpc_security_group_ingress_rule.https.from_port == 443 &&
      aws_vpc_security_group_egress_rule.all.ip_protocol == "-1"
    )
    error_message = "The host takes 80 and 443 only."
  }
  assert {
    condition     = aws_iam_role.runtime.permissions_boundary == "arn:aws:iam::338414773271:policy/psd-boundary-instance-psd401-prr"
    error_message = "The runtime role must carry psd-aws-infra's instance boundary."
  }
  assert {
    condition     = aws_iam_role.runtime.name == "psd401-prr-prod-runtime"
    error_message = "google-identity pins the runtime role by name."
  }
}

run "names_match_what_cdk_built" {
  command = plan

  assert {
    condition = toset([for b in aws_s3_bucket.this : b.bucket]) == toset([
      "psd401-prr-access-logs-prod", "psd401-prr-records-prod", "psd401-prr-backups-prod",
    ])
    error_message = "Bucket names must match the live buckets."
  }
  assert {
    condition     = aws_s3_bucket.this["backups"].object_lock_enabled && !aws_s3_bucket.this["records"].object_lock_enabled
    error_message = "Only backups was created with Object Lock."
  }
  assert {
    condition     = aws_s3_bucket_object_lock_configuration.backups.rule[0].default_retention[0].mode == "COMPLIANCE" && aws_s3_bucket_object_lock_configuration.backups.rule[0].default_retention[0].days == 30
    error_message = "Backups keep 30 days of compliance-mode retention."
  }
  assert {
    condition     = aws_bedrock_inference_profile.advisory["us.amazon.nova-2-lite-v1:0"].name == "psd401-prr-prod-us-amazon-nova-2-lite-v1-0"
    error_message = "Profile names must match CDK's (non-alphanumerics become hyphens)."
  }
  assert {
    condition     = aws_bedrock_inference_profile.advisory["us.openai.gpt-6.1-terra"].name == "psd401-prr-prod-us-openai-gpt-6-1-terra"
    error_message = "Profile names must match CDK's (non-alphanumerics become hyphens)."
  }
  assert {
    condition     = aws_secretsmanager_secret.runtime.name == "psd401-prr-prod-runtime"
    error_message = "Only the psd401-prr-* secret is managed here."
  }
  assert {
    condition = toset([for a in aws_cloudwatch_metric_alarm.this : a.alarm_name]) == toset([
      "psd401-prr-prod-app-backup-missing-or-failed",
      "psd401-prr-prod-root-disk-filling",
      "psd401-prr-prod-gmail-inbound-missing-or-failed",
      "psd401-prr-prod-audit-stream-behind",
    ])
    error_message = "Alarm names must match the live alarms."
  }
  assert {
    condition     = aws_cloudwatch_metric_alarm.this["gmail_inbound"].dimensions.Environment == "production"
    error_message = "The Gmail poller reports Environment=production."
  }
}

run "release_pointer" {
  command = plan

  # The profile ARNs are known at plan here, so the pointer is too.
  override_resource {
    target          = aws_bedrock_inference_profile.advisory
    override_during = plan
    values          = { arn = "arn:aws:bedrock:us-west-2:338414773271:application-inference-profile/mockprofile" }
  }

  assert {
    condition     = aws_s3_object.release.key == "releases/0123456789abcdef0123456789abcdef01234567.zip"
    error_message = "Each release is stored under its commit SHA."
  }
  assert {
    condition     = aws_s3_object.pointer.key == "current.json" && aws_s3_bucket.releases.bucket == "psd401-prr-releases-prod"
    error_message = "The host reads current.json in the releases bucket (infra/aws/run-release-pull.sh)."
  }
  assert {
    condition = jsondecode(local.release_pointer) == {
      request_id           = "123456789-1"
      release_id           = "0123456789abcdef0123456789abcdef01234567"
      key                  = "releases/0123456789abcdef0123456789abcdef01234567.zip"
      sha256               = filesha256("tests/fixtures/release.zip")
      bedrock_profile_arns = "us.amazon.nova-2-lite-v1:0=arn:aws:bedrock:us-west-2:338414773271:application-inference-profile/mockprofile,us.anthropic.claude-opus-5-5=arn:aws:bedrock:us-west-2:338414773271:application-inference-profile/mockprofile,us.openai.gpt-6.1-terra=arn:aws:bedrock:us-west-2:338414773271:application-inference-profile/mockprofile"
    }
    error_message = "The pointer carries exactly the five fields the host checks."
  }
}

# Whoever can write a release or the pointer gets root on the host, so only
# the merge's deploy role may, and only the host reports a result.
run "release_bucket_writers" {
  command = plan

  assert {
    condition     = local.release_writer_arns == ["arn:aws:iam::338414773271:role/psd-deploy-psd401-prr-prod"]
    error_message = "Only the deploy role writes releases/ and current.json."
  }
  assert {
    condition     = local.status_writer_arns == ["arn:aws:iam::338414773271:role/psd401-prr-prod-runtime"]
    error_message = "Only the host's runtime role writes status/."
  }
}

run "release_request_is_a_run_id" {
  command = plan

  variables {
    release_request = "1; reboot"
  }

  expect_failures = [var.release_request]
}

run "release_id_is_a_full_sha" {
  command = plan

  variables {
    release_id = "main"
  }

  expect_failures = [var.release_id]
}

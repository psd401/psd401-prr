# The production host: one EC2 instance whose root volume holds PostgreSQL,
# Redis and the append-only audit trail, behind an Elastic IP that answers
# for the public hostname. Adopted in place from the CDK stack (ADR 0005);
# see imports.tf. Nothing here may force a replacement of the instance.

# psd-aws-infra owns the VPC and the subnet (standard 08, "Shared network").
data "aws_subnet" "host" {
  tags = {
    "psd:shared" = "network"
    Name         = local.name
  }
}

resource "aws_security_group" "host" {
  # Checkov folds the rule resources below into the group, so their skips
  # are repeated here.
  # checkov:skip=CKV_AWS_260:Redirect and ACME only (exceptions.yml#prr-http-redirect)
  # checkov:skip=CKV_AWS_382:Outbound to AWS, Google and package mirrors (exceptions.yml#prr-host-egress)
  name        = local.name
  description = "Public records request host, prod"
  vpc_id      = data.aws_subnet.host.vpc_id

  # Rules are their own resources below; an inline rule here would fight
  # them on every plan.
}

resource "aws_vpc_security_group_ingress_rule" "https" {
  security_group_id = aws_security_group.host.id
  description       = "Requester and staff web traffic"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_ingress_rule" "http" {
  # checkov:skip=CKV_AWS_260:Redirect and ACME only (exceptions.yml#prr-http-redirect)
  security_group_id = aws_security_group.host.id
  description       = "ACME HTTP-01 challenge and the redirect to HTTPS"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_egress_rule" "all" {
  # checkov:skip=CKV_AWS_382:Outbound to AWS, Google and package mirrors (exceptions.yml#prr-host-egress)
  security_group_id = aws_security_group.host.id
  description       = "Allow all outbound traffic by default"
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_instance" "host" {
  # checkov:skip=CKV_AWS_88:Public web front end behind an Elastic IP (exceptions.yml#prr-host-public-ip)
  # checkov:skip=CKV_AWS_126:Off as under CDK (exceptions.yml#prr-host-monitoring)
  # checkov:skip=CKV_AWS_135:t3a is EBS-optimized by default (exceptions.yml#prr-host-monitoring)
  ami                     = "ami-0ac74609c6396bed3"
  instance_type           = "t3a.large"
  subnet_id               = data.aws_subnet.host.id
  vpc_security_group_ids  = [aws_security_group.host.id]
  iam_instance_profile    = aws_iam_instance_profile.host.name
  disable_api_termination = true
  monitoring              = false

  credit_specification {
    cpu_credits = "unlimited"
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = 50
    encrypted             = true
    delete_on_termination = false
  }

  tags = {
    Name = local.name
    # The shared AWS Backup plan in psd-aws-infra selects on this tag
    # (standard 08, "Backups"); daily, 14 kept. The CIO accepted the daily
    # recovery point on 2026-12-18 (ADR 0005, "Recovery point").
    "psd:backup" = "daily-14d"
  }

  # The root volume is the database. A new AMI, a changed first-boot script
  # or a key pair change would each replace the instance, so none of them is
  # ever applied here: a rebuild is its own planned change (docs/aws-deploy.md).
  lifecycle {
    prevent_destroy = true
    ignore_changes  = [ami, user_data, user_data_base64, key_name]
  }
}

resource "aws_eip_association" "host" {
  # The allocation itself belongs to psd-aws-infra (its elastic_ips list).
  allocation_id = "eipalloc-0f263927cd1983f48"
  instance_id   = aws_instance.host.id
}

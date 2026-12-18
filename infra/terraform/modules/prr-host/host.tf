# The one EC2 host: Caddy, Django, Celery and PostgreSQL in Compose. Its root
# volume holds the live database and the audit trail, so the instance is never
# replaced (psd-dev-standards standard 08, "EC2 hosts").

resource "aws_security_group" "host" {
  name        = "${var.repo}-${var.environment}"
  description = "Public records request host, prod"
  vpc_id      = var.vpc_id
}

# The host is the public web front end: its Elastic IP serves the requester
# form and the staff app, with no load balancer (exceptions.yml
# prr-host-public-ip). Nothing else is open: access is Session Manager only.
resource "aws_vpc_security_group_ingress_rule" "http" {
  #checkov:skip=CKV_AWS_260:Port 80 serves only the ACME HTTP-01 challenge and Caddy's redirect to 443
  security_group_id = aws_security_group.host.id
  description       = "ACME HTTP-01 challenge and the redirect to HTTPS"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_ingress_rule" "https" {
  security_group_id = aws_security_group.host.id
  description       = "Requester and staff web traffic"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_egress_rule" "all" {
  security_group_id = aws_security_group.host.id
  description       = "Allow all outbound traffic by default"
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

# Kept at import (the CIO, 2026-12-18). Port 22 is closed to every source, so
# the key admits no one from outside; Session Manager is the way in.
data "aws_key_pair" "host" {
  key_name           = "${var.repo}-${var.environment}"
  include_public_key = true
}

resource "aws_key_pair" "host" {
  key_name   = data.aws_key_pair.host.key_name
  public_key = data.aws_key_pair.host.public_key
}

resource "aws_instance" "host" {
  #checkov:skip=CKV_AWS_126:Detailed monitoring isn't needed; the host reports its own health metrics to PSD401/PRR
  #checkov:skip=CKV_AWS_135:t3a instances are EBS-optimized by default
  ami                     = var.host_ami
  instance_type           = "t3a.large"
  availability_zone       = "us-west-2a"
  subnet_id               = var.subnet_id
  vpc_security_group_ids  = [aws_security_group.host.id]
  iam_instance_profile    = aws_iam_instance_profile.runtime.name
  key_name                = aws_key_pair.host.key_name
  disable_api_termination = true

  credit_specification {
    cpu_credits = "unlimited"
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  root_block_device {
    volume_size           = 50
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = false
  }

  tags = {
    Name = "${var.repo}-${var.environment}"
    # The CDK snapshot policy selects the host by this tag until psd:backup
    # replaces it (standard 08, "Backups").
    "psd401-prr-backup" = var.environment
  }

  lifecycle {
    prevent_destroy = true
    # The host was launched once from CDK's user data and image. Both only
    # matter at launch; changing either here would stop or replace the host.
    ignore_changes = [ami, user_data, user_data_base64]
  }
}

resource "aws_eip_association" "host" {
  allocation_id = var.elastic_ip_allocation_id
  instance_id   = aws_instance.host.id
}

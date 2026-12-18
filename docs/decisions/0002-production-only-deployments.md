# ADR 0002: production-only direct CDK deployments

> Values in angle brackets (`<dev-host>`) stand in for internal names and addresses
> (standards/22 Part E). This repo is not private, so it keeps no `docs/restricted/`;
> the values are with each system's owner.

- **Status:** Accepted; the deploy mechanism superseded 2026-12-18 by [ADR 0005](0005-terraform-ci-apply.md)
- **Date:** 2026-08-25

> **Superseded in part (2026-12-18).** Production still has one target and
> nothing runs between merge and deploy. The deploy is no longer a CDK command
> from a laptop: merging to `main` runs `.github/workflows/terraform-prod.yml`,
> which applies the saved Terraform plan through psd-aws-infra's deploy role
> once the `prod` environment's reviewer approves (psd-dev-standards standard
> 08; the CIO, 2026-12-18). That apply is the release, with the same backup,
> migration, health handling and rollback. See `docs/aws-deploy.md`. The
> decision below is kept as it was made.

## Decision

`prr.psd401.net` is the only deployment target. The retired
`<dev-host>` environment is not part of application delivery.

After application changes merge to `main`, deploy with one command:

```bash
cd infra/cdk && bunx cdk deploy psd401-prr-prod --require-approval never --profile psd401-prr-prod
```

Nothing runs between merge and that command.

CDK owns the application source asset and container rollout. Backup, migration,
health handling, and automatic rollback are internal steps of the same CDK
operation.

## Consequences

- A merged change can move directly to production with the CDK command.
- Development and CI validation do not authorize or block deployment.
- No application source is copied manually to the host.
- The existing production host and private runtime configuration are reused.

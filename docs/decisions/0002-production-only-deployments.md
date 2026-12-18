# ADR 0002: production-only direct CDK deployments

> Values in angle brackets (`<dev-host>`) stand in for internal names and addresses
> (standards/22 Part E). This repo is not private, so it keeps no `docs/restricted/`;
> the values are with each system's owner.

- **Status:** Accepted
- **Date:** 2026-08-25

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

## Amendment, 2026-12-18: the command runs from GitHub

The CIO chose to run that same command from GitHub instead of a laptop
(psd-dev-standards 08, "Deploy roles and OIDC"). `.github/workflows/deploy.yml`
runs it on every merge to `main`, after the `prod` GitHub Environment's
required reviewer approves, signed in through GitHub OIDC as
`psd-deploy-psd401-prr-prod`. psd401/psd-aws-infra manages that role, and it
may only assume the account's CDK bootstrap roles; the CDK boundary exception
is `psd401-prr-cdk-deploy` in that repository's `exceptions.yml`. The reviewer's
approval is the standard's prod gate, not a release check: still nothing runs
between merge and the command. Running it locally with `--profile` is a person's
break-glass only, recorded in an issue (docs/aws-deploy.md).

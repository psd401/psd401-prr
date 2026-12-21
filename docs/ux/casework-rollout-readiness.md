# Casework rollout completion

Issue #154 completed the rebuilt casework experience: role journeys,
accessibility, bounded 2,000-message behavior, PostgreSQL performance budgets,
staff guidance, and production rollout.

The implementation is merged and live at `prr.psd401.net`. The deployed merge
commit is `fd5ae4d002d232e91215cabe3287e918d193c326`.

Future application releases deploy by merging to `main`: the `Deploy`
workflow (`.github/workflows/deploy.yml`, [ADR 0005](../decisions/0005-terraform-migration.md))
runs once a reviewer approves the `prod` environment. Nothing runs between
merge and that workflow. Its release step takes a backup, runs migrations,
replaces the containers, checks health, and rolls back automatically on
failure.

Staff guidance remains in
[docs/casework-staff-guide.md](../casework-staff-guide.md), and the acceptance
record remains in [docs/ux/casework-uat.md](casework-uat.md).

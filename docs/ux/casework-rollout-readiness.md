# Casework rollout completion

Issue #154 completed the rebuilt casework experience: role journeys,
accessibility, bounded 2,000-message behavior, PostgreSQL performance budgets,
staff guidance, and production rollout.

The implementation is merged and live at `prr.psd401.net`. The deployed merge
commit is `fd5ae4d002d232e91215cabe3287e918d193c326`.

Future application releases ship on merge through the `Deploy` workflow
(`.github/workflows/deploy.yml`), which runs the single production CDK deploy
behind the `prod` environment's approval ([aws-deploy.md](../aws-deploy.md)).
Nothing runs between merge and that workflow. CDK performs backup, migration,
container replacement, health handling, and automatic rollback inside it.

Staff guidance remains in
[docs/casework-staff-guide.md](../casework-staff-guide.md), and the acceptance
record remains in [docs/ux/casework-uat.md](casework-uat.md).

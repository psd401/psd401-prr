// ABOUTME: Least-privilege Bedrock grant for the production runtime role.
// ABOUTME: PRR's own application inference profiles over an allow-list of US system profiles.

import * as bedrock from "aws-cdk-lib/aws-bedrock";
import * as iam from "aws-cdk-lib/aws-iam";
import type { Construct } from "constructs";

export const ADVISORY_BEDROCK_REGION = "us-west-2";

/**
 * Every model the advisory settings may name. A model not listed here is an
 * AccessDenied in production, which the application records as a failed
 * run -- never a wrong proposal. Each profile routes only to US regions, so
 * request and record text stays in the United States. Keep this list in step
 * with docs/advisory-ai.md (a backend test checks the two agree).
 */
export const ADVISORY_BEDROCK_MODELS = [
  { profileId: "us.amazon.nova-2-lite-v1:0", foundationModelId: "amazon.nova-2-lite-v1:0" },
  { profileId: "us.anthropic.claude-opus-5-5", foundationModelId: "anthropic.claude-opus-5-5" },
  { profileId: "us.anthropic.claude-fable-5-1", foundationModelId: "anthropic.claude-fable-5-1" },
  { profileId: "us.anthropic.claude-sonnet-5-5", foundationModelId: "anthropic.claude-sonnet-5-5" },
  { profileId: "us.anthropic.claude-haiku-5-5", foundationModelId: "anthropic.claude-haiku-5-5" },
  { profileId: "us.openai.gpt-6.1-sol", foundationModelId: "openai.gpt-6.1-sol" },
  { profileId: "us.openai.gpt-6.1-terra", foundationModelId: "openai.gpt-6.1-terra" },
] as const;

const DESTINATION_REGIONS = ["us-east-1", "us-east-2", "us-west-2"] as const;

/** `psd401-prr-<env>-<profile>`, in the characters a profile name allows. */
export function advisoryProfileName(envName: string, profileId: string): string {
  return `psd401-prr-${envName}-${profileId.replace(/[^0-9A-Za-z]+/g, "-")}`;
}

/**
 * One Bedrock application inference profile per approved model, copied from
 * its US system profile, and the runtime grant to call through them.
 *
 * psd-aws-infra's runtime-role boundary (modules/app-bootstrap,
 * BedrockInvokeOwnProfiles and BedrockInvokeThroughProfiles) lets an app call
 * a model only through an application inference profile tagged with its own
 * psd:repo, which `Tags.of(app)` puts on these. The system profile and the
 * foundation models behind it are granted only for calls made through the
 * matching application profile (`bedrock:InferenceProfileArn`).
 *
 * Returns the deployment's `PRR_BEDROCK_PROFILE_ARNS` value: `<model>=<arn>`
 * pairs, comma separated (config/bedrock_profiles.py).
 */
export function grantAdvisoryBedrockInference(
  scope: Construct,
  role: iam.Role,
  account: string,
  envName: string,
): string {
  // Read-only: verify_advisory_ai confirms the account's data retention mode
  // is `none` (zero retention, district decision 2026-11-05) before any model
  // is verified. The mode itself is an account setting no CDK resource holds;
  // the runtime role can read it but never change it.
  role.addToPolicy(
    new iam.PolicyStatement({
      actions: ["bedrock:GetAccountDataRetention"],
      resources: ["*"],
    }),
  );
  const pairs: string[] = [];
  const profileArns: string[] = [];
  const throughResources: string[] = [];
  for (const model of ADVISORY_BEDROCK_MODELS) {
    const systemProfileArn =
      `arn:aws:bedrock:${ADVISORY_BEDROCK_REGION}:${account}:inference-profile/` +
      model.profileId;
    const profile = new bedrock.CfnApplicationInferenceProfile(
      scope,
      `AdvisoryProfile-${model.profileId.replace(/[^0-9A-Za-z]+/g, "")}`,
      {
        inferenceProfileName: advisoryProfileName(envName, model.profileId),
        description: `PRR ${envName} advisory calls to ${model.profileId}`,
        modelSource: { copyFrom: systemProfileArn },
      },
    );
    profileArns.push(profile.attrInferenceProfileArn);
    throughResources.push(
      systemProfileArn,
      ...DESTINATION_REGIONS.map(
        (region) =>
          `arn:aws:bedrock:${region}::foundation-model/${model.foundationModelId}`,
      ),
    );
    pairs.push(`${model.profileId}=${profile.attrInferenceProfileArn}`);
  }
  // Two statements, not two per model: the role's inline policy is near
  // IAM's 10,240-character limit. Each application profile is bound to the
  // one system profile it was copied from, so a call through any of them
  // reaches only that model.
  role.addToPolicy(
    new iam.PolicyStatement({
      actions: ["bedrock:InvokeModel"],
      resources: profileArns,
    }),
  );
  role.addToPolicy(
    new iam.PolicyStatement({
      actions: ["bedrock:InvokeModel"],
      resources: throughResources,
      conditions: {
        StringEquals: { "bedrock:InferenceProfileArn": profileArns },
      },
    }),
  );
  return pairs.join(",");
}

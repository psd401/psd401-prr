// ABOUTME: Holds Terraform's release command to the one CDK renders, until CDK
// ABOUTME: is retired, so a change to either can't ship from only one of them.

import { expect, test } from "bun:test";
import { App } from "aws-cdk-lib";
import { Template } from "aws-cdk-lib/assertions";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { prodConfig } from "../lib/config";
import { PrrHostingStack } from "../lib/prr-hosting-stack";

const TEMPLATE = join(
  __dirname,
  "../../terraform/modules/prr-host/templates/release.sh.tftpl",
);

type Part = string | Record<string, unknown>;

// infra/terraform/modules/prr-host/templates/release.sh.tftpl is CDK's
// command with four inputs made Terraform variables: where the release zip
// is, the release's id, and the advisory profile map. Everything else is
// CDK's text, with Terraform's template markers escaped.
function terraformTemplateFromCdk(parts: readonly Part[], assetHash: string): string {
  const escape = (text: string) =>
    // A replacer function: in a replacement string "$$" means one "$".
    text.replaceAll("${", () => "$${").replaceAll("%{", () => "%%{");
  const first = parts.findIndex((part) => typeof part !== "string");
  const last = parts.length - 1 - [...parts].reverse().findIndex((part) => typeof part !== "string");
  const key = "'PRR_BEDROCK_PROFILE_ARNS': '";
  const before = parts[first - 1] as string;
  const after = parts[last + 1] as string;
  let body =
    parts.slice(0, first - 1).map((part) => escape(part as string)).join("") +
    escape(before.slice(0, before.lastIndexOf(key) + key.length)) +
    "${bedrock_profile_arns}" +
    escape(after) +
    parts.slice(last + 2).map((part) => escape(part as string)).join("");
  const assetBucket = `cdk-hnb659fds-assets-${prodConfig.account}-${prodConfig.region}`;
  body = body
    .replace(`asset_bucket=${assetBucket}`, () => "asset_bucket=${release_bucket}")
    .replace(`asset_key=${assetHash}.zip`, () => "asset_key=${release_key}")
    .replace(`release=/srv/prr/cdk-releases/${assetHash}`, () => "release=/srv/prr/cdk-releases/${release_id}")
    .replace(`version=${assetHash.slice(0, 40)}`, () => "version=${release_id}");
  return body;
}

test("Terraform's release command is CDK's, with the release as its input", () => {
  const template = Template.fromStack(
    new PrrHostingStack(new App(), "psd401-prr-prod", prodConfig),
  ).toJSON();
  const association = template.Resources.ApplicationDeployment.Properties;
  const join = association.Parameters.commands[0]["Fn::Join"];
  expect(join[0]).toBe("");
  const assetHash = template.Outputs.ApplicationAssetHash.Value as string;
  const expected = terraformTemplateFromCdk(join[1] as Part[], assetHash);

  expect(expected).not.toContain(assetHash);
  expect(expected).not.toContain("cdk-hnb659fds");
  expect(readFileSync(TEMPLATE, "utf8")).toBe(expected);
}, 30_000);

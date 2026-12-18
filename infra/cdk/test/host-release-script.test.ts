// ABOUTME: Holds the host's release script to the command CDK renders, until CDK
// ABOUTME: is retired, so a change to either can't ship from only one of them.

import { expect, test } from "bun:test";
import { App } from "aws-cdk-lib";
import { Template } from "aws-cdk-lib/assertions";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { prodConfig } from "../lib/config";
import { hostReleaseScriptFromCdk, type ReleasePart } from "../lib/host-release-script";
import { PrrHostingStack } from "../lib/prr-hosting-stack";

const HOST_SCRIPT = join(__dirname, "../../aws/prr-release.sh");

test("the host's release script is CDK's, with the release as its input", () => {
  const template = Template.fromStack(
    new PrrHostingStack(new App(), "psd401-prr-prod", prodConfig),
  ).toJSON();
  const association = template.Resources.ApplicationDeployment.Properties;
  const joined = association.Parameters.commands[0]["Fn::Join"];
  expect(joined[0]).toBe("");
  const assetHash = template.Outputs.ApplicationAssetHash.Value as string;
  const expected = hostReleaseScriptFromCdk(
    joined[1] as ReleasePart[],
    assetHash,
    `cdk-hnb659fds-assets-${prodConfig.account}-${prodConfig.region}`,
  );

  expect(expected).not.toContain(assetHash);
  expect(expected).not.toContain("cdk-hnb659fds");
  expect(expected).toContain("os.environ['PRR_RELEASE_BEDROCK_PROFILE_ARNS']");
  expect(readFileSync(HOST_SCRIPT, "utf8")).toBe(expected);
}, 30_000);

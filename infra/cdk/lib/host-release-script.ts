// ABOUTME: Renders the host's release script (infra/aws/prr-release.sh) from the
// ABOUTME: command CDK's release association runs, so the two can't drift apart.

export type ReleasePart = string | Record<string, unknown>;

const PROFILE_KEY = "'PRR_BEDROCK_PROFILE_ARNS': '";

// CDK's command with its four deploy-time inputs read from the environment the
// release pull sets (infra/aws/run-release-pull.sh): the release's id, where
// its zip is, and the advisory profile map. Everything else is CDK's text.
export function hostReleaseScriptFromCdk(
  parts: readonly ReleasePart[],
  assetHash: string,
  assetBucket: string,
): string {
  const first = parts.findIndex((part) => typeof part !== "string");
  const last = parts.length - 1 - [...parts].reverse().findIndex((part) => typeof part !== "string");
  const before = parts[first - 1] as string;
  const after = parts[last + 1] as string;
  const keyAt = before.lastIndexOf(PROFILE_KEY);
  if (keyAt < 0 || !after.startsWith("'")) {
    throw new Error("the advisory profile map is not where the host script expects it");
  }
  const head = before.slice(0, keyAt);
  const heredoc = head.lastIndexOf("<<'PY'\nimport pathlib\n");
  if (heredoc < 0) throw new Error("the environment-file heredoc moved");
  const insertAt = heredoc + "<<'PY'\n".length;
  let body =
    (parts.slice(0, first - 1) as string[]).join("") +
    head.slice(0, insertAt) +
    "import os\n" +
    head.slice(insertAt) +
    "'PRR_BEDROCK_PROFILE_ARNS': os.environ['PRR_RELEASE_BEDROCK_PROFILE_ARNS']" +
    after.slice(1) +
    (parts.slice(last + 2) as string[]).join("");
  const replacements: [string, string][] = [
    [`asset_bucket=${assetBucket}`, 'asset_bucket="${PRR_RELEASE_BUCKET:?}"'],
    [`asset_key=${assetHash}.zip`, 'asset_key="${PRR_RELEASE_KEY:?}"'],
    [`release=/srv/prr/cdk-releases/${assetHash}`, 'release="/srv/prr/cdk-releases/${PRR_RELEASE_ID:?}"'],
    [`version=${assetHash.slice(0, 40)}`, 'version="${PRR_RELEASE_ID:?}"'],
  ];
  for (const [from, to] of replacements) {
    if (!body.includes(from)) throw new Error(`missing ${from}`);
    body = body.replace(from, () => to);
  }
  return body;
}

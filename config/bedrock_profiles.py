"""PRR_BEDROCK_PROFILE_ARNS: the app's own Bedrock application inference profiles.

ADR 0005: psd-aws-infra's instance boundary lets the host invoke a model only
through an application inference profile tagged as the app's. Terraform
creates one per allow-listed model and the deploy writes this map, from each
model's US system profile ID (the value the district picks in Settings) to
its profile's ARN. An infrastructure address, so it is read here rather than
from the settings store. Anything but that shape stops the process at start.
"""

import json
import re

from django.core.exceptions import ImproperlyConfigured

_PROFILE_ARN = re.compile(
    r"arn:aws:bedrock:[a-z0-9-]+:[0-9]{12}:application-inference-profile/[a-z0-9]+"
)


def parse_bedrock_profile_arns(value: str) -> dict[str, str]:
    if not value.strip():
        return {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ImproperlyConfigured("PRR_BEDROCK_PROFILE_ARNS must be a JSON object.") from error
    if not isinstance(parsed, dict):
        raise ImproperlyConfigured("PRR_BEDROCK_PROFILE_ARNS must be a JSON object.")
    for model, arn in parsed.items():
        if not model or not isinstance(arn, str) or _PROFILE_ARN.fullmatch(arn) is None:
            raise ImproperlyConfigured(
                "PRR_BEDROCK_PROFILE_ARNS maps model IDs to application inference profile ARNs only."
            )
    return parsed

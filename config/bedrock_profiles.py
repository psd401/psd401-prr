"""Parse ``PRR_BEDROCK_PROFILE_ARNS``: the approved model -> profile map.

The production stack creates one Bedrock application inference profile per
approved US system profile (``infra/cdk/lib/advisory-bedrock.ts``) and the
deployment writes their ARNs here as ``<model>=<arn>`` pairs, comma
separated. psd-aws-infra's runtime-role boundary only lets PRR invoke a model
through an application inference profile tagged as its own, so the Converse
call is routed through the mapped ARN. An infrastructure address, so it lives
in ``config/`` rather than the settings store.
"""

import re

from django.core.exceptions import ImproperlyConfigured

_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", flags=re.ASCII)
_PROFILE_ARN = re.compile(
    r"arn:aws:bedrock:[a-z0-9-]+:[0-9]{12}:application-inference-profile/[a-z0-9]{1,64}",
    flags=re.ASCII,
)


def parse_bedrock_profile_arns(value: str) -> dict[str, str]:
    """Return ``{model: application inference profile ARN}``; blank is ``{}``."""
    value = value.strip()
    if not value:
        return {}
    mapping: dict[str, str] = {}
    for pair in value.split(","):
        model, separator, arn = pair.strip().partition("=")
        if (
            not separator
            or _MODEL.fullmatch(model) is None
            or _PROFILE_ARN.fullmatch(arn) is None
            or model in mapping
        ):
            raise ImproperlyConfigured(
                "PRR_BEDROCK_PROFILE_ARNS must be comma-separated model=ARN pairs, "
                "one per model, each ARN an application inference profile."
            )
        mapping[model] = arn
    return mapping

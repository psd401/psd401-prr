# ABOUTME: Finds host names under the district domain in a file's text, so a
# ABOUTME: guard test can refuse retired hosts without spelling them out.
import re

# Production is the only environment (ADR 0002) and the only district host the
# deployment and identity files may name.
PRODUCTION_HOST = "prr.psd401.net"

# A host under the district domain: at least one label before it, and not the
# domain part of a mail address. The retired hosts are caught by this pattern
# rather than named, because this repo is public and a district host with no
# public DNS record of its own is restricted detail (psd-dev-standards
# standards/22 Part E).
_DISTRICT_HOST = re.compile(
    r"(?<![@\w.-])((?:[a-z0-9-]+\.)+psd401\.net)\b", re.IGNORECASE
)


def district_hosts(text: str) -> set[str]:
    """Every district host name in ``text``, lowercased."""
    return {host.lower() for host in _DISTRICT_HOST.findall(text)}

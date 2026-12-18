import ssl

from django.conf import settings
from django.core.checks import Error, Tags, Warning, register

INSECURE_SECRET_KEYS = {"", "dev-only", "change-me", "build-only"}


# The Gmail transport's startup check is gone, in three steps.
#
# Phase A took the enable switch, so startup could no longer ask "is Gmail
# on?" -- an administrator may turn it on minutes later without a redeploy --
# and the keyless-impersonation requirement became a prerequisite the settings
# store enforces before it will enable the transport.
#
# Phase B took the mailbox, so the address checks (api.E017: a valid address,
# at most the 100 characters the correspondence provider-account column holds)
# became part of its registry type, enforced on the save path.
#
# Phase C took the credentials file (api.E018). "No private key outside
# development" is not something a startup check can decide about a value that
# changes without a restart, and it never needed to: it is enforced where it
# always mattered, in ``apps.integrations.gmail.client._credentials``, which
# refuses to build a credential from a key file while DEBUG is false no
# matter what is configured.


@register(Tags.security, deploy=True)
def production_security_checks(app_configs, **kwargs):
    if settings.PRR_DEPLOYMENT_MODE != "production":
        return []

    errors = []
    if settings.DEBUG:
        errors.append(
            Error(
                "DJANGO_DEBUG must be false outside the explicit development environment.",
                id="api.E015",
            )
        )
    if settings.SECRET_KEY in INSECURE_SECRET_KEYS or len(settings.SECRET_KEY) < 50:
        errors.append(
            Error(
                "DJANGO_SECRET_KEY must be a unique high-entropy production secret.",
                id="api.E001",
            )
        )
    if not settings.SECURE_SSL_REDIRECT:
        errors.append(
            Error(
                "SECURE_SSL_REDIRECT must be enabled outside local development.",
                id="api.E002",
            )
        )
    if not settings.SESSION_COOKIE_SECURE:
        errors.append(
            Error(
                "SESSION_COOKIE_SECURE must be enabled outside local development.",
                id="api.E003",
            )
        )
    if not settings.CSRF_COOKIE_SECURE:
        errors.append(
            Error(
                "CSRF_COOKIE_SECURE must be enabled outside local development.",
                id="api.E004",
            )
        )
    if "*" in settings.ALLOWED_HOSTS:
        errors.append(
            Error(
                "ALLOWED_HOSTS must list exact production hostnames; '*' is forbidden.",
                id="api.E005",
            )
        )
    # The sign-in checks (api.E006 through api.E010) moved with their
    # subjects in Phase C. A system check runs once, at process start,
    # against the environment; these values are now settings an Application
    # Admin changes in seconds, so a startup verdict about them would be
    # stale before it was useful and could not be re-run without a redeploy.
    # They are enforced where the change happens instead: the sign-in mode
    # and the OAuth client are checked by the lockout rule on the save path
    # (apps.configuration.signin), which refuses any change that would leave
    # nobody able to sign in, and refuses local password sign-in on
    # production. The break-glass switches api.E010 judged are gone. The Alta
    # HTTPS rule (api.E016) is the stored setting's own pattern.
    if not getattr(settings, "PRR_CONVERTER_SANDBOX_URL", ""):
        errors.append(
            Error(
                "PRR_CONVERTER_SANDBOX_URL must name the converter sandbox in "
                "production: untrusted files are never converted next to the "
                "application's credentials.",
                id="api.E020",
            )
        )
    return errors


# OpenSSL 3.5 is the first release that offers the hybrid X25519MLKEM768 key
# exchange by default, so the app's outbound TLS (Google, S3, Aware) is
# post-quantum only on 3.5 or later. The image's Debian 13 base ships it; this
# warns if a base-image change ever drops it.
PQ_OPENSSL_MINIMUM = (3, 5)


@register(Tags.security, deploy=True)
def post_quantum_tls_checks(app_configs, **kwargs):
    if settings.PRR_DEPLOYMENT_MODE != "production":
        return []
    if tuple(ssl.OPENSSL_VERSION_INFO[:2]) >= PQ_OPENSSL_MINIMUM:
        return []
    return [
        Warning(
            f"{ssl.OPENSSL_VERSION} cannot offer post-quantum (ML-KEM) key "
            "exchange on outbound TLS; build on a base image with OpenSSL "
            "3.5 or later.",
            id="api.W021",
        )
    ]


# The advisory models' Bedrock application inference profiles
# (config/bedrock_profiles.py). The deployment writes the map on every
# release; without it, each model call is denied at IAM, because PRR's runtime
# grant covers only its own profiles. A warning, not an error: advisory AI is
# optional, and the records system must not refuse to start over it.
@register(Tags.security, deploy=True)
def bedrock_profile_checks(app_configs, **kwargs):
    if settings.PRR_DEPLOYMENT_MODE != "production":
        return []
    if settings.PRR_BEDROCK_PROFILE_ARNS:
        return []
    return [
        Warning(
            "PRR_BEDROCK_PROFILE_ARNS is empty in production, so every advisory "
            "model call will be denied: the deployment writes it to .env.app "
            "(infra/cdk/lib/advisory-bedrock.ts).",
            id="api.W022",
        )
    ]

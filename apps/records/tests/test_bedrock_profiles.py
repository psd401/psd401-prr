"""PRR calls Bedrock through its own application inference profiles.

psd-aws-infra's runtime-role boundary (modules/app-bootstrap,
BedrockInvokeOwnProfiles and BedrockInvokeThroughProfiles) lets an app's
runtime roles invoke a model only through an application inference profile
tagged as the app's own. The stack creates one per approved model and the
deployment writes their ARNs to ``PRR_BEDROCK_PROFILE_ARNS``. Settings,
runs, and the docs keep naming the US system profile (``us.…``); only the
Converse call is routed through the mapped ARN.
"""

import contextlib
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings

from apps.records.advisory_ai import (
    AdvisoryProviderError,
    bedrock_model_target,
    invoke_advisory_model,
)
from apps.records.models import AdvisoryRun
from config.bedrock_profiles import parse_bedrock_profile_arns

OPUS = "us.anthropic.claude-opus-5-5"
NOVA = "us.amazon.nova-2-lite-v1:0"
OPUS_ARN = "arn:aws:bedrock:us-west-2:338414773271:application-inference-profile/a1b2c3d4e5f6"
NOVA_ARN = "arn:aws:bedrock:us-west-2:338414773271:application-inference-profile/0f9e8d7c6b5a"


class ParseBedrockProfileArnsTests(SimpleTestCase):
    def test_blank_is_no_mapping(self):
        self.assertEqual(parse_bedrock_profile_arns(""), {})
        self.assertEqual(parse_bedrock_profile_arns("   "), {})

    def test_parses_comma_separated_model_equals_arn_pairs(self):
        self.assertEqual(
            parse_bedrock_profile_arns(f"{NOVA}={NOVA_ARN},{OPUS}={OPUS_ARN}"),
            {NOVA: NOVA_ARN, OPUS: OPUS_ARN},
        )

    def test_rejects_anything_but_an_application_inference_profile_arn(self):
        for value in (
            f"{OPUS}=arn:aws:bedrock:us-west-2:338414773271:inference-profile/{OPUS}",
            f"{OPUS}=arn:aws:bedrock:us-west-2::foundation-model/anthropic.claude-opus-5-5",
            f"{OPUS}=",
            f"={OPUS_ARN}",
            OPUS,
            f"{OPUS}={OPUS_ARN},{OPUS}={NOVA_ARN}",
            f"bad model!={OPUS_ARN}",
        ):
            with self.subTest(value=value), self.assertRaises(ImproperlyConfigured):
                parse_bedrock_profile_arns(value)


class BedrockModelTargetTests(SimpleTestCase):
    @override_settings(PRR_BEDROCK_PROFILE_ARNS={})
    def test_without_a_mapping_the_model_is_called_as_named(self):
        self.assertEqual(bedrock_model_target(OPUS), OPUS)

    @override_settings(PRR_BEDROCK_PROFILE_ARNS={OPUS: OPUS_ARN})
    def test_a_mapped_model_is_called_through_its_profile(self):
        self.assertEqual(bedrock_model_target(OPUS), OPUS_ARN)

    @override_settings(PRR_BEDROCK_PROFILE_ARNS={OPUS: OPUS_ARN})
    def test_with_a_mapping_an_unmapped_model_fails_closed(self):
        with self.assertRaises(AdvisoryProviderError) as raised:
            bedrock_model_target(NOVA)
        self.assertEqual(raised.exception.code, "provider_rejected")


@override_settings(
    PRR_AI_ADVISORY_ENABLED=True,
    PRR_AI_PROVIDER="bedrock",
    PRR_AI_AWS_REGION="us-west-2",
    PRR_AI_MODEL=NOVA,
    PRR_AI_MAX_RESPONSE_BYTES=65_536,
    PRR_BEDROCK_PROFILE_ARNS={NOVA: NOVA_ARN},
)
class ConverseThroughProfileTests(TestCase):
    def test_converse_names_the_profile_while_nova_rules_follow_the_model(self):
        with patch("apps.records.advisory_ai.boto3.client") as client_factory:
            client_factory.return_value.get_account_data_retention.return_value = {"mode": "none"}
            client_factory.return_value.converse.return_value = {
                "output": {"message": {"content": [{"text": '{"title": "Field contract"}'}]}}
            }
            # The reply's shape is not under test here, only the call.
            with contextlib.suppress(AdvisoryProviderError):
                invoke_advisory_model(
                    AdvisoryRun.Kind.CASE_TITLE,
                    {"request_description": "Test request"},
                    model_identifier=NOVA,
                )
        call = client_factory.return_value.converse.call_args.kwargs
        self.assertEqual(call["modelId"], NOVA_ARN)
        # Nova's temperature rule still keys off the model, not the ARN.
        self.assertEqual(call["inferenceConfig"]["temperature"], 0)

    def test_unmapped_model_sends_nothing(self):
        with patch("apps.records.advisory_ai.boto3.client") as client_factory:
            client_factory.return_value.get_account_data_retention.return_value = {"mode": "none"}
            with self.assertRaises(AdvisoryProviderError):
                invoke_advisory_model(
                    AdvisoryRun.Kind.CASE_TITLE,
                    {"request_description": "Test request"},
                    model_identifier=OPUS,
                )
        client_factory.return_value.converse.assert_not_called()


class BedrockProfileDeployCheckTests(SimpleTestCase):
    """A production process with no profile map warns at start (api.W022).

    A warning, not an error: advisory AI is optional, and the records system
    must not refuse to start over it. Calls still fail closed at IAM; the
    warning names the cause.
    """

    @override_settings(PRR_DEPLOYMENT_MODE="production", PRR_BEDROCK_PROFILE_ARNS={})
    def test_production_without_a_map_warns(self):
        from apps.api.checks import bedrock_profile_checks

        messages = bedrock_profile_checks(None)
        self.assertEqual([message.id for message in messages], ["api.W022"])
        self.assertIn("PRR_BEDROCK_PROFILE_ARNS", messages[0].msg)

    @override_settings(PRR_DEPLOYMENT_MODE="production", PRR_BEDROCK_PROFILE_ARNS={OPUS: OPUS_ARN})
    def test_production_with_a_map_is_quiet(self):
        from apps.api.checks import bedrock_profile_checks

        self.assertEqual(bedrock_profile_checks(None), [])

    @override_settings(PRR_DEPLOYMENT_MODE="development", PRR_BEDROCK_PROFILE_ARNS={})
    def test_outside_production_no_map_is_expected(self):
        from apps.api.checks import bedrock_profile_checks

        self.assertEqual(bedrock_profile_checks(None), [])

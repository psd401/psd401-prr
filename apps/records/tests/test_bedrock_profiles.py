"""Model calls go through the app's own application inference profiles.

ADR 0005: once Terraform owns the host, its runtime role may invoke a model
only through an application inference profile tagged as the app's
(psd-aws-infra's instance boundary). The district still picks models by
their US system profile IDs; the deployment maps each to the app's profile
ARN in PRR_BEDROCK_PROFILE_ARNS, and the run keeps the ID it was given.
"""

import json
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings

from apps.records.advisory_ai import (
    AdvisoryProviderError,
    bedrock_model_id,
    invoke_advisory_model,
)
from apps.records.models import AdvisoryRun
from config.bedrock_profiles import parse_bedrock_profile_arns

SONNET = "us.anthropic.claude-sonnet-5-5"
HAIKU = "us.anthropic.claude-haiku-5-5"
SONNET_PROFILE = "arn:aws:bedrock:us-west-2:123456789012:application-inference-profile/a1b2c3d4e5f6"


class ParseProfileMapTests(SimpleTestCase):
    def test_blank_maps_nothing(self):
        self.assertEqual(parse_bedrock_profile_arns(""), {})
        self.assertEqual(parse_bedrock_profile_arns("  "), {})

    def test_maps_system_profile_ids_to_application_profile_arns(self):
        self.assertEqual(
            parse_bedrock_profile_arns(json.dumps({SONNET: SONNET_PROFILE})),
            {SONNET: SONNET_PROFILE},
        )

    def test_refuses_anything_but_application_profile_arns(self):
        for value in (
            "not json",
            json.dumps([SONNET_PROFILE]),
            json.dumps({SONNET: "arn:aws:bedrock:us-west-2:123456789012:inference-profile/us.anthropic.claude-sonnet-5-5"}),
            json.dumps({SONNET: "arn:aws:bedrock:us-west-2::foundation-model/anthropic.claude-sonnet-5-5"}),
            json.dumps({SONNET: 7}),
            json.dumps({"": SONNET_PROFILE}),
            json.dumps({SONNET: SONNET_PROFILE + "\n"}),
        ):
            with self.subTest(value=value), self.assertRaises(ImproperlyConfigured):
                parse_bedrock_profile_arns(value)


class ModelIdTests(TestCase):
    @override_settings(PRR_BEDROCK_PROFILE_ARNS={SONNET: SONNET_PROFILE})
    def test_a_mapped_model_is_called_through_its_profile(self):
        self.assertEqual(bedrock_model_id(SONNET), SONNET_PROFILE)

    @override_settings(PRR_BEDROCK_PROFILE_ARNS={})
    def test_without_a_map_every_model_keeps_its_id(self):
        self.assertEqual(bedrock_model_id(SONNET), SONNET)

    @override_settings(PRR_BEDROCK_PROFILE_ARNS={SONNET: SONNET_PROFILE})
    def test_with_a_map_a_model_it_lacks_is_refused_not_sent(self):
        """Behind the instance boundary a model with no profile of the app's
        is an AccessDenied that reads as the model refusing. Say what it is."""
        with self.assertRaises(AdvisoryProviderError) as raised:
            bedrock_model_id(HAIKU)
        self.assertEqual(raised.exception.code, "model_not_provisioned")

    @override_settings(
        PRR_AI_ADVISORY_ENABLED=True,
        PRR_AI_AWS_REGION="us-west-2",
        PRR_AI_MODEL=HAIKU,
        PRR_BEDROCK_PROFILE_ARNS={SONNET: SONNET_PROFILE},
    )
    def test_a_run_on_an_unprovisioned_model_never_reaches_bedrock(self):
        with patch("apps.records.advisory_ai.boto3.client") as client_factory:
            client_factory.return_value.get_account_data_retention.return_value = {"mode": "none"}
            with self.assertRaises(AdvisoryProviderError) as raised:
                invoke_advisory_model(
                    AdvisoryRun.Kind.REQUEST_INTENT, {}, model_identifier=HAIKU
                )
        self.assertEqual(raised.exception.code, "model_not_provisioned")
        client_factory.return_value.converse.assert_not_called()

    @override_settings(
        PRR_AI_ADVISORY_ENABLED=True,
        PRR_AI_AWS_REGION="us-west-2",
        PRR_AI_MODEL=SONNET,
        PRR_BEDROCK_PROFILE_ARNS={SONNET: SONNET_PROFILE},
    )
    def test_the_call_names_the_profile_and_budgets_by_the_model(self):
        from apps.records.advisory_ai import max_output_tokens

        with patch("apps.records.advisory_ai.boto3.client") as client_factory:
            client_factory.return_value.get_account_data_retention.return_value = {"mode": "none"}
            client_factory.return_value.converse.return_value = {
                "output": {"message": {"content": [{"text": "{}"}]}}
            }
            try:
                invoke_advisory_model(
                    AdvisoryRun.Kind.REQUEST_INTENT, {}, model_identifier=SONNET
                )
            except AdvisoryProviderError:  # the reply's shape is not what this test checks
                pass
        call = client_factory.return_value.converse.call_args.kwargs
        self.assertEqual(call["modelId"], SONNET_PROFILE)
        self.assertNotIn("temperature", call["inferenceConfig"])
        self.assertEqual(
            call["inferenceConfig"]["maxTokens"],
            max_output_tokens(AdvisoryRun.Kind.REQUEST_INTENT),
        )


class UnprovisionedModelDetailTests(SimpleTestCase):
    def test_the_failed_run_says_the_model_is_not_set_up_not_that_output_failed(self):
        from apps.records.advisory_ai import failure_detail

        detail = failure_detail("model_not_provisioned")
        self.assertEqual(detail, "This model is not set up for this deployment.")
        self.assertNotIn("validation", detail)
        self.assertEqual(
            failure_detail("invalid_model_output"),
            "The advisory result failed local validation.",
        )

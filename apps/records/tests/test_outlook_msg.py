"""The Outlook .msg reader turns a saved email into its headline fields and
body text, and refuses anything it cannot read rather than guessing."""

import datetime as dt

from django.test import SimpleTestCase

from apps.records.outlook_msg import OutlookMessageUnreadable, read_outlook_message

from .outlook_msg_fixture import (
    binary_stream,
    build_msg,
    properties_stream,
    string_stream,
)

SENT = dt.datetime(2026, 3, 2, 17, 30, tzinfo=dt.UTC)


def _msg(*streams, attachments=0):
    storages = {
        f"__attach_version1.0_#{n:08X}": dict([string_stream(0x3707, f"file-{n}.pdf")])
        for n in range(attachments)
    }
    return build_msg(dict(streams), storages)


class OutlookMessageReaderTests(SimpleTestCase):
    def test_reads_subject_sender_sent_time_body_and_attachment_count(self):
        message = read_outlook_message(_msg(
            string_stream(0x0037, "Gym floor damage"),
            string_stream(0x0C1A, "Pat Example"),
            string_stream(0x5D01, "pat@example.org"),
            string_stream(0x1000, "Please include the 2024 leak reports."),
            properties_stream({0x0039: SENT}),
            attachments=2,
        ))

        self.assertEqual(message.subject, "Gym floor damage")
        self.assertEqual(message.sender, "Pat Example <pat@example.org>")
        self.assertEqual(message.sent, SENT)
        self.assertEqual(message.body, "Please include the 2024 leak reports.")
        self.assertEqual(message.attachment_count, 2)
        self.assertFalse(message.body_is_rich_text_only)

    def test_a_long_body_in_regular_sectors_is_read_whole(self):
        body = "Leak report line. " * 500

        message = read_outlook_message(_msg(string_stream(0x1000, body)))

        self.assertEqual(message.body, body.strip())

    def test_the_html_body_becomes_text_when_there_is_no_plain_body(self):
        html = (
            "<html><head><style>p {color: red}</style></head><body>"
            "<p>First&nbsp;line &amp; more</p><div>Second line</div>"
            "<script>alert(1)</script></body></html>"
        )

        message = read_outlook_message(_msg(binary_stream(0x1013, html.encode("utf-8"))))

        self.assertEqual(message.body, "First\xa0line & more\nSecond line")

    def test_a_body_stored_only_as_rich_text_is_flagged_not_read(self):
        message = read_outlook_message(_msg(
            string_stream(0x0037, "Rich text only"),
            binary_stream(0x1009, b"compressed-rtf-bytes"),
        ))

        self.assertEqual(message.body, "")
        self.assertTrue(message.body_is_rich_text_only)

    def test_a_sender_without_a_name_is_the_address(self):
        message = read_outlook_message(_msg(string_stream(0x0C1F, "pat@example.org")))

        self.assertEqual(message.sender, "pat@example.org")

    def test_a_missing_sent_time_falls_back_to_delivery_time(self):
        message = read_outlook_message(_msg(properties_stream({0x0E06: SENT})))

        self.assertEqual(message.sent, SENT)

    def test_bytes_that_are_not_a_compound_file_are_refused(self):
        with self.assertRaises(OutlookMessageUnreadable):
            read_outlook_message(b"%PDF-1.7 not an email")

    def test_a_truncated_compound_file_is_refused(self):
        whole = _msg(string_stream(0x1000, "Body " * 900))

        with self.assertRaises(OutlookMessageUnreadable):
            read_outlook_message(whole[:1024])

    def test_a_compound_file_that_is_not_an_email_is_refused(self):
        with self.assertRaises(OutlookMessageUnreadable):
            read_outlook_message(build_msg({"WordDocument": b"\0" * 100}))


class OutlookMessageRecipientsAndAttachmentsTests(SimpleTestCase):
    def test_reads_to_cc_and_each_attachment_name_and_size(self):
        data = build_msg(
            dict([
                string_stream(0x0E04, "Alex Staff; Sam Staff"),
                string_stream(0x0E03, "Records Office"),
                string_stream(0x1000, "Body."),
            ]),
            {
                "__attach_version1.0_#00000000": dict([
                    string_stream(0x3707, "Leak photos.pdf"),
                    binary_stream(0x3701, b"x" * 1234),
                ]),
                "__attach_version1.0_#00000001": dict([
                    string_stream(0x3704, "SHORT.TXT"),
                ]),
                "__attach_version1.0_#00000002": {},
            },
        )

        message = read_outlook_message(data)

        self.assertEqual(message.to, "Alex Staff; Sam Staff")
        self.assertEqual(message.cc, "Records Office")
        self.assertEqual(
            message.attachments,
            (("Leak photos.pdf", 1234), ("SHORT.TXT", None), ("unnamed", None)),
        )
        self.assertEqual(message.attachment_count, 3)


class OutlookMessageBodyCapTests(SimpleTestCase):
    def test_a_body_longer_than_the_read_cap_is_flagged(self):
        from unittest.mock import patch

        with patch("apps.records.outlook_msg._MAX_PROPERTY_BYTES", 100):
            long_body = read_outlook_message(_msg(string_stream(0x1000, "x" * 200)))
            short_body = read_outlook_message(_msg(string_stream(0x1000, "x" * 20)))

        self.assertTrue(long_body.body_truncated)
        self.assertEqual(len(long_body.body), 50)
        self.assertFalse(short_body.body_truncated)

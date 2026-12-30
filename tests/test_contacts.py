"""Check contact masking without network access or real contacts."""

from ipaddress import IPv6Address
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.contacts import mask
from klaryon.pipeline import run


class ContactTests(unittest.TestCase):
    def test_period_after_a_sentence_does_not_hide_an_address(self):
        for prefix in ("Server.", "...", "See ", "https://", "IP:"):
            self.assertEqual(mask(prefix + "192.0.2.83:8042/"), (prefix + "[IP]:8042/", 1))
        for text in ("999.192.0.2.1", "1192.0.2.1", "192.0.2.1234", "192.0.2.999"):
            self.assertEqual(mask(text), (text, 0))
        html = "<p>The system reported the following host.<span>192.0.2.90</span> Check it.</p>"
        out = filter_document(html, input_format="html")
        self.assertIn("host.[IP] Check", out.text)

    def test_internal_apostrophes_and_percent_signs(self):
        for name in ("O'Neil", "D’Angelo", "desk%mailbox", "case+folder", "üye-yazı"):
            self.assertEqual(mask(f"Ask {name}@example.org."), ("Ask [EMAIL].", 1))
        self.assertEqual(mask("'desk@example.org' or <help@example.com>"),
                         ("'[EMAIL]' or <[EMAIL]>", 2))

    def test_ipv6_keeps_surrounding_syntax_and_counts_mixed_forms_once(self):
        for raw, cleaned in (
            ("2001:db8::2. Next", "[IP]. Next"),
            ("IPv6:2001:db8::99", "IPv6:[IP]"),
            ("IP:2001:DB8::FF: details", "IP:[IP]: details"),
            ("https://[2001:db8:1::1]:443/path", "https://[IP]:443/path"),
            ("[::1]:8080", "[IP]:8080"),
            ("fe80::1%en0.101", "[IP]"),
            ("[fe80::a%25eth0]", "[IP]"),
            ("2001:db8::/32", "[IP]/32"),
            ("::ffff:192.0.2.12", "[IP]"),
            ("[::ffff:192.0.2.73]:301", "[IP]:301"),
        ):
            with self.subTest(raw=raw):
                self.assertEqual(mask(raw), (cleaned, 1))
                self.assertEqual(mask(cleaned), (cleaned, 0))
        self.assertEqual(mask("a@example.org, 2001:db8::2, 192.0.2.5"),
                         ("[EMAIL], [IP], [IP]", 3))

    def test_generated_expanded_and_compressed_ipv6(self):
        rng = Random(403)
        for _ in range(200):
            number = (0x20010DB8 << 96) | rng.getrandbits(96)
            address = IPv6Address(number & ~(((1 << 48) - 1) << 16))
            for value in (address.exploded, address.compressed, address.exploded.upper()):
                self.assertEqual(mask(f"({value}), [{value}]:443."), ("([IP]), [IP]:443.", 2))

    def test_codes_slices_timestamps_and_invalid_candidates(self):
        for text in (
            "times 12:25:34, 12:45:46 and 23:59:59",
            "2024-01-19T17:09:34+01:00",
            "values[::1] + data[1::2] + items[42:1:2]",
            "a::b C::D :: std::vector<int> 1::2",
            "data[j][::1] and value_2[1001::2]",
            "::::: 2001:db8:::17 aaaa:bb::cccc::11",
            "01:23:45:67:89:ab",
            "[IP] [EMAIL] host 192.0.2",
        ):
            self.assertEqual(mask(text), (text, 0))

    def test_inline_literal_offsets_and_explicit_opt_out(self):
        html = ("<p>Contact D'Angelo@example.org or [2001:db8::1] "
                "and pass <code>open()</code> the default key.</p>")
        out = filter_document(html, input_format="html")
        decision, = out.decisions
        self.assertEqual(decision.masks, 2)
        start, end = decision.block.literal_spans[0]
        self.assertEqual(out.text[start:end], "open()")
        raw = filter_document(html, input_format="html", mask_contacts=False)
        self.assertIn("D'Angelo@example.org or [2001:db8::1]", raw.text)

    def test_split_contact_protects_sentence_review_offsets(self):
        html = "<p>Host 2001:db8::<code>1</code> was recorded. She go home.</p>"
        out = filter_document(html, input_format="html", mode="english")
        self.assertEqual(out.text, "Host [IP] was recorded. She go home.")
        self.assertEqual(out.decisions[0].block.literal_spans, ((0, len(out.text)),))

    def test_masks_are_applied_before_dedup_and_before_all_writes(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, destination = root / "records.jsonl", root / "run"
            entries = [
                {"id": "a", "text": "Contact the desk at O'Neil@example.org for an update. "
                                     "She go home. The host is 2001:db8::12 now."},
                {"id": "b", "text": "Contact the desk at desk@example.org for an update. "
                                     "She go home. The host is 2001:db8::13 now."},
                {"id": "c", "html": "<article><h1>Reply to [2001:db8::42]</h1><p>"
                                      "The observers compared the readings with the values "
                                      "recorded on their last visit.</p></article>"},
            ]
            source.write_text("".join(json.dumps(r) + "\n" for r in entries), encoding="utf-8")
            report = run(source, destination, mode="english", article_body=True, audit_corpus=True,
                         audit_information=True, audit_near=True, audit_density=True)
            self.assertEqual(report["masked_occurrences"], 5)
            self.assertEqual(report["duplicates"], {"exact": 1})
            self.assertEqual(report["written"], 2)
            for path in destination.iterdir():
                contents = path.read_text("utf-8")
                for value in ("2001:db8", "O'Neil", "example.org"):
                    self.assertNotIn(value, contents)
            review = [json.loads(line) for line in (destination / "review.jsonl").read_bytes().splitlines()]
            self.assertEqual([r["text"] for r in review], ["She go home."] * 2 + ["Reply to [IP]"])
            masked = mask(entries[0]["text"])[0]
            self.assertEqual(masked[review[0]["start"]:review[0]["end"]], "She go home.")

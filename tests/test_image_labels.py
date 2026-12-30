"""Confirm weak image labels without leaking attributes or changing general extraction."""

from dataclasses import replace
from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.html import extract_html
from klaryon.pipeline import run

LEAD = "The research team mapped the river channel between the old mill and the new bridge."
END = "They returned to the site during winter to check their measurements against the map."
LABEL = "A view across the flooded meadow"


def page(inner, lead=LEAD, end=END):
    return f"<article><p>{lead}</p>{inner}<p>{end}</p></article>"


def picture(text=LABEL):
    return f'<div><img alt="{escape(text)}"><div>{escape(text)}</div></div>'


def article(html):
    return filter_document(html, input_format="html", article_body=True)


class ImageLabelTests(unittest.TestCase):
    def assertOrdinary(self, html):
        general = filter_document(html, input_format="html")
        selected = article(html)
        self.assertEqual(selected.text, general.text)
        self.assertEqual([d.action for d in selected.decisions], [d.action for d in general.decisions])
        self.assertFalse(any("article_caption" in d.reasons for d in selected.decisions))

    def test_exact_isolated_label_moves_only_in_article_mode(self):
        for tag in ("div", "figure"):
            for inner in (f'<img alt="{LABEL}">{LABEL}',
                          f'<div><img alt="{LABEL}"></div><span>{LABEL}</span>',
                          f'<picture><source srcset="image"><img alt="{LABEL}"></picture><p>{LABEL}</p>',
                          '<img alt="A  view across the flooded meadow">A view across the <em>flooded</em> meadow',
                          f'<img hidden alt="other"><img alt="{LABEL}"><noscript>unavailable</noscript>{LABEL}'):
                html = page(f"<{tag}>{inner}</{tag}>")
                ordinary = extract_html(html)
                marked = extract_html(html, article_body=True)
                self.assertEqual(ordinary, [replace(b, article=None) for b in marked])
                self.assertIn(LABEL, filter_document(html, input_format="html").text)
                result = article(html)
                self.assertEqual(result.text, f"{LEAD}\n\n{END}")
                item, = [d for d in result.decisions if d.action == "review"]
                self.assertEqual((item.block.text, item.reasons), (LABEL, ("article_caption",)))
                self.assertNotIn(LABEL, repr(item.block.article))

    def test_no_inference_from_hidden_ambiguous_or_unrelated_images(self):
        for inner in (f'<img hidden alt="{LABEL}">{LABEL}',
                      f'<img style="display:none" alt="{LABEL}">{LABEL}',
                      f'<img role=" presentation " alt="{LABEL}">{LABEL}',
                      f'<img title="{LABEL}">{LABEL}', f'<img alt="{LABEL.lower()}">{LABEL}',
                      f'<img alt="{LABEL}">More than {LABEL}', f'<img alt="{LABEL}">{LABEL} at sunrise',
                      f'<img alt="{LABEL}"><img alt="another">{LABEL}',
                      f'<img alt="{LABEL}"><p>{LABEL}</p><p>More information.</p>',
                      f'<img alt="{LABEL}"><h2>{LABEL}</h2>', f'<img alt="{LABEL}"><ul><li>{LABEL}</li></ul>',
                      f'<img alt="{LABEL}"><blockquote>{LABEL}</blockquote>', f'<img alt="{LABEL}"><pre>{LABEL}</pre>',
                      f'<img alt="{LABEL}"><q>{LABEL}</q>', f'<img alt="{LABEL}"><a href="x">{LABEL}</a>',
                      f'{LABEL}<img alt="{LABEL}">', f'<a><span><b><img alt="{LABEL}"></b></span></a>{LABEL}'):
            with self.subTest(inner=inner):
                self.assertOrdinary(page(f"<div>{inner}</div>"))
        self.assertOrdinary(page(f'<div><img alt="{LABEL}"></div><div>{LABEL}</div>'))
        self.assertOrdinary(page(f'<div><img alt="{LABEL}">{LABEL}<i hidden>unfinished</div>'))
        self.assertOrdinary(f'<article><p>{LEAD}</p><p>{END}</p><div><img alt="{LABEL}">{LABEL}</article>')

    def test_independent_prose_must_support_the_same_scope(self):
        for html in (page(picture(), end="One word."), page(picture(), end=LEAD), picture(),
                     f"<article><p>{LEAD}</p>{picture()}</article><article><p>{END}</p></article>",
                     page(f"<article>{picture()}</article>"),
                     page(picture(), lead=LEAD + " a@example.org", end=LEAD + " b@example.org")):
            self.assertOrdinary(html)

    def test_guard_numbers_instructions_complete_sentences_and_literals(self):
        for text in ("Water level at 12.5 metres", "No access after dark", "Do not enter the meadow",
                     "We couldn't make the crossing", "They returned after sunset.", "Marsh",
                     "Never walk here", "Légende １２", "Details at desk@example.org", "A view " * 45):
            self.assertOrdinary(page(picture(text)))
        marked = article(page(picture("The contact address is desk@example.org")))
        self.assertNotIn("desk@example.org", repr(marked))
        self.assertFalse(marked.decisions[1].block.article.image_label)

    def test_long_designated_caption_can_echo_one_integer(self):
        for label in ("A view of the 18 volunteers returning through the flooded meadow near the bridge",
                      "Köprünün önünde bir araya gelen 23 gönüllünün nehir boyunca yaptıkları yürüyüşten bir kare"):
            for name in ("imageCaption", "photoCaption fine", "wide figurecaption", "PictureCaption"):
                with self.subTest(label=label, name=name):
                    image = f'<div><img alt="{label}"><p class="{name}">{label}</p></div>'
                    doc = page(image)
                    self.assertEqual(article(doc).text, f"{LEAD}\n\n{END}")
                    self.assertIn(label, filter_document(doc, input_format="html").text)
                    self.assertEqual(article(doc).decisions[1].reasons, ("article_caption",))
                    self.assertOrdinary(page(image, end="Winter."))

    def test_number_is_protected_without_complete_caption_evidence(self):
        label = "A view of the 18 volunteers returning through the flooded meadow near the bridge"
        pic = f'<img alt="{label}">'
        for body in (f'{pic}<p>{label}</p>', f'{pic}<p class="imageCaptionTitle">{label}</p>',
                     f'{pic}<p class="imageCaption">At dawn {label}</p>',
                     f'<p class="imageCaption">{label}</p>{pic}',
                     f'{pic}<p class="imageCaption"></p><p>{label}</p>',
                     f'{pic}<p class="imageCaption">{label}</p>{pic}',
                     f'{pic}<p class="imageCaption"><code>{label}</code></p>'):
            with self.subTest(body=body):
                self.assertOrdinary(page(f"<div>{body}</div>"))

    def test_designation_does_not_excuse_measurements_negatives_or_sentences(self):
        for value in ("No access", "çalışma yok", "18 km", "18m", "18.5", "18%", "18 and 19",
                      "18 never", "18 değil", "18 dönmüyor", "120000", "１８"):
            text = f"An image of {value} along the flooded meadow near the old bridge"
            with self.subTest(value=value):
                self.assertOrdinary(page(f'<div><img alt="{text}"><p class="imageCaption">{text}</p></div>'))
        for text in ("Zone 18", "They returned from zone 18 after crossing the bridge over the river."):
            self.assertOrdinary(page(f'<div><img alt="{text}"><p class="imageCaption">{text}</p></div>'))

    def test_file_reports_do_not_include_image_attributes(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, out = root / "example.html", root / "run"
            source.write_text(page(f'<img alt="unprinted-description">{picture()}'), encoding="utf-8")
            run(source, out, article_body=True)
            review = json.loads((out / "review.jsonl").read_bytes())
            self.assertEqual((review["text"], review["reason"]), (LABEL, ["article_caption"]))
            for file in out.iterdir():
                self.assertNotIn(b"unprinted-description", file.read_bytes())
            self.assertNotIn(LABEL, (out / "audit.jsonl").read_text(encoding="utf-8"))

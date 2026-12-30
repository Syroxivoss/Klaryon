"""An italic name after an image needs matching evidence on each side."""

import unittest

from klaryon import filter_document


def picture(name="Ada Green", image="<img>", label=None):
    label = f"<div><em>{name}</em></div>" if label is None else label
    return f"<div>{image}</div>" + label


def story(media, name="Ada Green", right=""):
    first = f"{name} examined the equipment installed at the river station before recording the daily results in the log."
    last = right or f"When the weather finally improved, {name} walked to the train station and returned to the research centre."
    return f"<article><p>{first}</p>{media}<p>{last}</p></article>"


def read(html):
    return filter_document(html, input_format="html", article_body=True)


class PhotoNameTests(unittest.TestCase):
    def test_two_retained_mentions_support_an_italic_name(self):
        for name in ("Ada Green", "Gül Yıldız"):
            html = story(picture(name), name)
            out = read(html)
            self.assertEqual(out.text, read(story("", name)).text)
            self.assertEqual(out.text.count(name), 2)
            self.assertEqual(out.decisions[1].reasons, ("article_caption",))
            self.assertEqual(filter_document(html, input_format="html").text.count(name), 3)

    def test_missing_semantic_or_layout_evidence_is_not_enough(self):
        for html in (
            story(picture("Ada Reed")), story(picture("Ada Green Valley")),
            story(picture(), right="The survey team has visited the river several times in the last week to collect new samples."),
            story(picture(), right="Ada Greenway returned to the river station in the evening and completed the inspection on schedule."),
            story(picture(image="<img hidden>")), story(picture(image="<img role='presentation'>")),
            story(picture(image="<img><img>")), story("<div><em>Ada Green</em></div>"),
            story(picture(label="<div>Ada Green</div>")),
            story(picture(label="<p><em>Ada</em> Green</p>")),
            story(picture(label='<div><em><a href="/lab">Ada Green</a></em></div>')),
            story(picture(label="<p><em><code>Ada Green</code></em></p>")),
            story(picture(label="<aside><div><em>Ada Green</em></div></aside>")),
            story(picture(label="<h3><em>Ada Green</em></h3>")),
            story(picture("No Water"), name="No Water"),
            story(picture("Su Yok"), name="Su Yok"),
            story(picture("Record 10"), name="Record 10"),
        ):
            with self.subTest(source=html):
                self.assertFalse(any(d.reasons == ("article_caption",) for d in read(html).decisions))

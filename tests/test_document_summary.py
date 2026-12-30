"""Published summaries must be visible, independently supported and assigned to one story."""

import unittest

from klaryon import filter_document, filter_markdown


EN = (
    "New observations document the return of migratory birds",
    "Independent observers counted migratory birds along the northern shore during the annual coastal survey.",
    "By Ada Smith", "24 May 2025", "The northern shore before sunrise.",
    (
        "The coastal survey began in early spring when the first observers reached the southern entrance of the marsh.",
        "Migratory birds had already assembled on the northern shore by the time the morning light reached the valley.",
        "Small teams walked across the valley following a series of markers and recorded the findings on a printed map.",
    ),
)
TR = (
    "Kıyı şeridinde göçmen kuşlar yeniden görüldü",
    "Bağımsız gözlemciler kuzey kıyısında göçmen kuşlar üzerinde yapılan yıllık araştırma sırasında yeni veriler topladı.",
    "Yazan: Ece Işık", "24 Mayıs 2025", "Güneş doğmadan önce kuzey kıyısı.",
    (
        "Yıllık araştırma ilkbaharın başında başladı ve gözlemciler sabah saatlerinde sulak alanın güney girişine ulaştı.",
        "Göçmen kuşlar günün ilk ışıkları vadiye ulaşmadan önce kuzey kıyısında toplanmaya başladı.",
        "Araştırmacılar daha sonra küçük gruplar halinde vadiyi yürüyerek geçti ve bulgularını ayrı ayrı kaydetti.",
    ),
)


def meta(key, value):
    return f'<meta property="og:{key}" content="{value}">'


def page(data=EN, *, main=True):
    title, summary, name, date, caption, body = data
    head = "<head>" + meta("title", title) + meta("description", summary) + "</head>"
    paragraphs = "".join(f"<p>{p}</p>" for p in body)
    if main:
        return (f'<html>{head}<body><main><header><h1>{title}</h1><p>{summary}</p>'
                f'<address>{name} {date}</address><button>Save</button></header>'
                f'<div class="caption">{caption}</div><article>{paragraphs}</article></main></body></html>')
    links = "".join(f'<li><a href="/item{i}">Share {i}</a></li>' for i in range(5))
    return (f'<html>{head}<body><h1>{title}</h1><h2>{summary}</h2><div class="byline">{name}</div>'
            f'<ul>{links}</ul><main><div class="caption">{caption}</div>{paragraphs}</main></body></html>')


def result(source):
    return filter_document(source, input_format="html", article_body=True)


def leads(source):
    return [d.block.text for d in result(source).decisions if d.reasons == ("standfirst",)]


class DocumentSummaryTests(unittest.TestCase):
    def test_preserve_a_visible_deck_across_a_landmark_without_copying_credits(self):
        for data in (EN, TR):
            for main in (True, False):
                with self.subTest(title=data[0], main=main):
                    source = page(data, main=main)
                    self.assertEqual(leads(source), [data[1]])
                    self.assertEqual([d.kept_text for d in result(source).decisions if d.kept_text],
                                     [data[1], *data[-1]])
                    md = filter_markdown(source).markdown
                    self.assertIn("# " + data[0], md)
                    self.assertIn(data[1], md)
                    self.assertNotIn(data[2], md)

    def test_reject_missing_conflicting_or_non_document_evidence(self):
        doc = page()
        for before, after in (
                (meta("title", EN[0]), ""), (meta("description", EN[1]), ""),
                ("</head>", meta("description", "A competing lead from another story") + "</head>"),
                ("</head>", meta("title", "Second headline") + "</head>"),
                ('content="Independent', 'content="Different'),
                ("<head>", "<head><template>"), ("<head>", "<body>"),
                ("<h1>", "<h1>Another title</h1><h1>"), ("<p>Independent", "<p hidden>Independent"),
                (f"<p>{EN[1]}</p>", ""), ("<p>Independent", "<p>Revised"),
                ("</article>", "</article><article><p>A second story</p></article>"),
                ("By Ada Smith", "Update"), ("24 May 2025", "31 February 2025"),
                ('class="caption"', 'class="other"')):
            with self.subTest(before=before, after=after):
                self.assertFalse(leads(doc.replace(before, after, 1)))

    def test_omitted_attributes_never_supply_text(self):
        other = "This summary only appears in a head attribute and must never escape."
        doc = page().replace(EN[1], other, 1)
        self.assertNotIn(other, result(doc).text)
        self.assertNotIn(other, filter_markdown(doc).markdown)
        self.assertNotIn(other, repr(result(doc)))

    def test_no_duplicate_promotion_or_unrelated_introduction(self):
        for data in (EN, TR):
            doc = page(data)
            copied = doc.replace("<article>", "<article><p>" + data[1] + "</p>")
            self.assertFalse(leads(copied))
            self.assertLessEqual(result(copied).text.count(data[1]), 1)
            self.assertFalse(leads(doc.replace(data[1], (TR if data is EN else EN)[1])))
        self.assertFalse(leads(page().replace("Independent observers", "Subscribe to learn how observers")))
        self.assertFalse(leads(page(TR).replace("Bağımsız gözlemciler", "Abone olun ve gözlemciler")))

    def test_a_credit_needs_a_writer_and_unambiguous_article_markup(self):
        for before, after in (
                ("<header>", '<header aria-label="Advertisement">'), ("<header>", '<header class="promoted">'),
                ("<header>", '<header class="sponsorlu">'), ("<main>", '<main class="reklam">'),
                ("By Ada Smith", "By Following These Steps"), ("By Ada Smith", "By Choosing The Best Option"),
                ("By Ada Smith", "By A B"), ("By Ada Smith", "By measuring birds near the shore"), ("By Ada Smith", "By the way"),
                ("By Ada Smith", "By Ada Smith sponsored content"), ("<header>", '<header class="sponsored">'),
                ('class="caption"', 'class="caption sponsored"'), ("<p>Independent", '<p class="ad">Independent'),
                ("<p>Independent", '<p onclick="x">Independent'), ("</header>", "</header><h3>Other story</h3>")):
            with self.subTest(after=after):
                self.assertFalse(leads(page().replace(before, after, 1)))

    def test_separate_archive_source_after_a_confirmed_photo(self):
        for data, source in ((EN, "Field Journal file photo"), (TR, "Doğa Dergisi arşiv fotoğrafı")):
            doc = page(data, main=False)
            doc = doc.replace("</div><p>", f"</div><p>{source}</p><p>")
            r = result(doc)
            self.assertIn(data[1], r.text)
            self.assertNotIn(source, r.text)
            self.assertTrue(any(d.block.text == source and d.reasons == ("article_caption",) for d in r.decisions))

    def test_publication_stamp_can_touch_last_name_only_with_a_real_date(self):
        self.assertTrue(leads(page().replace("Ada Smith ", "Ada SmithPublished: ")))
        self.assertTrue(leads(page(TR).replace("Ece Işık ", "Ece IşıkYayımlanma: ")))
        self.assertFalse(leads(page().replace("Ada Smith 24 May 2025", "Ada SmithPublished: 31 February 2025")))
        self.assertFalse(leads(page().replace("Ada Smith ", "Ada SmithEvent: ")))

    def test_agency_line_cannot_displace_a_denial_or_a_measurement(self):
        for text in ("This is not a file photo", "The 2024 press photo"):
            doc = page(main=False).replace("</div><p>", f"</div><p>{text}</p><p>")
            self.assertFalse(any(d.reasons == ("article_caption",) and d.block.text == text
                                 for d in result(doc).decisions))

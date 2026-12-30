"""Repeated measurements have meaning under distinct, changing records."""
from itertools import product
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


DATA = ((11, 35, 67), (11, 38, 67), (12, 38, 67), (12, 38, 71))
LABELS = ("Inlet", "Island", "Outlet")
INTRO = "The volunteers visited each of the three stations along the waterway during every survey."
END = "The readings were published for the local communities along the river at the end of the season."


def entry(j, number):
    return (
        f"<h3>{LABELS[j]}</h3><p>Visit at {8 + j} in the morning</p>"
        f"<p>Volunteers identified {number} different birds on the water at this point on the river.</p>"
        f"<p>Total sightings in the area were {number + 2}.</p>"
    )


def survey(data=DATA, *, tag="article", constant=True):
    parts = [f"<{tag}><p>{INTRO}</p>"]
    for day, values in enumerate(data):
        parts.append(f"<h2>Observation day {day + 1}</h2>")
        parts.extend(entry(j, v) for j, v in enumerate(values))
        if constant:
            parts.append("<h3>Equipment</h3><p>The same binoculars were used at all sites.</p>")
    return "".join(parts) + f"<h2>Discussion</h2><p>{END}</p></{tag}>"


def extract(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def fields(result):
    return [d for d in result.decisions if "varying_measurements" in d.evidence]


class MeasurementTests(unittest.TestCase):
    def test_readings_stay_under_their_own_headings(self):
        for tag, extra in product(("article", "main"), (False, True)):
            html = survey(tag=tag, constant=extra)
            result = extract(html)
            self.assertTrue(fields(result))
            self.assertEqual(result.decisions, comparison_decisions(html, "html")[2])
            self.assertEqual(result.text.count("Equipment"), int(extra))
            expected = [INTRO]
            for day, values in enumerate(DATA):
                expected.append(f"Observation day {day + 1}")
                for j, value in enumerate(values):
                    expected += [
                        LABELS[j], f"Visit at {8 + j} in the morning",
                        f"Volunteers identified {value} different birds on the water at this point on the river.",
                        f"Total sightings in the area were {value + 2}.",
                    ]
                if extra and day == 0:
                    expected += ["Equipment", "The same binoculars were used at all sites."]
            self.assertEqual(result.text.split("\n\n"), expected + ["Discussion", END])
            for d in fields(result):
                self.assertEqual((d.action, d.reasons), ("keep", ("record_field",)))
                self.assertEqual(d.kept_text, d.block.text)
                self.assertFalse(d.masks or d.review_spans)

    def test_requires_different_numeric_records_with_matching_labels(self):
        html = survey()
        for source in [survey(DATA[:3]), survey([DATA[0]] * 4), survey(DATA + DATA[:1]),
                       html.replace("Outlet", "Other station", 1),
                       html.replace("Observation day 2", "Observation day 1"),
                       html.replace("Total sightings in the area were 73", "Total sightings in the area were 69"),
                       html.replace("Visit at 8", "Visit at 7", 1), survey(tag="div")]:
            self.assertEqual(fields(extract(source)), [])

    def test_keeps_offers_masked_contacts_and_controls_out(self):
        html = survey()
        for change in ["Subscribe today. ", "Contact survey@example.org. ", "The price is €4. ",
                       "<code>number</code> ", '<button>Send</button> ', "Limited time. "]:
            source = html.replace("Volunteers identified", change + "Volunteers identified", 1)
            for mask in (False, True):
                self.assertFalse(fields(extract(source, mask_contacts=mask)), change)

    def test_an_unrelated_action_after_a_field_does_not_return_with_it(self):
        link = '<p><a href="/form">Request another field guide</a></p>'
        source = survey().replace("</p><h3>Island", "</p>" + link + "<h3>Island", 1)
        result = extract(source, review_noise=True, review_repeats=True, preserve_math=True)
        self.assertTrue(fields(result))
        self.assertNotIn("Request another", result.text)

    def test_only_article_reading_can_restore_fields(self):
        html = survey()
        for mode in ("baseline", "combined", "english"):
            self.assertFalse(fields(filter_document(html, input_format="html", mode=mode)))
        self.assertTrue(fields(extract(html, mode="english", review_repeats=True, review_noise=True)))


SHORT = (12, 12, 12, 15, 15)


def observations(values=SHORT, *, linked=(), tag="article", data=DATA + ((15, 38, 71),)):
    html = survey(data, tag=tag)
    parts = html.split("<h3>Equipment")
    result = [parts[0]]
    for i, (n, tail) in enumerate(zip(values, parts[1:], strict=True)):
        detail = f"Observers saw {n} birds"
        if i in linked:
            detail = f'<a href="/source">{detail}</a>'
        result.append(
            "<h3>Tributary</h3><p>Visit at 7 in the morning</p>"
            f"<p>{detail} near reeds.</p><p>Net total was {n + 1} today.</p>"
        )
        result.append("<h3>Equipment" + tail)
    return "".join(result)


def tributaries(result):
    ds = result.decisions
    return [ds[i:i + 4] for i, d in enumerate(ds) if d.block.text == "Tributary"]


class CompactObservationsTests(unittest.TestCase):
    def test_restores_complete_short_observations_in_order(self):
        for tag, link in product(("main", "article"), ((), (0,))):
            with self.subTest(tag=tag, link=link):
                html = observations(tag=tag, linked=link)
                r = extract(html)
                self.assertEqual(r.decisions, comparison_decisions(html, "html")[2])
                groups = tributaries(r)
                self.assertEqual(len(groups), 5)
                for day, (n, group) in enumerate(zip(SHORT, groups, strict=True)):
                    expected = [
                        "Tributary", "Visit at 7 in the morning",
                        f"Observers saw {n} birds near reeds.", f"Net total was {n + 1} today.",
                    ]
                    if day in link:
                        self.assertEqual(group[2].reasons, ("web_ui",))
                        self.assertEqual(group[2].action, "review")
                        expected[2] = ""
                    self.assertEqual([d.kept_text for d in group], expected)
                self.assertTrue(all(d.reasons == ("record_field",) for d in groups[-1]))
                self.assertEqual(r.text.count("Equipment"), 1)

    def test_short_readings_cannot_establish_the_series(self):
        html = observations()
        start, stop = entry(2, 67), entry(2, 71)
        for source in [html.replace(start, "").replace(stop, ""),
                       observations(data=DATA + DATA[:1]), observations(tag="div")]:
            self.assertFalse(fields(extract(source)))

    def check_no_compact_copies(self, html, **opts):
        r = extract(html, **opts)
        self.assertFalse(any(d.reasons == ("record_field",) for group in tributaries(r) for d in group))
        self.assertNotEqual(r.text.count("Tributary"), 5)

    def test_requires_independent_observations_and_totals(self):
        html = observations()
        for n, source in enumerate([
            observations((12,) * 5), observations((10, 12, 12, 15, 15), linked=(0,)),
            observations(SHORT[:4], linked=(0,), data=DATA),
            html.replace("was 16 today", "was 13 today"),
            html.replace("15 birds", "12 birds"),
            html.replace("Visit at 7", "Visit at 6", 1),
            html.replace("Visit at 7", "Visit at seven"),
            html.replace("Observers saw", "Sighted"),
            html.replace("near reeds.", "near reeds.</p><p>Unrelated text.", 1),
        ]):
            with self.subTest(case=n):
                self.check_no_compact_copies(source)

    def test_disallows_ambiguous_links_and_modified_fields(self):
        for source in [
            observations(linked=(0, 3)), observations(linked=(0,)).replace("was 13", "was 17", 1),
            observations(linked=(0,)).replace("saw 12", "saw <code>12</code>", 1),
            observations().replace("saw 12", '<a href="/">saw</a> 12', 1),
            observations().replace("Net total", '<a href="/">Net total</a>', 1),
        ]:
            self.check_no_compact_copies(source)

    def test_does_not_use_controls_contacts_or_offers(self):
        html = observations()
        for change in ["Subscribe today. ", "Contact survey@example.org. ", "Only €4. ",
                       "<code>12</code> ", "<button>Go</button> ", "Limited time. "]:
            for mask in (False, True):
                with self.subTest(change=change, mask=mask):
                    source = html.replace("Observers saw", change + "Observers saw", 1)
                    self.check_no_compact_copies(source, mask_contacts=mask)

    def test_article_setting_is_required(self):
        html = observations(linked=(0,))
        for mode in ("baseline", "combined", "english"):
            result = filter_document(html, input_format="html", mode=mode)
            self.assertFalse(fields(result))
        r = extract(html, mode="english", review_repeats=True, review_noise=True, preserve_math=True)
        self.assertTrue(all(d.reasons == ("record_field",) for d in tributaries(r)[-1]))

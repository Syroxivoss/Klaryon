"""A form that holds most of the page, beside a search box, a basket or a comment box."""

import unittest

from klaryon import extract_markdown, filter_document
from klaryon.disclosure import unwrap_page_form

RESULTS = "".join(
    f"<tr><td>{i}</td><td>Runner {name}</td><td>Male 40-44</td><td>01:{10 + i}:45</td></tr>"
    for i, name in enumerate(["Kyle Kerr", "Justin Sauder", "Samuel Klopfenstein", "Steve Meek", "Paul Cater",
                              "Craig Bontrager", "Timothy Murray", "Don Lemersal", "Danny Balos", "Michael Morgan",
                              "Gene Crusie", "Kyle Mills", "Aaron Short", "Luke Voth", "Daniel Powers"], 1))
STORY_EN = [
    "The harbour committee met on Tuesday to discuss the new ferry timetable for the winter months.",
    "Residents asked for an earlier morning crossing so that commuters can reach the mainland before eight.",
    "The operator said that a second boat would be needed and that the cost would be shared with the council.",
    "A public consultation will open next week, and the final timetable will be announced in November.",
    "Several fishermen also raised the question of mooring fees, which rose sharply after the storm repairs.",
    "The committee promised to publish a breakdown of the repair costs before the next meeting.",
]
STORY_TR = [
    "Liman komitesi salı günü kış ayları için yeni feribot tarifesini görüşmek üzere toplandı.",
    "Mahalle sakinleri, işe gidenlerin sekizden önce karşıya geçebilmesi için daha erken bir sefer istedi.",
    "İşletmeci ikinci bir teknenin gerekeceğini ve maliyetin belediyeyle paylaşılacağını söyledi.",
    "Gelecek hafta kamuoyu görüşü alınacak ve kesin tarife kasım ayında açıklanacak.",
    "Bazı balıkçılar da fırtına onarımlarından sonra hızla artan bağlama ücretlerini gündeme getirdi.",
    "Komite, onarım maliyetlerinin dökümünü bir sonraki toplantıdan önce yayımlayacağına söz verdi.",
    "Toplantıya katılan öğretmenler, okul servislerinin yeni tarifeye göre yeniden düzenlenmesini istedi.",
    "Belediye başkanı, kış boyunca hava koşulları kötüleştiğinde ek seferlerin de konulabileceğini belirtti.",
    "Yeni tarifenin ilk ay deneme olarak uygulanması ve ardından sakinlerin görüşleriyle güncellenmesi planlanıyor.",
]


def wrapped(inner, before="", after=""):
    return ("<html><body>" + before + "<form method='post' action='./results.aspx' id='form1'>"
            "<input type='hidden' name='__VIEWSTATE' value='x'>"
            "<div class='search'><input type='text' name='q'><input type='submit' value='Search'></div>"
            + inner + "</form>" + after + "</body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class WrapperFormTest(unittest.TestCase):
    def test_a_results_table_inside_the_page_form_is_kept(self):
        source = wrapped("<h1>2021 Lake Swim results</h1><table>" + RESULTS + "</table>")
        self.assertNotIn("<form", unwrap_page_form(source))
        text = read(source)
        self.assertIn("Runner Samuel Klopfenstein", text)
        self.assertIn("Runner Daniel Powers", text)
        grid = extract_markdown(source)
        self.assertIn("| 3 | Runner Samuel Klopfenstein | Male 40-44 | 01:13:45 |", grid)

    def test_a_story_beside_a_comment_box_and_a_header_is_kept(self):
        for story in (STORY_EN, STORY_TR):
            body = "<h1>Ferry timetable</h1>" + "".join(f"<p>{s}</p>" for s in story)
            box = "<h3>Leave a comment</h3><textarea name='comment'>Private draft of a visitor.</textarea>"
            source = wrapped(body + box, before="<div class='top'><a href='/'>Home</a> Harbour news</div>")
            text = read(source)
            for sentence in story:
                self.assertIn(sentence, text)
            self.assertNotIn("Private draft", text)

    def test_a_form_beside_most_of_the_page_is_unchanged(self):
        story = "".join(f"<p>{s}</p>" for s in STORY_EN)
        login = ("<form action='/login'><label>User name</label><input name='u'>"
                 "<label>Password</label><input type='password' name='p'><button>Sign in</button></form>")
        source = "<html><body><article><h1>Ferry timetable</h1>" + story + "</article>" + login + "</body></html>"
        self.assertEqual(unwrap_page_form(source), source)
        half = wrapped("<table>" + RESULTS[:400] + "</table>", after="<div>" + story * 2 + "</div>")
        self.assertEqual(unwrap_page_form(half), half)

    def test_editable_text_keeps_the_form_closed(self):
        for field in ("<div contenteditable>A visitor's unsent reply.</div>",
                      "<span role='textbox'>A visitor's unsent reply.</span>"):
            source = wrapped("<h1>Results</h1><table>" + RESULTS + "</table>" + field)
            self.assertEqual(unwrap_page_form(source), source)
            self.assertNotIn("unsent reply", read(source))

    def test_a_short_form_page_is_unchanged(self):
        source = wrapped("<h1>Results</h1><table>" + RESULTS[:300] + "</table>")
        self.assertEqual(unwrap_page_form(source), source)


if __name__ == "__main__":
    unittest.main()

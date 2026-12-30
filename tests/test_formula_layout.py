"""Structured equations in HTML and journal XML use the same notation."""

from itertools import product
import unittest

from klaryon import filter_document


_X = "<mi>x</mi>"
_Y = "<mi>y</mi>"
_ONE = "<mn>1</mn>"
_OP = "<mo>∑</mo>"
_HALF = f"<mfrac>{_ONE}<mn>2</mn></mfrac>"
_HEAD = "The value used in our calculation was "
_TAIL = " in the original units."


def read(source, xml):
    formula = f'<math xmlns="http://www.w3.org/1998/Math/MathML">{source}</math>'
    if xml:
        formula = f"<inline-formula>{formula}</inline-formula>"
        doc = f"<article><body><p>{_HEAD}{formula}{_TAIL}</p></body></article>"
        return filter_document(doc, input_format="jats")
    doc = f"<article><p>{_HEAD}{formula}{_TAIL}</p></article>"
    return filter_document(doc, input_format="html", preserve_math=True)


def grid(*rows, attrs=""):
    parts = []
    for row in rows:
        line = "".join(f"<mtd>{cell}</mtd>" for cell in row)
        parts.append(f"<mtr>{line}</mtr>")
    return f'<mtable{attrs}>{"".join(parts)}</mtable>'


class FormulaLayout(unittest.TestCase):
    def check_expression(self, raw, expected):
        for xml in (False, True):
            with self.subTest(xml=xml, raw=raw[:100]):
                result = read(raw, xml)
                row, = result.decisions
                self.assertEqual(result.text, _HEAD + expected + _TAIL)
                self.assertIn("mathml", row.evidence)
                self.assertEqual(row.block.literal_spans, ((len(_HEAD), len(_HEAD + expected)),))
                if xml:
                    self.assertEqual((result.jats.formulas, result.jats.unresolved), (1, 0))

    def check_unresolved(self, *examples):
        for raw, xml in product(examples, (False, True)):
            with self.subTest(xml=xml, raw=raw[:100]):
                result = read(raw, xml)
                row, = result.decisions
                self.assertEqual(result.text, "")
                self.assertEqual((row.action, row.reasons), ("review", ("unresolved_math",)))
                self.assertNotIn("SECRET", str(result))
                if xml:
                    self.assertEqual((result.jats.formulas, result.jats.unresolved), (1, 1))

    def test_one_or_many_fenced_arguments(self):
        self.check_expression(f"<mfenced>{_X}</mfenced>", "(x)")
        self.check_expression(f"<mfenced>{_X}{_Y}{_HALF}</mfenced>", "(x, y, (1)/(2))")
        self.check_expression(f'<mfenced open=" [" close=")" separators="">{_ONE}{_Y}</mfenced>', "[1 y)")
        self.check_expression(f'<mfenced open="{{" close="}}" separators=" , ; ">'
                              f'{_X}{_Y}{_ONE}{_X}</mfenced>', "{x, y; 1; x}")
        self.check_expression(f'<mfenced open="|" close="|"><mrow>{_X}<mo>+</mo>{_Y}</mrow></mfenced>',
                              "|x + y|")
        self.check_expression(f"<mfenced><mfenced>{_X}{_Y}</mfenced>{_ONE}</mfenced>", "((x, y), 1)")

    def test_large_operators_and_explicit_limits(self):
        low = f"<mrow>{_X}<mo>=</mo>{_ONE}</mrow>"
        self.check_expression(f"<munder>{_OP}{low}</munder>{_Y}", "(∑)_(x = 1) y")
        self.check_expression(f'<munderover accentunder="false" accent="false"><mo>∏</mo>'
                              f'{_ONE}{_X}</munderover>{_Y}', "(∏)_(1)^(x) y")
        self.check_expression(f"<munder><mo>∫</mo>{_X}</munder>{_HALF}", "(∫)_(x) (1)/(2)")

    def test_only_a_standalone_single_display_cell_is_unwrapped(self):
        single = grid((_HALF,), attrs=' displaystyle="true"')
        self.check_expression(single, "(1)/(2)")
        self.check_expression(grid((_X,)), "table(row((x)))")
        self.check_expression(single + _Y, "table(row(((1)/(2)))) y")
        self.check_expression(_Y + single, "y table(row(((1)/(2))))")
        self.check_expression(grid((_X,), (_Y,), attrs=' displaystyle="true"'),
                              "table(row((x)), row((y)))")
        self.check_expression(grid((_X, _Y), attrs=' displaystyle="true"'), "table(row((x), (y)))")

    def test_two_column_expression_keeps_rows_cells_and_conditions(self):
        table = grid((_X, _Y + "<mo>≥</mo>" + _ONE), (_ONE, _Y + "<mo>&lt;</mo>" + _ONE))
        text = "table(row((x), (y ≥ 1)), row((1), (y < 1)))"
        self.check_expression(table, text)
        self.check_expression(f'<mfenced open="{{" close=""><mrow>{table}</mrow></mfenced>',
                              "left_brace(" + text + ")")
        self.check_expression(f'<mfenced open="[" close="]">{table}</mfenced>', "[" + text + "]")

    def test_do_not_guess_the_contents_of_an_incomplete_fence(self):
        table = grid((_X, _Y), (_Y, _X))
        self.check_unresolved(
            "<mfenced/>", f"<mfenced>{_X}<mspace/>{_Y}</mfenced>",
            f'<mfenced open="[" close="}}">{_X}</mfenced>',
            f'<mfenced open="SECRET" close="">{_X}</mfenced>',
            f'<mfenced separators="SECRET">{_X}{_Y}</mfenced>',
            f'<mfenced open="{{" close="">{_X}</mfenced>',
            f'<mfenced open="{{" close="">{grid((_X, _Y))}</mfenced>',
            f'<mfenced open="{{" close="">{_Y}{table}</mfenced>',
            f'<mfenced open="{{" close=""><mrow>{table}{_X}</mrow></mfenced>',
            f'<mfenced>{_X}<mphantom>SECRET</mphantom>{_Y}</mfenced>',
        )

    def test_accents_and_unknown_operators_stay_for_review(self):
        self.check_unresolved(
            f"<munder>{_X}{_Y}</munder>", f"<munder><mi>∑</mi>{_Y}</munder>",
            f"<munder>{_OP}<mo>_</mo></munder>", f"<munder>{_OP}<mrow><mo>_</mo></mrow></munder>",
            f'<munder accentunder="true">{_OP}{_ONE}</munder>',
            f'<munderover accent="true">{_OP}{_ONE}{_X}</munderover>',
            f"<munder>{_OP}{_X}{_Y}</munder>", f"<munderover>{_OP}{_X}</munderover>",
            f"<munder>{_OP}<mphantom>SECRET</mphantom>{_X}</munder>",
        )

    def test_no_silent_repair_of_unknown_cells_spans_or_ragged_rows(self):
        good = grid((_X, _Y), (_ONE, _X))
        self.check_unresolved(
            f"<mtr><mtd>{_X}</mtd></mtr>", f"<mtd>{_X}</mtd>", f"<mtable>{_X}</mtable>",
            f"<mtable><mtr>{_X}</mtr></mtable>", grid((_X, _Y), (_ONE,)), grid((_X, "")),
            grid((_X, grid((_Y,)))), grid((_X, _Y), attrs=' columnlines="solid"'),
            good.replace("<mtd>", '<mtd columnspan="2">', 1),
            good.replace("<mtd>", '<mtd rowspan="2">', 1),
            good.replace("<mtr>", "<mphantom>SECRET</mphantom><mtr>", 1),
            grid((_X,) * 17), grid(*[(_X,)] * 17),
        )

    def test_invalid_layout_does_not_disclose_other_representations(self):
        for formula in (grid((_X,), (_Y,)), f"<mfenced>{_X}</mfenced>"):
            raw = f"<semantics>{formula}<annotation>SECRET</annotation></semantics>"
            self.assertNotIn("SECRET", str(read(raw, True)))
            self.assertNotIn("SECRET", str(read(raw, False)))
            self.check_unresolved(raw.replace("<mi>x</mi>", "<mfrac><mi>x</mi></mfrac>"))

    def test_hidden_cell_does_not_shift_visible_columns(self):
        for attr in ("hidden=''", "aria-hidden='TRUE'", "style='display:none'", "style='visibility:hidden'"):
            raw = grid((_X, "<mi>SECRET</mi>")).replace("<mtd><mi>SECRET", f"<mtd {attr}><mi>SECRET")
            self.check_unresolved(raw)
            self.check_unresolved(f"<mfrac>{_X}<mi {attr}>SECRET</mi>{_Y}</mfrac>")

    def test_hidden_math_root_is_not_fallback_text_in_jats(self):
        raw = "<article><body><p>Before <inline-formula><math hidden=''><mi>SECRET</mi></math>" \
              "</inline-formula> after this missing quantity.</p></body></article>"
        result = filter_document(raw, input_format="jats")
        self.assertNotIn("SECRET", str(result))
        self.assertEqual(result.decisions[0].reasons, ("unresolved_math",))

    def test_position_does_not_shift_past_a_space(self):
        self.check_unresolved(f"<mfrac>{_X}<mspace/>{_Y}</mfrac>")
        self.check_expression(f"<mfrac><mrow>{_X}<mspace/>{_Y}</mrow>{_ONE}</mfrac>", "(x y)/(1)")

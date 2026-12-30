"""TeX projection of already validated, visible presentation MathML."""
from __future__ import annotations

from .notation import Formula, _Part


_FORMAT = {
    "−": "-", "×": r"\times ", "∑": r"\sum ", "∏": r"\prod ", "∐": r"\coprod ",
    "⋃": r"\bigcup ", "⋂": r"\bigcap ", "∫": r"\int ", "∬": r"\iint ",
    "∭": r"\iiint ", "∮": r"\oint ", "∞": r"\infty ", "∂": r"\partial ",
    "±": r"\pm ", "÷": r"\div ", "·": r"\cdot ", "≤": r"\le ", "≥": r"\ge ",
    "≈": r"\approx ", "≠": r"\ne ", "∈": r"\in ", "→": r"\to ",
    "<": r"\lt ", ">": r"\gt ", "\\": r"\backslash ", "^": r"\hat{}",
    "~": r"\sim ", "`": r"\text{'}", "‖": r"\Vert ", "⌊": r"\lfloor ",
    "⌋": r"\rfloor ", "⌈": r"\lceil ", "⌉": r"\rceil ", "⟨": r"\langle ", "⟩": r"\rangle ",
}
_FORMAT.update({ch: "\\" + ch for ch in "{}%$#_&"})
_FORMAT.update({c: "\\" + name + " " for c, name in zip(
    "αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΥΦΨΩ",
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau "
    "upsilon phi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega".split(),
    strict=True,
)})
_SYMBOLS = str.maketrans(_FORMAT)


def _tex(node: _Part, parts: list[str]) -> str:
    """Use only validated slots. Never substitute annotation or attribute text."""
    tag = node.name
    if tag in {"mi", "mn", "mo", "mtext"}:
        value = (node.render() or "").translate(_SYMBOLS).rstrip()
        return r"\text{" + value + "}" if tag == "mtext" else value
    if tag == "mfrac":
        return r"\frac{" + parts[0] + "}{" + parts[1] + "}"
    if tag == "msqrt":
        return r"\sqrt{" + " ".join(parts) + "}"
    if tag == "mroot":
        return r"\sqrt[{" + parts[1] + "}]{" + parts[0] + "}"
    if tag in {"msub", "msup", "msubsup", "munder", "munderover"}:
        base = "{" + parts[0] + "}"
        if tag in {"munder", "munderover"}:
            base = parts[0] + r"\limits"
        sub = "" if tag == "msup" else "_{" + parts[1] + "}"
        sup = "" if tag in {"msub", "munder"} else "^{" + parts[-1] + "}"
        return base + sub + sup
    if tag == "mtable":
        return r"\begin{matrix}" + r" \\ ".join(parts) + r"\end{matrix}"
    if tag == "mtr":
        return " & ".join(parts)
    if tag == "mfenced":
        # Formula.finish accepts only fixed pairs and comma/semicolon/bar separators.
        opening = node.attributes.get("open", "(").strip().translate(_SYMBOLS)
        closing = node.attributes.get("close", ")").strip().translate(_SYMBOLS) or "."
        sep = "".join(node.attributes.get("separators", ",").split())
        out = [r"\left", opening, parts[0]]
        for i, value in enumerate(parts[1:]):
            if sep:
                out.append(sep[min(i, len(sep) - 1)])
            out.extend((" ", value))
        return "".join(out) + r"\right" + closing
    return " ".join(parts)


class MarkdownFormula(Formula):
    """Maintain matching child slots only while the ordinary reader accepts them."""

    def __init__(self, display: bool):
        super().__init__()
        self.display = display
        self._parts: list[list[str]] = [[]]

    def start(self, tag: str, fields: dict[str, str], *, hidden: bool, empty: bool) -> None:
        depth = len(self.frames)
        super().start(tag, fields, hidden=hidden, empty=empty)
        if len(self.frames) > depth:
            self._parts.append([])

    def end(self, tag: str) -> None:
        depth = len(self.frames)
        part = self.frames[-1]
        count = len(self.frames[-2].children) if depth > 1 else 0
        super().end(tag)
        if len(self.frames) < depth and not self.invalid:
            pieces = self._parts.pop()
            if len(self.frames[-1].children) > count:
                self._parts[-1].append(_tex(part, pieces))

    def tex(self) -> str:
        if self.invalid or self.muted or len(self.frames) != 1:
            return ""
        return " ".join(self._parts[0])

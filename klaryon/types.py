"""Small records shared by extraction, filtering and review."""
from dataclasses import dataclass, field
import re

NUMBERED_HEADING = re.compile(
    r"#((?:section|heading|sec|abschnitt|seccion|sección|bolum|bölüm)[_-]?)([1-9][0-9]{0,3})", re.I,
)

TAB_NOTICE = re.compile(
    r" \((?:opens in (?:a )?new (?:tab|window)|yeni (?:bir )?(?:sekmede|pencerede) açılır)\)$", re.I,
)
HEADING_MARKERS = frozenset({"¶", "#", "🔗", "🔗\ufe0f"})
CONTINUATION_LABELS = frozenset({
    "read more", "continue reading", "devamını oku", "devamını okuyun", "daha fazla oku",
    "lire la suite", "leer más", "weiterlesen", "leggi di più", "leia mais",
})
AD_LABELS = frozenset({
    "advert", "advertisement", "advertising", "publicité", "reklam", "publicidad",
    "anúncio", "anzeige", "реклама", "pubblicità",
})
SHARE_LABELS = frozenset({
    "click to tweet", "tweet this", "share this quote", "share on x",
    "tweetle", "bu sözü paylaş", "x'te paylaş", "paylaş", "compartir en x",
    "compartilhar no x", "partager sur x", "auf x teilen",
})


@dataclass(frozen=True, slots=True)
class ArticleMark:
    """Optional structural evidence. Scope numbers are local to one HTML page."""

    scope: int = 0
    hint: str = ""
    page_form: bool = False
    component: int = 0
    layout_cell: int = 0
    image_label: bool = False
    embedded_links: bool = False
    publication: tuple[str, int] | None = None
    figure: int = 0
    # Local parent, heading level and target numbers. No URL crosses the parser.
    # In a verified list of section links the two numbers are one-based block
    # positions for the introduction and the matching heading.
    section_link: tuple[int, str, int] | None = None
    widget: tuple[str, int] | None = None
    facts: bool = False
    main: int = 0
    opening: int = 0
    after_picture: bool = False
    interactive: bool = False
    # Every visible word of the block comes from buttons, options or their labels.
    controls: bool = False
    linked_lead: bool = False
    small_print: str = ""
    # Parent, list and link numbers. A zero link denotes a label. On a heading
    # the middle number is the size of a fully closed reading section.
    reading: tuple[int, int, int] | None = None
    suggestion: tuple[int, int, tuple[int, ...]] | None = None
    # On the first item of a plain ordered list, its parent and visible length.
    steps: tuple[int, int] | None = None
    self_heading: bool = False
    # Number of final characters in a separate, linked permalink marker.
    marker_length: int = 0
    # Size of a numbered code example ending at this caption, including an optional filename.
    code_listing: int = 0
    # Number of entries on the first term of a closed definition list.
    definition_pairs: int = 0
    # Zero-based position of the one linked item and the total number of items.
    sentence_list: tuple[int, int] | None = None
    # Length of an initial run of direct sibling paragraphs, capped at eight.
    lead_paragraphs: int = 0
    # Abstract container (zero for the body), element tag and direct parent.
    paper: tuple[int, str, int] | None = None
    # Direct parent and heading level, or zero for a following paragraph.
    outline: tuple[int, int] | None = None
    # Start date of an emphasized schedule item with a separately visible place.
    event: tuple[int, int, int] | None = None
    # Number of blocks in a closed highlights group, including its title.
    highlights: int = 0
    # Widget type and total visible blocks of a locally bounded group.
    box: tuple[str, int] | None = None
    # Length of a separately marked sharing label following visible quoted prose.
    share_label: int = 0
    # A marked editorial summary. A positive value identifies its only nested story.
    standfirst: int | None = None
    # A visible title and introduction match both page fields. A positive ID
    # identifies the only article inside the surrounding main landmark.
    page_summary: int | None = None
    # Opaque number of a single linked headline inside a short run.
    headline_target: int = 0
    # Local parent of direct article prose or an uncited, linked service invitation.
    paragraph_parent: int = 0
    # Number of named entries on the first row of an explicitly closed list.
    directory_size: int = 0
    # Local parent of a bold paragraph or a subheading, plus the following list length.
    comparison: tuple[int, int] | None = None
    # Start and exclusive end of a later section, and linked label length.
    continuation: tuple[int, int, int] | None = None
    # Exclusive block ends for consecutive chapters, on the first visible summary.
    expanded_sections: tuple[int, ...] = ()
    # Closed list of short linked headings under a sibling field label.
    value_links: int = 0
    # Local list ID for a single leading linked label followed by unlinked text.
    label_list: int = 0
    # End of linked controls and end of an attributed speaker in visible caption text.
    speaker: tuple[int, int] | None = None
    # List entry and image positions of repeated ratings before this section heading.
    rating_images: tuple[tuple[int, int], ...] = ()
    # Two separate steps in one list item with plain prose between links.
    instruction_links: bool = False


@dataclass(frozen=True, slots=True)
class JournalCounts:
    """Counts of JATS structures encountered while extracting one main article."""

    documents: int = 1
    abstracts: int = 0
    sections: int = 0
    figures: int = 0
    tables: int = 0
    supplements: int = 0
    references: int = 0
    formulas: int = 0
    unresolved: int = 0
    sub_articles: int = 0


@dataclass(frozen=True, slots=True)
class Block:
    text: str
    kind: str = "paragraph"
    link_ratio: float = 0.0
    region: str = "body"
    # Half-open character ranges in text, sorted and non-overlapping.
    literal_spans: tuple[tuple[int, int], ...] = ()
    article: ArticleMark | None = None
    # One-based inclusive cue numbers in file order, independent of external IDs.
    cues: tuple[int, int] | None = None
    # A local relation and the original block index of its HTML label.
    pair: tuple[str, int] | None = None
    # Optional evidence about mathematical notation in an HTML block.
    notation: tuple[str, ...] = ()
    # Visible equation images with no confirmed MathML counterpart.
    math_images: int = 0
    # Character positions before missing formula images in collapsed HTML prose.
    math_image_offsets: tuple[int, ...] = ()
    # HTML heading level, 1 to 6, for heading blocks read from h1 to h6; otherwise 0.
    level: int = field(default=0, compare=False)

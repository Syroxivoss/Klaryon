"""Klaryon filters local text and HTML without pretrained models."""
from .coherence import Coherence, inspect_coherence
from .density import Density, inspect_density
from .english import Finding, inspect_english
from .information import Information, InformationPair, inspect_information
from .markdown import MarkdownDocument, extract_markdown, filter_markdown
from .noise import Noise, inspect_noise
from .quality import Decision, Result, ReviewSpan, filter_blocks, filter_document
from .repetition import Repetition, inspect_repetition
from .types import Block

__version__ = "0.1.1.dev0"

__all__ = ["__version__", "Block", "Coherence", "Decision", "Density", "Finding", "Information", "InformationPair",
           "MarkdownDocument", "Noise", "Repetition", "Result", "extract_markdown", "filter_markdown",
           "ReviewSpan", "filter_blocks", "filter_document", "inspect_coherence",
           "inspect_density", "inspect_english", "inspect_information", "inspect_noise", "inspect_repetition"]

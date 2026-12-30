# What contact masking changes

Klaryon masks a limited set of email addresses and IP literals in extracted blocks before selection, sentence review and duplicate checks. The same masked text supplies `clean.jsonl` and `review.jsonl`. The audit gives the number of replacements in each block. The summary's `masked_occurrences` includes reviewed, dropped and duplicate material.

| Extracted text | After masking |
| --- | --- |
| `Contact O'Neil+desk@example.org.` | `Contact [EMAIL].` |
| `Host.192.0.2.10:8080` | `Host.[IP]:8080` |
| `https://[2001:db8::42]:443/path` | `https://[IP]:443/path` |
| `Server ::ffff:192.0.2.4` | `Server [IP]` |
| `desk＠ｅｘａｍｐｌｅ．ｏｒｇ` | `[EMAIL]` |
| `１９２．０．２．１２:8080` | `[IP]:8080` |
| `values[::1]` | `values[::1]` |

The IPv6 check validates candidates with Python's `ipaddress` module. It skips ambiguous short forms such as `a::b`. Mapped IPv4 suffixes count once with the complete IPv6 address. Ports and URL paths can remain visible. Version numbers, code and dotted numeric strings can resemble addresses. Digits touching an address can hide its boundary.

The matcher also checks a temporary copy with full-width ASCII characters folded and selected formatting marks omitted. These marks include soft hyphens, zero-width spaces, joiners, left-to-right and right-to-left marks, word joiners and embedded byte order marks. A second pass with the marks in place helps distinguish adjacent addresses. Replacements use positions in the original block. The matcher preserves surrounding formatting, including indentation and spelling in code. The usual prose cleanup still removes zero-width spaces.

## Implications for review

- All character positions in review spans refer to the normalized, masked block. If a contact crosses an inline literal boundary and offsets cannot be mapped reliably, language checks abstain on that block.
- Two documents differing only by masked contacts may become exact copies. Use `--dedup none` to inspect separate document records. Repeated blocks within a single document still follow the usual selection rules.
- IDs are copied verbatim. Use opaque labels. Never put a name, email address, private path or other sensitive identifier in an ID.
- Masking does not anonymize a document. It can miss split or unusual addresses and does not generally remove names, credentials, telephone numbers or identifying details. Treat every output file, including review and audit data, as sensitive.

The Python API accepts `filter_document(source, mask_contacts=False)` when an unmasked local inspection is intentional. The file pipeline always enables masking.

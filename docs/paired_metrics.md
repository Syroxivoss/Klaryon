# Paired extraction intervals

Use `experiments.paired_metrics` to compare two policies on identical pages. The helper takes counts and integer cluster IDs. It needs no HTML, page identifiers, hostnames or reference text.

Each nonempty page uses a multiset of consecutive four-word windows under the Klaryon benchmark tokenizer. An input shorter than four words contributes one shorter window. Count the intersection with multiplicity. Exactness means identical word sequences. A perfect window overlap alone does not establish original word order.

```python
from experiments.paired_metrics import Counts, Pair, paired_summary

# Each Pair has the number of reference windows, both policy counts and a group.
# Counts has the intersection size, predicted window count and exact-match flag.
pages = [
    Pair(10, Counts(10, 10, True), Counts(8, 12, False), 0),
    Pair(12, Counts(10, 11, False), Counts(9, 14, False), 0),
    Pair(8, Counts(7, 9, False), Counts(4, 5, False), 1),
]
ordinary = paired_summary(pages, seed=42)
clustered = paired_summary(pages, seed=43, clustered=True)
delta = ordinary["estimates"]["difference"]["f1"]
low, high = ordinary["intervals"]["difference"]["f1"]
print(delta * 100, low * 100, high * 100)
```

## Interpretation

- Input order and cluster assignment must be fixed before sampling. Each draw uses the same page indices for both policies. With clustering, each selected group contributes all of its pages, including repeated groups. Keep the same definition of a group across both arms.
- For each policy, average defined precision and recall separately and take their harmonic mean. A page with an empty prediction has undefined precision. The `empty` counts, `zero_precision` and `zero_f1` show the effect of counting such pages as zero precision.
- The default is 1,000 paired resamples with replacement. The 95% interval uses linear interpolation at the 2.5th and 97.5th percentiles. Recompute the two policies and their difference within each draw. Results are fractions. Multiply differences by 100 to report percentage points.
- Report both original estimates even when the interval for the difference includes zero. Use host or publisher clusters as a sensitivity check. With few independent clusters these intervals can be very unstable. Neither form of resampling corrects for reference errors, sampling bias or tuning on development data.
- Report extraction quality separately from training outcomes and benchmark speed on the same inputs with the same CPU constraints.

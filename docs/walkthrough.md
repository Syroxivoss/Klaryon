# Follow a document through Klaryon

The simplest way to understand the code is to trace a short file. Save this example as `article.html`. It is a software test fixture, not training data.

```html
<nav>Home</nav>
<article>
  <h2>Methods</h2>
  <p>We weighed each sample before the next reading.</p>
  <p>We weighed each sample before the next reading.</p>
  <p>She go to the station every morning.</p>
</article>
```

Run both policies from the project root.

```sh
python -m klaryon filter article.html --out runs/example
python -m klaryon filter article.html --out runs/control-example --mode baseline
```

## 1. Parse

[html.py](../klaryon/html.py) reads the HTML without a browser. Each visible piece becomes a [Block](../klaryon/types.py) with text, a content type, a region and the fraction of non-space characters covered by links. The parser retains the navigation label so the decision is explainable.

## 2. Observe and decide

[quality.py](../klaryon/quality.py) computes the same observations for both policies. Their decisions differ.

| Block | Baseline | Combined | Reason for the combined decision |
| --- | --- | --- | --- |
| Home | Drop | Drop | Navigation landmark |
| Methods | Drop | Keep | A heading is allowed to be short and lack a period |
| We weighed… | Keep | Keep | Prose in the article |
| We weighed… | Drop | Drop | Already accepted in this document |
| She go… | Keep | Review | A narrow English agreement hint, not a definitive diagnosis |

The last sentence is intentionally awkward. A quote, dialect or heading could make a simple grammar rule unreliable. The review queue lets a person check a decision without mixing that text into the default output.

## 3. Write and verify

[pipeline.py](../klaryon/pipeline.py) joins the kept blocks in their original order, then asks [dedup.py](../klaryon/dedup.py) whether the cleaned document duplicates an earlier one. The example has only one document. The repeated sentence is caught earlier, within the document.

In `runs/example`, the clean output contains the heading and one copy of the measurement sentence. The review file has one row. The audit log contains five block decisions, and the summary reports two kept blocks, two dropped blocks and one reviewed block.

To run the regression test for this exact example, use `python -m unittest tests.test_walkthrough -v`. The full [benchmark](evaluation.md) answers a separate question about generalization to real pages.

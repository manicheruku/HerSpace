# My Wardrobe: how the AI works

Everything here is open source, runs locally on CPU, and costs ₹0. No API keys, no paid service.

## What is AI and what is not

| Part | How it works | Is it a trained model? |
| --- | --- | --- |
| Category, garment type, pattern, style, occasion, season | **FashionCLIP** zero-shot classification of the photo | Yes |
| Splitting a person photo into top / bottom / dress / shoes | **SegFormer-B2 clothes** semantic segmentation | Yes |
| "Does this combination look coordinated?" | FashionCLIP embedding of a composite of the pieces, compared with text descriptions of coordinated vs. mismatched outfits | Yes |
| Duplicate detection ("looks like something you already own") | Cosine similarity of stored FashionCLIP embeddings | Yes |
| Dominant colours and colour names | k-means over the garment's pixels, named with HSL bands | Classical computer vision, not a neural net |
| Background removal on single-item photos | Flood-fill from the border, only when the backdrop is plain | Classical computer vision |
| Colour harmony, style affinity, pattern clash, repetition, preferences | Hand-written scoring rules over the extracted attributes | Rules (no learning) |

Models: `patrickjohncyh/fashion-clip` (CLIP ViT-B/32 fine-tuned on fashion data, 151 M parameters, ~580 MB) and
`mattmdjaga/segformer_b2_clothes` (27 M parameters, ~105 MB). They run on **CPU** through PyTorch + Transformers:
about 0.2 s per garment photo and 1.5 s per person photo on a 16-core laptop. No GPU is needed or used.

## Upload pipeline (`app/wardrobe/pipeline.py`)

```
photo ─┬─ Mode A "one piece"      → background tidy → FashionCLIP → attributes
       └─ Mode B "me in an outfit" → SegFormer → one cut-out per garment → FashionCLIP on each → attributes
                                     └ nothing found / wrong cut? → user draws a box → analyse that crop
```

Every proposed attribute carries the model's probability. Low confidence (category < 60 % or a thin lead, pattern < 55 %),
a disagreement between segmentation and the image model, a garment cut off by the photo edge, or a person photo uploaded
as a single item all raise a visible warning and leave the field for the user to choose. Style, occasion and season are
shown as *suggestions* that she can tap to confirm; unconfirmed, the model's distribution is used.

The analysis (palette, probability distributions, embedding) is stored with the item. The models are never run again
for a saved image, and re-uploading the same photo in the same mode reuses the in-memory analysis (20 min TTL).
Older items saved before AI existed can be analysed in one tap (`POST /wardrobe/items/reanalyze`); that never overwrites
anything she entered. If an old item turns out to be a person photo it is flagged and excluded from ranking until fixed.

## Scoring (`app/wardrobe/scoring/`)

For every top × bottom (and every dress):

```
base  = 100 × Σ weight_f × value_f            (weights renormalised over the factors that were computable)
score = clamp(base + preference + conditions − repetition, 0, 100)
```

| Factor | Default weight | Value (0–1) |
| --- | --- | --- |
| Colour harmony | 30 % | share-weighted colour-theory score over both palettes (neutrals, tonal, analogous, complementary, loud clashes) |
| Visual compatibility | 25 % | FashionCLIP coordination probability of the composite outfit image, calibrated `0.25 + 0.75·√p` |
| Style compatibility | 20 % | expected affinity under each piece's style distribution (user tags override the model) |
| Pattern compatibility | 15 % | `1 − 0.75 · strength_a · strength_b`, strengths from the model's pattern probabilities |
| Occasion compatibility | 10 % | histogram overlap of occasion distributions, or fit to the requested occasion |

Bounded adjustments on the 0–100 scale: preferences ±5, season/weather ±6, repetition up to −15 (same outfit worn
recently, or a piece worn in the last two weeks). Weights and bounds are configurable (`WARDROBE_SCORE_WEIGHTS`,
`WARDROBE_PREFERENCE_POINTS`, `WARDROBE_REPETITION_POINTS`; `GET /wardrobe/scoring/config` shows what is active).

**Ranking** is two-stage so the image model is not on the hot path: all combinations get the cheap factors, then the best
30 are sent to FashionCLIP and the result is cached per (item, revision) in `wardrobe_pair_scores`. Editing a piece's
attributes bumps its revision, which invalidates only the combinations that contain it. Finishing pieces (shoes, layer,
bag) are added only when they harmonise with the core outfit; they do not change the core score.

**Explanations** are assembled from the factor details (the actual colour names, the model's confidences, the pattern
strengths, the raw coordination percentage, the adjustments with their reasons). A sentence cannot mention anything that
was not measured.

### Is the score meaningful?

`python scripts/validate_scoring.py` runs the real model through the production engine on synthetic garments: six
harmonious pairs (cream+black, white+navy, lavender+beige, …) against six clashes (neon green+hot pink, orange+purple, …).
Latest run: mean 91.1 vs 70.4; the harmonious pairs ranked above the clashing ones in 36/36 comparisons. Ablation: the
image model alone gets 34/36, colour theory alone 35/36, the combination 36/36. Known weakness: the image model
under-rates classic neutral pairs (raw 0.24 for cream+black) and the calibration plus the colour factor compensate.
These are synthetic silhouettes, so this validates colour/coordination behaviour only. `scripts/validate_vision.py <folder>`
prints what the models extract from your own photos, which is the way to tune the prompts in `vision/prompts.py`.

## Honest limitations

* Style and occasion from a single photo are a weak signal (the model once called a plain black tee "boho"). They are
  softened, shown as suggestions, and always editable. Category, garment type and pattern are far more reliable.
* Body-position segmentation can mislabel: a long brown skirt came back as "bottom" while the image model said "dress".
  The review screen shows both readings.
* Visual compatibility judges a flat composite, not fit, fabric or drape. It is not a virtual try-on and the UI says so.
* Background removal only works on plain backdrops; otherwise the original photo is kept and the user is told.
* Weights are initial assumptions, not learned from her feedback.

## Running it

* **Memory:** both models loaded use roughly **1.4 GB RAM**. That does not fit Render's 512 MB free tier. Without the
  AI packages (or with `WARDROBE_AI_ENABLED=false`) the app still works: uploads go to manual review and ranking uses
  colour/style/pattern/occasion only, and says so. Options for hosting the AI: run it on the machine you use, a small VM,
  or a separate free Hugging Face Space; none is configured here.
* **First use** downloads ~700 MB from Hugging Face (`python -m app.wardrobe.vision.download` to do it ahead of time).
* **Tests:** `python -m pytest` runs against a deterministic fake engine (no PyTorch). `RUN_AI_TESTS=1 python -m pytest
  tests/test_wardrobe_ai_real.py` runs the real models.

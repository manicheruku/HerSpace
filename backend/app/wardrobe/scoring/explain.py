"""Explanations built strictly from the factor details of a scored outfit."""

from __future__ import annotations

from app.wardrobe.color import NEUTRAL_NAMES
from app.wardrobe.scoring.model import Context, ItemView, ScoredOutfit


def grade(score: float) -> str:
    if score >= 85:
        return "Excellent pairing"
    if score >= 70:
        return "Good pairing"
    if score >= 55:
        return "Decent pairing"
    return "Weak pairing"


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def _color_sentence(d: dict, a: ItemView, b: ItemView | None) -> str:
    ca, cb, rel = d.get("a_color"), d.get("b_color"), d.get("relation")
    if d.get("single_piece"):
        if rel == "single-colour":
            return f"The {ca} dress is one coherent colour."
        return f"The dress's {ca} and {cb} work together ({rel})."
    a_name = f"{ca} {a.category}"
    b_name = f"{cb} {b.category}" if b else cb
    if rel in ("classic-neutrals", "neutrals"):
        return f"The {a_name} and {b_name} are both easy neutrals, so they sit together calmly."
    if rel == "dark-neutrals":
        return f"The {a_name} with the {b_name} is a sleek pairing of deep neutrals."
    if rel == "neutral-with-colour":
        neutral, colour = (a_name, b_name) if ca in NEUTRAL_NAMES else (b_name, a_name)
        return f"The neutral {neutral} lets the {colour} stand out without competing."
    if rel == "tonal":
        return f"The {a_name} and {b_name} share a colour family for a soft, tonal look."
    if rel == "analogous":
        return f"The {a_name} and {b_name} are neighbours on the colour wheel, so they blend smoothly."
    if rel == "complementary":
        return f"The {a_name} and {b_name} sit opposite on the colour wheel, adding contrast."
    return f"The {a_name} with the {b_name} is a bolder colour pairing."


def _style_sentence(d: dict) -> str:
    sa, sb = d["a_style"], d["b_style"]
    both_tagged = d["a_confirmed"] and d["b_confirmed"]
    if d["shared"]:
        if both_tagged:
            how = "you tagged both that way"
        elif not (d["a_confirmed"] or d["b_confirmed"]):
            how = f"model confidence {_pct(d['a_conf'])} and {_pct(d['b_conf'])}"
        else:
            how = "one tagged by you, one read by the model"
        return f"Both pieces read as {sa} ({how})."
    verdict = "work together" if d.get("affinity_ok", True) else "are a stretch together"
    return f"Styles: {sa} with {sb}, which {verdict}."


def _pattern_sentence(d: dict) -> str:
    if d.get("single_piece"):
        return ""
    if d["clash"]:
        return f"Both are patterned ({d['a_pattern']} and {d['b_pattern']}), which may compete."
    if d["a_strength"] > 0.5 or d["b_strength"] > 0.5:
        patterned = d["a_pattern"] if d["a_strength"] > 0.5 else d["b_pattern"]
        return f"Only one piece is patterned ({patterned}), so nothing clashes."
    return "Both are plain, so the patterns don't clash."


def explain(items: list[ItemView], scored: ScoredOutfit, ctx: Context) -> str:
    order = {"top": 0, "bottom": 1, "dress": 2}
    core = sorted((i for i in items if i.id in scored.core_ids), key=lambda i: order.get(i.category, 3))
    a = core[0]
    b = core[1] if len(core) > 1 else None
    by_name = {f.name: f for f in scored.factors}
    parts = [f"{round(scored.score)}/100 — {grade(scored.score)}."]

    if "color" in by_name and by_name["color"].available:
        parts.append(_color_sentence(by_name["color"].detail, a, b))
    st = by_name.get("style")
    if st and st.available:
        det = dict(st.detail)
        det["affinity_ok"] = st.value >= 0.6
        parts.append(_style_sentence(det))
    pt = by_name.get("pattern")
    if pt and pt.available:
        s = _pattern_sentence(pt.detail)
        if s:
            parts.append(s)
    vis = by_name.get("visual")
    if vis and vis.available:
        raw = vis.detail["raw"]
        verdict = "reads as coordinated" if raw >= 0.4 else "reads as moderately coordinated" if raw >= 0.12 else "reads as less coordinated"
        parts.append(f"The FashionCLIP image model says the combined look {verdict} ({_pct(raw)}).")
    oc = by_name.get("occasion")
    if oc and oc.available:
        d = oc.detail
        if "requested" in d:
            parts.append(f"Suitability for {d['requested']}: {_pct(d['a_fit'])}" + (f" and {_pct(d['b_fit'])}" if "b_fit" in d else "") + " of each piece's best occasion.")
        elif oc.value >= 0.6 and d.get("shared_list"):
            parts.append(f"They overlap on {', '.join(d['shared_list'])} occasions.")
    for adj in scored.adjustments:
        sign = "+" if adj.points > 0 else "−"
        parts.append(f"({sign}{abs(adj.points):g}) {adj.reason}.")
    if any(f.name == "visual" and not f.available for f in scored.factors):
        parts.append("The image model wasn't available, so this score uses colour, style, pattern and occasion only.")
    return " ".join(p for p in parts if p)


def attributes_used(items: list[ItemView]) -> list[dict]:
    """The analysed attributes that fed the score, per piece, for display."""
    out = []
    for i in items:
        top_style = max(i.style_probs, key=i.style_probs.get) if i.style_probs else None  # type: ignore[arg-type]
        top_occ = max(i.occasion_probs, key=i.occasion_probs.get) if i.occasion_probs else None  # type: ignore[arg-type]
        out.append({
            "item_id": i.id,
            "name": i.name,
            "category": i.category,
            "garment_type": i.garment_type,
            "colors": [{"name": c.info.name, "hex": c.info.hex, "share": round(c.share, 2)} for c in i.palette[:3]],
            "pattern": i.pattern,
            "style": {"label": top_style, "confidence": round(i.style_probs[top_style], 2), "confirmed": i.style_confirmed} if top_style else None,
            "occasion": {"label": top_occ, "confidence": round(i.occasion_probs[top_occ], 2), "confirmed": i.occasion_confirmed} if top_occ else None,
            "ai_analysed": i.ai_used,
        })
    return out

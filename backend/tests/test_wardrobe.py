"""My Wardrobe: AI analysis pipeline, scoring engine, ranking, daily pick and diary.

The vision models are replaced by ``FakeEngine`` so this suite is fast and needs no
PyTorch. What is under test here is everything *around* the models: the pipeline,
persistence and caching, the scoring maths, ranking and the API. The real models are
exercised by ``test_wardrobe_ai_real.py`` (opt-in) and ``scripts/validate_vision.py``.
"""

import io
from datetime import date, timedelta

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.services import wardrobe_service
from app.wardrobe import color as colorlib
from app.wardrobe import pipeline
from app.wardrobe.scoring import ranking
from app.wardrobe.scoring.config import ScoringConfig, calibrate_visual
from app.wardrobe.scoring.engine import score_core
from app.wardrobe.scoring.explain import explain
from app.wardrobe.scoring.model import Context, ItemView, PaletteColor
from app.wardrobe.vision import set_engine
from tests.fake_vision import FakeEngine

AUTH = "/api/v1/auth"
W = "/api/v1/wardrobe"


@pytest.fixture
def fake(monkeypatch):
    engine = FakeEngine()
    set_engine(engine)
    pipeline.store._items.clear()
    monkeypatch.setattr(wardrobe_service, "_safe_weather", lambda user: None)
    yield engine
    set_engine(None)


def _headers(client, email="stylist@example.com"):
    token = client.post(f"{AUTH}/register", json={"name": "S", "email": email, "password": "supersecret123"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _photo(rgb, size=(300, 400), fmt="PNG"):
    img = Image.new("RGB", size, (236, 232, 228))
    ImageDraw.Draw(img).rectangle((60, 70, size[0] - 60, size[1] - 70), fill=rgb)
    buf = io.BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()


def _analyze(client, h, rgb, mode="item", **kw):
    return client.post(f"{W}/items/analyze", headers=h, data={"mode": mode}, files={"file": ("p.png", _photo(rgb), "image/png")}, **kw)


def _save(client, h, analysis, cand=None, **over):
    cand = cand or analysis["candidates"][0]
    data = {
        "token": analysis["token"], "candidate_key": cand["key"], "name": cand["name"],
        "category": cand["category"]["value"] or "top",
        "primary_color": cand["palette"][0]["name"], "primary_hex": cand["palette"][0]["hex"],
        "pattern": cand["pattern"]["value"] or "solid",
    }
    data.update(over)
    return client.post(f"{W}/items", headers=h, data=data)


def _add(client, h, fake, rgb, category, **attrs):
    fake.next(category=category, **attrs)
    a = _analyze(client, h, rgb).json()
    r = _save(client, h, a)
    assert r.status_code == 201, r.text
    return r.json()


CLOSET = {
    "cream": ((240, 228, 205), "top"),
    "lav": ((196, 176, 226), "top"),
    "neon": ((60, 255, 60), "top"),
    "black": ((25, 25, 28), "bottom"),
    "jeans": ((70, 100, 150), "bottom"),
    "beige": ((214, 192, 160), "bottom"),
    "pink": ((255, 20, 147), "bottom"),
}


def _seed(client, h, fake):
    fake.coord_fn = lambda im: 0.1 if _mean_sat(im) > 0.7 else 0.5
    return {k: _add(client, h, fake, rgb, cat)["id"] for k, (rgb, cat) in CLOSET.items()}


def _mean_sat(im):
    arr = np.asarray(im.convert("HSV")).reshape(-1, 3).astype(float)
    non_white = arr[arr[:, 1] > 25]
    return float(non_white[:, 1].mean() / 255) if len(non_white) else 0.0


# ------------------------------ colour theory ------------------------------ #

def test_color_naming_and_harmony():
    assert colorlib.describe("#19191c").name == "black"
    assert colorlib.describe("#f5ebd7").name == "cream"
    assert colorlib.describe("#882f49").name == "burgundy"
    neutral = colorlib.harmony(colorlib.describe("#f5ebd7"), colorlib.describe("#19191c"))[0]
    clash = colorlib.harmony(colorlib.describe("#ff2200"), colorlib.describe("#00cc44"))[0]
    assert neutral > 0.85 > clash


# ------------------------- upload mode A: single item ----------------------- #

def test_requires_auth(client, fake):
    assert client.get(f"{W}/items").status_code in (401, 403)


def test_analyze_returns_model_attributes_with_confidence(client, fake):
    h = _headers(client)
    fake.next(category="bottom", pattern="striped", style="elegant", occasion="office")
    r = _analyze(client, h, (25, 25, 28))
    assert r.status_code == 200
    a = r.json()
    c = a["candidates"][0]
    assert a["ai_status"] == "ready" and c["ai_used"] and c["model"] == "fake-clip"
    assert c["category"]["value"] == "bottom" and c["category"]["confidence"] == pytest.approx(0.9)
    assert c["pattern"]["value"] == "striped"
    assert c["styles"][0][0] == "elegant" and c["occasions"][0][0] == "office"
    assert c["palette"][0]["name"] == "black"
    assert c["preview_data_url"].startswith("data:image/webp;base64,")
    assert a["timings"]["total_ms"] >= 0


def test_low_confidence_is_flagged_for_review_not_invented(client, fake):
    h = _headers(client)
    fake.next(category="top", category_p=0.35, pattern_p=0.3)
    c = _analyze(client, h, (200, 50, 50)).json()["candidates"][0]
    assert c["category"]["needs_review"] and c["pattern"]["needs_review"] and c["needs_review"]
    assert any("Not sure about the category" in w for w in c["warnings"])


def test_same_photo_is_analysed_once(client, fake):
    h = _headers(client)
    first = _analyze(client, h, (25, 25, 28)).json()
    second = _analyze(client, h, (25, 25, 28)).json()
    assert fake.analyse_calls == 1 and first["token"] == second["token"]
    _analyze(client, h, (25, 25, 28), mode="outfit")  # different mode is a different analysis
    assert fake.segment_calls == 1


def test_saved_item_persists_ai_attributes_and_embedding(client, fake, db_session):
    h = _headers(client)
    fake.next(category="top", pattern="striped", style="minimal")
    a = _analyze(client, h, (240, 228, 205)).json()
    item = _save(client, h, a, name="Cream tee").json()
    assert item["ai_used"] and item["ai_model"] == "fake-clip" and item["source"] == "item_photo"
    from app.models.wardrobe import WardrobeItem
    row = db_session.get(WardrobeItem, item["id"])
    assert row.embedding and len(row.embedding) == 512 * 2  # float16
    assert row.ai_attributes["style"]["minimal"] == pytest.approx(0.6)
    # saving didn't run the model a second time
    assert fake.analyse_calls == 1


def test_expired_session_requires_reupload_and_file_fallback_works(client, fake):
    h = _headers(client)
    a = _analyze(client, h, (25, 25, 28)).json()
    pipeline.store._items.clear()
    data = {"token": a["token"], "candidate_key": "a", "name": "Black thing", "category": "bottom",
            "primary_color": "black", "primary_hex": "#19191c"}
    assert client.post(f"{W}/items", headers=h, data=data).status_code == 410
    ok = client.post(f"{W}/items", headers=h, data=data, files={"file": ("p.png", _photo((25, 25, 28)), "image/png")})
    assert ok.status_code == 201


def test_sessions_are_private_to_their_owner(client, fake):
    a = _headers(client, "a@example.com")
    b = _headers(client, "b@example.com")
    an = _analyze(client, a, (25, 25, 28)).json()
    data = {"token": an["token"], "candidate_key": "a", "name": "x", "category": "top", "primary_color": "black", "primary_hex": "#19191c"}
    assert client.post(f"{W}/items", headers=b, data=data).status_code == 410


def test_person_photo_in_item_mode_suggests_outfit_mode(client, fake):
    h = _headers(client)
    fake.person_photo = True
    fake.next(category="top", category_p=0.6)
    a = _analyze(client, h, (25, 25, 28)).json()
    assert a["person_detected"] and a["suggested_mode"] == "outfit"
    assert any("person" in w for w in a["candidates"][0]["warnings"])


def test_ai_unavailable_degrades_to_manual_review(client, fake):
    h = _headers(client)
    fake.available = False
    assert client.get(f"{W}/ai/status", headers=h).json()["available"] is False
    a = _analyze(client, h, (25, 25, 28)).json()
    c = a["candidates"][0]
    assert a["ai_status"] == "unavailable" and not c["ai_used"]
    assert c["category"]["value"] is None and c["category"]["needs_review"] and c["palette"][0]["name"] == "black"
    r = _save(client, h, a, category="bottom")
    assert r.status_code == 201 and r.json()["ai_used"] is False


def test_duplicate_detection_uses_embeddings(client, fake):
    h = _headers(client)
    first = _add(client, h, fake, (25, 25, 28), "bottom")
    a = _analyze(client, h, (26, 25, 28)).json()  # nearly identical colour
    assert a["candidates"][0]["similar_items"][0]["id"] == first["id"]
    b = _analyze(client, h, (200, 40, 40)).json()
    assert b["candidates"][0]["similar_items"] == []


# ------------------------ upload mode B: outfit photo ----------------------- #

def test_outfit_photo_is_split_into_top_and_bottom(client, fake):
    h = _headers(client)
    fake.next(category="top", pattern="striped")
    fake.next(category="bottom")
    a = _analyze(client, h, (120, 90, 60), mode="outfit").json()
    cats = {c["category"]["value"] for c in a["candidates"]}
    assert {"top", "bottom"} <= cats and a["original_data_url"].startswith("data:image")
    assert all(c["source"] == "outfit_photo_extract" and c["has_cutout"] for c in a["candidates"])
    top = next(c for c in a["candidates"] if c["category"]["value"] == "top")
    saved = _save(client, h, a, cand=top).json()
    assert saved["source"] == "outfit_photo_extract" and saved["category"] == "top"
    # the full-body photo itself was not stored as the garment
    img = client.get(f"{W}/items/{saved['id']}/image?size=full", headers=h)
    stored = Image.open(io.BytesIO(img.content))
    assert stored.size[0] < 300 * 0.6 and stored.size[1] < 400


def test_manual_crop_when_segmentation_misses(client, fake):
    h = _headers(client)
    a = _analyze(client, h, (120, 90, 60), mode="outfit").json()
    fake.next(category="bottom")
    r = client.post(f"{W}/items/analyze/{a['token']}/crop", headers=h, json={"box": [0.2, 0.55, 0.8, 0.95]})
    assert r.status_code == 200
    manual = [c for c in r.json()["candidates"] if c["source"] == "manual_crop"]
    assert len(manual) == 1 and manual[0]["category"]["value"] == "bottom"
    assert client.post(f"{W}/items/analyze/{a['token']}/crop", headers=h, json={"box": [0.5, 0.5, 0.51, 0.51]}).status_code == 422
    assert client.post(f"{W}/items/analyze/nope/crop", headers=h, json={"box": [0, 0, 1, 1]}).status_code == 410


def test_bad_uploads_rejected(client, fake):
    h = _headers(client)
    assert client.post(f"{W}/items/analyze", headers=h, data={"mode": "item"}, files={"file": ("a.png", b"nope", "image/png")}).status_code == 422
    gif = io.BytesIO()
    Image.new("RGB", (100, 100)).save(gif, "GIF")
    assert client.post(f"{W}/items/analyze", headers=h, data={"mode": "item"}, files={"file": ("a.gif", gif.getvalue(), "image/gif")}).status_code == 422
    assert client.post(f"{W}/items/analyze", headers=h, data={"mode": "item"}, files={"file": ("a.png", b"0" * (9 * 1024 * 1024), "image/png")}).status_code == 413
    assert client.post(f"{W}/items/analyze", headers=h, data={"mode": "weird"}, files={"file": ("a.png", _photo((1, 2, 3)), "image/png")}).status_code == 422


# ------------------------------- closet CRUD -------------------------------- #

def test_crud_privacy_and_revisions(client, fake, db_session):
    a = _headers(client, "a@example.com")
    b = _headers(client, "b@example.com")
    item = _add(client, a, fake, (200, 50, 50), "top")
    assert client.get(f"{W}/items/{item['id']}", headers=b).status_code == 404
    assert client.get(f"{W}/items/{item['id']}/image", headers=b).status_code == 404
    assert client.get(f"{W}/items", headers=b).json() == []
    from app.models.wardrobe import WardrobeItem
    assert db_session.get(WardrobeItem, item["id"]).revision == 1
    upd = client.put(f"{W}/items/{item['id']}", headers=a, json={"pattern": "floral", "styles": ["boho"]}).json()
    assert upd["pattern"] == "floral"
    db_session.expire_all()
    row = db_session.get(WardrobeItem, item["id"])
    assert row.revision == 2 and row.ai_attributes["pattern_edited"] is True
    assert client.put(f"{W}/items/{item['id']}", headers=a, json={"name": "Renamed"}).status_code == 200
    db_session.expire_all()
    assert db_session.get(WardrobeItem, item["id"]).revision == 2  # a rename doesn't change scoring
    assert client.delete(f"{W}/items/{item['id']}", headers=a).status_code == 204
    assert client.get(f"{W}/items/{item['id']}", headers=a).status_code == 404


def test_reanalyze_legacy_items_keeps_user_values(client, fake, db_session):
    h = _headers(client)
    item = _add(client, h, fake, (25, 25, 28), "bottom")
    from app.models.wardrobe import WardrobeItem
    row = db_session.get(WardrobeItem, item["id"])
    row.ai_attributes, row.embedding, row.analysis_model = None, None, None  # as saved by the first release
    db_session.commit()
    fake.next(category="top")  # the model would disagree; her category must win
    r = client.post(f"{W}/items/reanalyze", headers=h).json()
    assert r["analysed"] == 1
    db_session.expire_all()
    row = db_session.get(WardrobeItem, item["id"])
    assert row.category == "bottom" and row.ai_attributes["ai_used"] and row.embedding


# ----------------------------- scoring engine ------------------------------ #

def _view(i, cat, hex_, *, pattern="solid", style="casual", occasion="casual", seasons=(), last_worn=None, pattern_p=None):
    c = colorlib.describe(hex_)
    return ItemView(
        id=i, revision=1, name=f"{c.name} {cat}", category=cat, garment_type=None,
        palette=(PaletteColor(c, 1.0),), pattern=pattern,
        pattern_probs={} if pattern_p is None else pattern_p, pattern_confirmed=pattern_p is None,
        style_probs={style: 1.0}, style_confirmed=True, occasion_probs={occasion: 1.0}, occasion_confirmed=True,
        seasons=frozenset(seasons), last_worn_on=last_worn, wear_count=0, ai_used=True,
    )


CTX = Context(today=date(2026, 6, 10), season="summer")
CFG = ScoringConfig()


def test_default_weights_match_the_brief_and_are_validated():
    n = CFG.normalised()
    assert n == pytest.approx({"color": 0.30, "visual": 0.25, "style": 0.20, "pattern": 0.15, "occasion": 0.10})
    with pytest.raises(ValueError):
        ScoringConfig(weights={"colour": 1.0})
    with pytest.raises(ValueError):
        ScoringConfig(weights={"color": 0.0})
    assert ScoringConfig(weights={"color": 3, "style": 1}).normalised() == pytest.approx({"color": 0.75, "style": 0.25})


def test_score_is_the_weighted_sum_of_factors():
    top, bottom = _view(1, "top", "#f5ebd7"), _view(2, "bottom", "#19191c")
    s = score_core([top, bottom], [], CTX, CFG, visual_raw=0.5)
    by = {f.name: f.value for f in s.factors}
    expected = 100 * sum(CFG.normalised()[k] * by[k] for k in by)
    assert s.base_score == pytest.approx(expected, abs=0.2)
    assert sum(s.contributions.values()) == pytest.approx(s.base_score, abs=0.3)
    assert s.score == s.base_score and 0 <= s.score <= 100


def test_neutral_pair_outscores_a_clash_and_the_ordering_follows_inputs():
    neutral = score_core([_view(1, "top", "#f5ebd7"), _view(2, "bottom", "#19191c")], [], CTX, CFG, visual_raw=0.3)
    clash = score_core([_view(1, "top", "#3cff3c"), _view(2, "bottom", "#ff1493")], [], CTX, CFG, visual_raw=0.03)
    assert neutral.score > clash.score + 15
    low_vis = score_core([_view(1, "top", "#f5ebd7"), _view(2, "bottom", "#19191c")], [], CTX, CFG, visual_raw=0.02)
    assert neutral.score > low_vis.score  # a better image-model verdict raises the score


def test_pattern_clash_and_style_mismatch_lower_the_score():
    plain = score_core([_view(1, "top", "#f5ebd7"), _view(2, "bottom", "#19191c")], [], CTX, CFG, visual_raw=0.4)
    busy = score_core([_view(1, "top", "#f5ebd7", pattern="striped"), _view(2, "bottom", "#19191c", pattern="floral")], [], CTX, CFG, visual_raw=0.4)
    assert plain.score > busy.score
    mismatch = score_core([_view(1, "top", "#f5ebd7", style="formal"), _view(2, "bottom", "#19191c", style="sporty")], [], CTX, CFG, visual_raw=0.4)
    assert plain.score > mismatch.score


def test_model_pattern_probabilities_are_used_when_not_confirmed():
    solid = _view(1, "top", "#f5ebd7", pattern_p={"solid": 0.95, "striped": 0.05})
    striped = _view(2, "bottom", "#19191c", pattern_p={"solid": 0.05, "striped": 0.95})
    other = _view(3, "bottom", "#19191c", pattern_p={"solid": 0.05, "floral": 0.95})
    ok = score_core([solid, striped], [], CTX, CFG, visual_raw=0.4)
    clash = score_core([_view(4, "top", "#f5ebd7", pattern_p={"solid": 0.05, "striped": 0.95}), other], [], CTX, CFG, visual_raw=0.4)
    assert ok.score > clash.score


def test_weights_are_configurable_and_change_rankings():
    a = [_view(1, "top", "#f5ebd7"), _view(2, "bottom", "#19191c")]       # great colour
    b = [_view(1, "top", "#3cff3c"), _view(2, "bottom", "#ff1493")]       # terrible colour
    colour_heavy = ScoringConfig(weights={"color": 1.0})
    gap_heavy = score_core(a, [], CTX, colour_heavy, visual_raw=None).score - score_core(b, [], CTX, colour_heavy, visual_raw=None).score
    gap_default = score_core(a, [], CTX, CFG, visual_raw=0.3).score - score_core(b, [], CTX, CFG, visual_raw=0.3).score
    assert gap_heavy > gap_default > 0


def test_missing_visual_factor_renormalises_instead_of_zeroing():
    a = [_view(1, "top", "#f5ebd7"), _view(2, "bottom", "#19191c")]
    s = score_core(a, [], CTX, CFG, visual_raw=None)
    assert "visual" not in s.weights and sum(s.weights.values()) == pytest.approx(1.0)
    assert s.score > 60
    assert "image model wasn't available" in explain(a, s, CTX)


def test_repetition_penalty_scales_with_recency_and_is_bounded():
    top, bottom = _view(1, "top", "#f5ebd7"), _view(2, "bottom", "#19191c")
    fresh = score_core([top, bottom], [], CTX, CFG, visual_raw=0.4)
    ctx = Context(today=CTX.today, season="summer", worn_signatures={"1-2": CTX.today - timedelta(days=1)})
    yesterday = score_core([top, bottom], [], ctx, CFG, visual_raw=0.4)
    ctx2 = Context(today=CTX.today, season="summer", worn_signatures={"1-2": CTX.today - timedelta(days=10)})
    long_ago = score_core([top, bottom], [], ctx2, CFG, visual_raw=0.4)
    assert fresh.score > long_ago.score > yesterday.score
    assert fresh.score - yesterday.score <= CFG.repetition_points + 0.1
    assert [a.name for a in yesterday.adjustments] == ["repetition"]


def test_preferences_nudge_within_bounds():
    top, bottom = _view(1, "top", "#f5ebd7", style="minimal"), _view(2, "bottom", "#19191c", style="minimal")
    base = score_core([top, bottom], [], CTX, CFG, visual_raw=0.4).score
    liked = score_core([top, bottom], [], Context(today=CTX.today, season="summer", pref_styles={"minimal"}, fav_colors={"cream"}), CFG, visual_raw=0.4)
    disliked = score_core([top, bottom], [], Context(today=CTX.today, season="summer", avoided_colors={"black"}), CFG, visual_raw=0.4)
    assert liked.score > base > disliked.score
    assert liked.score - base <= CFG.preference_points + 0.1


def test_explanation_is_grounded_in_the_analysed_attributes():
    top, bottom = _view(1, "top", "#f5ebd7", style="casual"), _view(2, "bottom", "#466496", style="casual")
    s = score_core([top, bottom], [], CTX, CFG, visual_raw=0.55)
    text = explain([top, bottom], s, CTX)
    assert text.startswith(f"{round(s.score)}/100")
    assert "cream top" in text and "denim bottom" in text  # the actual detected colour names
    assert "casual" in text and "patterns don't clash" in text and "FashionCLIP" in text
    assert "55%" in text  # the actual model number


def test_calibration_is_monotonic_and_bounded():
    xs = [calibrate_visual(p / 20) for p in range(21)]
    assert xs == sorted(xs) and 0.25 <= xs[0] and xs[-1] == pytest.approx(1.0)


def test_ranking_orders_all_valid_combinations_and_skips_unavailable():
    tops = [_view(1, "top", "#f5ebd7"), _view(2, "top", "#3cff3c")]
    bottoms = [_view(3, "bottom", "#19191c"), _view(4, "bottom", "#ff1493")]

    class Vis:
        model = "fake"

        def scores(self, cores):
            return [0.03 if {c.primary.name for c in core} & {"pink", "green", "magenta"} else 0.4 for core in cores]

    ranked, stats = ranking.generate(tops + bottoms, CTX, CFG, Vis(), limit=10)
    assert stats.considered == 4 and stats.visual_used
    assert ranked[0].core_ids == (1, 3)
    scores = [r.score for r in ranked]
    assert scores == sorted(scores, reverse=True) and len(set(scores)) > 1
    only = ranking.generate([t for t in tops + bottoms if t.id != 3], CTX, CFG, Vis(), limit=10)[0]
    assert all(3 not in r.item_ids for r in only)


def test_extras_are_added_only_when_they_suit():
    top, bottom = _view(1, "top", "#c8b4e6"), _view(2, "bottom", "#d7c3a5")  # lavender + beige
    white_shoes = _view(3, "shoes", "#fafafa")
    loud_shoes = _view(4, "shoes", "#ff7a00")  # orange against lavender is a strain
    good, _ = ranking.generate([top, bottom, white_shoes], CTX, CFG, None, limit=3)
    bad, _ = ranking.generate([top, bottom, loud_shoes], CTX, CFG, None, limit=3)
    assert good[0].extras == (3,) and bad[0].extras == ()


# -------------------------------- ranking API ------------------------------- #

def test_generate_ranks_real_combinations_with_breakdown(client, fake):
    h = _headers(client)
    ids = _seed(client, h, fake)
    r = client.post(f"{W}/outfits/generate", headers=h, json={"limit": 12}).json()
    assert r["stats"]["tops"] == 3 and r["stats"]["bottoms"] == 4 and r["stats"]["considered"] == 12
    assert r["stats"]["visual_used"] and r["stats"]["weights"]["visual"] == pytest.approx(0.25)
    outfits = r["outfits"]
    scores = [o["score"] for o in outfits]
    assert scores == sorted(scores, reverse=True) and scores[0] > scores[-1] + 10
    best = outfits[0]
    assert {i["id"] for i in best["items"]} <= set(ids.values())
    assert [f["name"] for f in best["factors"]] == ["color", "visual", "style", "pattern", "occasion"]
    assert sum(f["points"] for f in best["factors"]) == pytest.approx(best["base_score"], abs=0.3)
    assert best["explanation"].startswith(f"{round(best['score'])}/100") and best["attributes"][0]["colors"]
    names = [{i["name"] for i in o["items"]} for o in outfits]
    clash = [s for s, n in zip(scores, outfits) if {ids["neon"], ids["pink"]} == {i["id"] for i in n["items"]}]
    assert clash and clash[0] < best["score"] - 10
    cores = [tuple(sorted(o["core_ids"])) for o in outfits]
    assert len(set(cores)) == len(cores) and names


def test_visual_scores_are_cached_and_invalidated_by_edits(client, fake):
    h = _headers(client)
    ids = _seed(client, h, fake)
    client.post(f"{W}/outfits/generate", headers=h, json={})
    first = fake.composites_scored
    assert first == 12
    r = client.post(f"{W}/outfits/generate", headers=h, json={}).json()
    assert fake.composites_scored == first and r["stats"]["visual_cached"] == 12 and r["stats"]["visual_computed"] == 0
    client.put(f"{W}/items/{ids['cream']}", headers=h, json={"pattern": "striped"})  # scoring-relevant edit
    client.post(f"{W}/outfits/generate", headers=h, json={})
    assert fake.composites_scored == first + 4  # only the 4 combinations containing that top


def test_generate_falls_back_without_the_image_model(client, fake):
    h = _headers(client)
    _seed(client, h, fake)
    fake.available = False
    r = client.post(f"{W}/outfits/generate", headers=h, json={}).json()
    assert r["outfits"] and r["stats"]["visual_used"] is False
    assert "visual" not in [f["name"] for f in r["outfits"][0]["factors"] if f["available"]]
    assert "wasn't available" in r["outfits"][0]["explanation"]


def test_generate_respects_exclusions_occasion_and_gaps(client, fake):
    h = _headers(client)
    empty = client.post(f"{W}/outfits/generate", headers=h, json={}).json()
    assert empty["outfits"] == [] and "closet" in empty["message"].lower()
    ids = _seed(client, h, fake)
    r = client.post(f"{W}/outfits/generate", headers=h, json={"exclude_item_ids": [ids["black"]]}).json()["outfits"]
    assert r and all(ids["black"] not in [i["id"] for i in o["items"]] for o in r)
    client.put(f"{W}/items/{ids['black']}", headers=h, json={"status": "laundry"})
    r = client.post(f"{W}/outfits/generate", headers=h, json={}).json()["outfits"]
    assert all(ids["black"] not in [i["id"] for i in o["items"]] for o in r)


def test_requested_occasion_changes_the_ranking(client, fake):
    h = _headers(client)
    fake.coord_fn = lambda im: 0.4
    _add(client, h, fake, (240, 228, 205), "top", occasion="office")
    _add(client, h, fake, (196, 176, 226), "top", occasion="party")
    _add(client, h, fake, (25, 25, 28), "bottom", occasion="office")
    office = client.post(f"{W}/outfits/generate", headers=h, json={"occasion": "office"}).json()["outfits"]
    party = client.post(f"{W}/outfits/generate", headers=h, json={"occasion": "party"}).json()["outfits"]
    assert office[0]["items"][0]["name"] != party[0]["items"][0]["name"] or office[0]["score"] != party[0]["score"]
    top_office = {i["name"]: o["score"] for o in office for i in o["items"] if i["category"] == "top"}
    assert max(top_office, key=top_office.get).startswith("Cream")


def test_preview_save_favorite_flow(client, fake):
    h = _headers(client)
    ids = _seed(client, h, fake)
    pv = client.get(f"{W}/preview?item_ids={ids['cream']},{ids['black']}", headers=h)
    assert pv.status_code == 200 and Image.open(io.BytesIO(pv.content)).size == (800, 1000)
    assert client.post(f"{W}/outfits", headers=h, json={"item_ids": [ids["cream"], ids["lav"]]}).status_code == 422
    o = client.post(f"{W}/outfits", headers=h, json={"item_ids": [ids["cream"], ids["jeans"]]}).json()
    assert o["score"] is not None and o["explanation"] and o["factors"]
    again = client.post(f"{W}/outfits", headers=h, json={"item_ids": [ids["jeans"], ids["cream"]]}).json()
    assert again["id"] == o["id"]
    assert client.post(f"{W}/outfits/{o['id']}/favorite", headers=h, json={"favorite": True}).json()["is_favorite"] is True
    assert [x["id"] for x in client.get(f"{W}/outfits?favorites=true", headers=h).json()] == [o["id"]]


# ----------------------------- daily + diary ------------------------------- #

def test_daily_recommendation_flow(client, fake):
    h = _headers(client)
    _seed(client, h, fake)
    today = date.today().isoformat()
    first = client.get(f"{W}/daily-recommendation?on={today}", headers=h).json()
    o1 = first["outfit"]
    assert o1 and o1["score"] > 50 and o1["explanation"] and not first["already_worn"] and first["stats"]["considered"] == 12
    assert client.get(f"{W}/daily-recommendation?on={today}", headers=h).json()["outfit"]["id"] == o1["id"]
    second = client.post(f"{W}/daily-recommendation/regenerate?on={today}", headers=h).json()
    assert second["outfit"]["id"] != o1["id"] and second["skipped_count"] == 1
    assert client.post(f"{W}/outfits/{second['outfit']['id']}/mark-worn", headers=h, json={"worn_on": today}).status_code == 200
    after = client.get(f"{W}/daily-recommendation?on={today}", headers=h).json()
    assert after["already_worn"] and after["outfit"]["id"] == second["outfit"]["id"]
    items = {i["id"]: i for i in client.get(f"{W}/items", headers=h).json()}
    assert all(items[i["id"]]["wear_count"] == 1 for i in second["outfit"]["items"])
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    nxt = client.get(f"{W}/daily-recommendation?on={tomorrow}", headers=h).json()["outfit"]
    assert set(nxt["core_ids"]) != set(second["outfit"]["core_ids"])


def test_recently_worn_outfit_scores_lower_next_time(client, fake):
    h = _headers(client)
    ids = _seed(client, h, fake)
    o = client.post(f"{W}/outfits", headers=h, json={"item_ids": [ids["cream"], ids["black"]]}).json()
    before = next(x for x in client.post(f"{W}/outfits/generate", headers=h, json={"limit": 12}).json()["outfits"] if x["id"] == o["id"])["score"]
    client.post(f"{W}/outfits/{o['id']}/mark-worn", headers=h, json={})
    out = client.post(f"{W}/outfits/generate", headers=h, json={"limit": 12}).json()["outfits"]
    after = next(x for x in out if x["id"] == o["id"])
    assert after["score"] < before and any(a["name"] == "repetition" for a in after["adjustments"])


def test_daily_empty_closet_explains(client, fake):
    h = _headers(client)
    r = client.get(f"{W}/daily-recommendation", headers=h).json()
    assert r["outfit"] is None and r["message"]


def test_history_calendar_and_unmark(client, fake):
    h = _headers(client)
    ids = _seed(client, h, fake)
    o = client.post(f"{W}/outfits", headers=h, json={"item_ids": [ids["cream"], ids["black"]]}).json()
    d1 = date.today() - timedelta(days=2)
    assert client.post(f"{W}/outfits/{o['id']}/mark-worn", headers=h, json={"worn_on": d1.isoformat(), "note": "Brunch"}).status_code == 200
    rng = client.get(f"{W}/history?from={d1 - timedelta(days=5)}&to={date.today()}", headers=h).json()
    assert len(rng) == 1 and rng[0]["note"] == "Brunch" and rng[0]["outfit"]["id"] == o["id"]
    assert client.get(f"{W}/history/{date.today()}", headers=h).status_code == 404
    assert client.delete(f"{W}/history/{d1}", headers=h).status_code == 204
    assert client.get(f"{W}/items/{ids['cream']}", headers=h).json()["wear_count"] == 0
    assert client.post(f"{W}/outfits/{o['id']}/mark-worn", headers=h, json={"worn_on": (date.today() + timedelta(days=30)).isoformat()}).status_code == 422


def test_deleting_item_keeps_diary_entries(client, fake):
    h = _headers(client)
    ids = _seed(client, h, fake)
    o = client.post(f"{W}/outfits", headers=h, json={"item_ids": [ids["cream"], ids["black"]]}).json()
    client.post(f"{W}/outfits/{o['id']}/mark-worn", headers=h, json={})
    client.delete(f"{W}/items/{ids['black']}", headers=h)
    entry = client.get(f"{W}/history/{date.today()}", headers=h).json()
    assert len(entry["outfit"]["items"]) == 1


def test_preferences_summary_and_scoring_config(client, fake):
    h = _headers(client)
    _seed(client, h, fake)
    put = client.put(f"{W}/preferences", headers=h, json={"favorite_styles": ["minimal"], "favorite_colors": ["Cream"], "avoided_colors": []})
    assert put.json()["favorite_colors"] == ["cream"]
    assert client.put(f"{W}/preferences", headers=h, json={"favorite_styles": ["nope"]}).status_code == 422
    s = client.get(f"{W}/summary", headers=h).json()
    assert s["item_count"] == 7 and s["by_category"]["bottom"] == 4
    cfg = client.get(f"{W}/scoring/config", headers=h).json()
    assert cfg["weights"]["color"] == pytest.approx(0.30) and cfg["repetition_points"] == 15


# ----------------------- person photos & wording fixes ---------------------- #

def test_legacy_person_photos_are_flagged_and_kept_out_of_ranking(client, fake, db_session):
    h = _headers(client)
    ids = _seed(client, h, fake)
    from app.models.wardrobe import WardrobeItem
    row = db_session.get(WardrobeItem, ids["cream"])
    row.ai_attributes = None  # saved by the first release, a whole-outfit photo stored as one "top"
    db_session.commit()
    fake.person_photo = True
    assert client.post(f"{W}/items/reanalyze", headers=h).json()["analysed"] == 1
    item = client.get(f"{W}/items/{ids['cream']}", headers=h).json()
    assert item["needs_review"] and "outfit-photo mode" in item["review_reason"]
    out = client.post(f"{W}/outfits/generate", headers=h, json={"limit": 20}).json()["outfits"]
    assert out and all(ids["cream"] not in [i["id"] for i in o["items"]] for o in out)
    # once she corrects it, it is a normal item again
    client.put(f"{W}/items/{ids['cream']}", headers=h, json={"pattern": "solid", "category": "top"})
    assert client.get(f"{W}/items/{ids['cream']}", headers=h).json()["needs_review"] is True  # unchanged values: still flagged
    client.put(f"{W}/items/{ids['cream']}", headers=h, json={"pattern": "striped"})
    assert client.get(f"{W}/items/{ids['cream']}", headers=h).json()["needs_review"] is False


def test_explanation_names_top_and_bottom_correctly_whatever_the_ids():
    bottom = _view(1, "bottom", "#19191c")  # lower id than the top on purpose
    top = _view(2, "top", "#f5ebd7")
    s = score_core([top, bottom], [], CTX, CFG, visual_raw=0.4)
    text = explain([bottom, top], s, CTX)
    assert "cream top" in text and "black bottom" in text and "black top" not in text


def test_user_tags_are_not_presented_as_model_confidence():
    a = _view(1, "top", "#f5ebd7")
    b = _view(2, "bottom", "#19191c")
    text = explain([a, b], score_core([a, b], [], CTX, CFG, visual_raw=0.4), CTX)
    assert "you tagged both that way" in text and "100%" not in text


def test_real_engine_disabled_by_config_degrades_gracefully(client, monkeypatch):
    """No fake: the production engine with AI switched off must fall back to manual review."""
    from app.core.config import settings

    set_engine(None)  # use the real FashionClipEngine
    pipeline.store._items.clear()
    monkeypatch.setattr(settings, "wardrobe_ai_enabled", False)
    monkeypatch.setattr(wardrobe_service, "_safe_weather", lambda user: None)
    try:
        h = _headers(client)
        st = client.get(f"{W}/ai/status", headers=h).json()
        assert st["available"] is False and "disabled" in st["reason"]
        a = _analyze(client, h, (25, 25, 28)).json()
        c = a["candidates"][0]
        assert a["ai_status"] == "unavailable" and c["ai_used"] is False and c["category"]["needs_review"]
        assert c["palette"][0]["name"] == "black"  # colours still come from the pixels
        assert _save(client, h, a, category="bottom").status_code == 201
        top = _save(client, h, _analyze(client, h, (240, 228, 205)).json(), category="top").json()
        r = client.post(f"{W}/outfits/generate", headers=h, json={}).json()
        assert top["ai_used"] is False and r["outfits"] and r["stats"]["visual_used"] is False
        assert "wasn't available" in r["outfits"][0]["explanation"]
    finally:
        set_engine(None)

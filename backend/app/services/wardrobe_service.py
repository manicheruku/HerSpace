"""Business logic for My Wardrobe: closet, AI analysis, ranking, daily pick and diary."""

from __future__ import annotations

import base64
import hashlib
import logging
import time
from datetime import date, datetime, timedelta, timezone

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.wardrobe import (
    WardrobeDailyPick,
    WardrobeItem,
    WardrobeOutfit,
    WardrobeOutfitHistory,
    WardrobeOutfitItem,
    WardrobePairScore,
    WardrobePreference,
)
from app.repositories.wardrobe import WardrobeRepository
from app.schemas.wardrobe import (
    AdjustmentOut,
    AiStatus,
    AnalysisResponse,
    AttrField,
    Candidate,
    DailyRecommendation,
    FactorOut,
    GenerateRequest,
    GenerateResponse,
    HistoryEntry,
    ItemCreateFields,
    ItemRead,
    ItemUpdate,
    OutfitRead,
    Preferences,
    RankingStatsOut,
    WardrobeSummary,
)
from app.wardrobe import analysis, attributes, pipeline, preview
from app.wardrobe.scoring import ranking
from app.wardrobe.scoring.config import ScoringConfig, default_config
from app.wardrobe.scoring.engine import score_core
from app.wardrobe.scoring.explain import attributes_used, explain, grade
from app.wardrobe.scoring.model import (
    CORE,
    Context,
    ItemView,
    ScoredOutfit,
    make_item_view,
    season_for,
    signature,
)
from app.wardrobe.scoring.visual import CachedVisualProvider, group_key
from app.wardrobe.vision import get_engine
from app.wardrobe.vision.types import VisionUnavailable
from app.wardrobe.vocab import STYLE_OCCASIONS

log = logging.getLogger(__name__)

CATEGORY_ORDER = {"outerwear": 0, "dress": 1, "top": 2, "bottom": 3, "shoes": 4, "accessory": 5}
FACTOR_LABELS = {
    "color": "Colour harmony",
    "visual": "Visual compatibility",
    "style": "Style compatibility",
    "pattern": "Pattern compatibility",
    "occasion": "Occasion compatibility",
}
MAX_RESCORE_PER_REQUEST = 12


class WardrobeError(Exception):
    """Base class; ``message`` is safe to show to the user."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(WardrobeError):
    pass


class InvalidInputError(WardrobeError):
    pass


class ExpiredError(WardrobeError):
    """The analysis session expired; the client should upload the photo again."""


# --------------------------------------------------------------------------- #
# Item read helpers
# --------------------------------------------------------------------------- #

def _item_read(row: WardrobeItem) -> ItemRead:
    ai = row.ai_attributes or {}
    gtype = next(iter(ai.get("garment_type", {})), None) if ai.get("ai_used") else None
    read = ItemRead.model_validate(row)
    read.ai_used = bool(ai.get("ai_used"))
    read.ai_model = row.analysis_model
    read.garment_type = gtype
    read.palette = ai.get("palette", [])
    read.review_reason = ai.get("review_reason") if row.needs_review else None
    return read


def list_items(db: Session, user: User, *, category=None, status=None, query=None) -> list[ItemRead]:
    rows = WardrobeRepository(db).list_items(user.id, category=category, status=status, query=query)
    return [_item_read(r) for r in rows]


def get_item(db: Session, user: User, item_id: int) -> ItemRead:
    row = WardrobeRepository(db).get_item(item_id, user.id)
    if row is None:
        raise NotFoundError("Item not found")
    return _item_read(row)


# --------------------------------------------------------------------------- #
# AI analysis
# --------------------------------------------------------------------------- #

def ai_status(warm: bool = False) -> AiStatus:
    engine = get_engine()
    if warm:
        import threading

        st = engine.status()
        if st["available"] and not st["loaded"] and not st["loading"]:
            threading.Thread(target=_safe_warm, args=(engine,), daemon=True).start()
    return AiStatus(**engine.status())


def _safe_warm(engine) -> None:
    try:
        engine.warm()
    except VisionUnavailable:
        pass


def _data_url(img, max_edge: int = 420) -> str:
    raw, mime = analysis.encode(img, max_edge)
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


def _attr(field_) -> AttrField:
    return AttrField(value=field_.value, confidence=field_.confidence, needs_review=field_.needs_review,
                     alternatives=field_.alternatives)


def _similar_to(db: Session, user: User, cand: pipeline.Candidate) -> list[dict]:
    """Saved items whose FashionCLIP embedding is nearly identical (likely duplicates)."""
    if cand.ai is None:
        return []
    rows = db.scalars(
        select(WardrobeItem).where(WardrobeItem.user_id == user.id, WardrobeItem.embedding.is_not(None))
    ).all()
    out = []
    for r in rows:
        emb = attributes.embedding_from_bytes(r.embedding)
        if emb is None:
            continue
        sim = float(np.dot(emb, cand.ai.embedding))
        if sim >= 0.92:
            out.append({"id": r.id, "name": r.name, "similarity": round(sim, 3)})
    return sorted(out, key=lambda d: d["similarity"], reverse=True)[:2]


def _candidate_out(db: Session, user: User, c: pipeline.Candidate) -> Candidate:
    s = c.suggestion
    return Candidate(
        key=c.key, source=c.source, label=c.label, preview_data_url=_data_url(c.image),
        has_cutout=c.has_cutout, name=s.name, category=_attr(s.category), garment_type=_attr(s.garment_type),
        pattern=_attr(s.pattern), styles=s.styles, occasions=s.occasions, seasons=s.seasons,
        palette=s.palette, needs_review=s.needs_review, warnings=c.warnings,
        seg_confidence=c.seg_confidence, ai_used=s.ai_used, model=s.model,
        similar_items=_similar_to(db, user, c),
    )


def _analysis_out(db: Session, user: User, session: pipeline.Session, *, with_original: bool) -> AnalysisResponse:
    suggested = None
    if session.mode == "item" and session.person_detected:
        suggested = "outfit"
    return AnalysisResponse(
        token=session.token, mode=session.mode, ai_status=session.ai_status,
        original_data_url=_data_url(session.original, 900) if with_original else None,
        candidates=[_candidate_out(db, user, c) for c in session.candidates.values()],
        notes=session.notes, person_detected=session.person_detected,
        scene={k: round(v, 3) for k, v in session.scene.items()}, timings=session.timings,
        suggested_mode=suggested,
    )


def analyse_upload(db: Session, user: User, data: bytes, mode: str, tidy_background: bool = True) -> AnalysisResponse:
    if mode not in ("item", "outfit"):
        raise InvalidInputError("Mode must be 'item' or 'outfit'.")
    try:
        session = pipeline.analyse_upload(data, user.id, mode, tidy_background)
    except analysis.InvalidImageError as exc:
        raise InvalidInputError(str(exc)) from None
    return _analysis_out(db, user, session, with_original=(mode == "outfit"))


def crop_candidate(db: Session, user: User, token: str, box: tuple[float, float, float, float]) -> AnalysisResponse:
    session = pipeline.store.get(token, user.id)
    if session is None:
        raise ExpiredError("That photo's analysis expired. Please upload it again.")
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise InvalidInputError("Invalid selection.")
    engine = pipeline._engine_or_none()
    try:
        cand = pipeline.crop_manual(session, box, engine)
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from None
    session.candidates[cand.key] = cand
    return _analysis_out(db, user, session, with_original=False)


def _build_item_row(user: User, cand: pipeline.Candidate, fields: ItemCreateFields) -> WardrobeItem:
    full, mime = analysis.encode(cand.image, analysis.FULL_EDGE)
    thumb, _ = analysis.encode(cand.image, analysis.THUMB_EDGE)
    ai_json = attributes.to_storage(cand.ai, cand.suggestion) or {}
    # Remember which attributes the user changed from what the model proposed.
    proposed = cand.suggestion
    if cand.ai is not None:
        if proposed.pattern.value and fields.pattern != proposed.pattern.value:
            ai_json["pattern_edited"] = True
        if proposed.category.value and fields.category != proposed.category.value:
            ai_json["category_edited"] = True
    styles = fields.styles
    occasions = fields.occasions or _occasions_from_styles(styles)
    return WardrobeItem(
        user_id=user.id,
        name=fields.name.strip(),
        category=fields.category,
        primary_color=fields.primary_color.strip().lower(),
        primary_hex=fields.primary_hex.lower(),
        secondary_color=(fields.secondary_color or "").strip().lower() or None,
        secondary_hex=fields.secondary_hex.lower() if fields.secondary_hex else None,
        pattern=fields.pattern,
        styles=styles,
        occasions=occasions if (fields.occasions or styles) else [],
        seasons=fields.seasons,
        notes=fields.notes,
        has_cutout=cand.has_cutout,
        image_data=full,
        thumb_data=thumb,
        image_mime=mime,
        embedding=attributes.embedding_to_bytes(cand.ai.embedding) if cand.ai is not None else None,
        ai_attributes=ai_json,
        analysis_model=cand.ai.model if cand.ai is not None else None,
        source=cand.source,
        needs_review=False,  # she has just reviewed it
    )


def create_item(
    db: Session, user: User, fields: ItemCreateFields, *, token: str | None, key: str | None,
    data: bytes | None, mode: str = "item",
) -> ItemRead:
    """Save a reviewed garment. Reuses the analysis session when it is still alive."""
    cand = None
    if token and key:
        session = pipeline.store.get(token, user.id)
        cand = session.candidates.get(key) if session else None
    if cand is None:
        if not data:
            raise ExpiredError("That photo's analysis expired. Please upload it again.")
        # Fallback: no session (expired / other worker). Analyse again from the file.
        try:
            session = pipeline.analyse_upload(data, user.id, "item", fields.tidy_background)
        except analysis.InvalidImageError as exc:
            raise InvalidInputError(str(exc)) from None
        cand = next(iter(session.candidates.values()))
    row = _build_item_row(user, cand, fields)
    repo = WardrobeRepository(db)
    repo.add(row)
    repo.commit()
    db.refresh(row)
    return _item_read(row)


def _occasions_from_styles(styles: list[str]) -> list[str]:
    seen: list[str] = []
    for s in styles:
        for occ in STYLE_OCCASIONS.get(s, ()):
            if occ not in seen:
                seen.append(occ)
    return seen


SCORING_FIELDS = {"category", "primary_color", "primary_hex", "secondary_color", "secondary_hex",
                  "pattern", "styles", "occasions", "seasons"}


def update_item(db: Session, user: User, item_id: int, data: ItemUpdate) -> ItemRead:
    repo = WardrobeRepository(db)
    row = repo.get_item(item_id, user.id)
    if row is None:
        raise NotFoundError("Item not found")
    changes = data.model_dump(exclude_unset=True)
    for key in ("name", "category", "primary_color", "primary_hex", "pattern", "status"):
        if key in changes and changes[key] is None:
            raise InvalidInputError(f"{key.replace('_', ' ').capitalize()} can't be empty")
    scoring_changed = False
    ai = dict(row.ai_attributes or {})
    for key, value in changes.items():
        if key in ("primary_color", "secondary_color") and isinstance(value, str):
            value = value.strip().lower() or None
        if key in ("primary_hex", "secondary_hex") and isinstance(value, str):
            value = value.lower()
        if key in SCORING_FIELDS and getattr(row, key) != value:
            scoring_changed = True
            if key == "pattern":
                ai["pattern_edited"] = True
            if key == "category":
                ai["category_edited"] = True
        setattr(row, key, value)
    if "secondary_color" in changes and not changes["secondary_color"]:
        row.secondary_color = None
        row.secondary_hex = None
    if scoring_changed:
        row.revision = (row.revision or 1) + 1  # invalidates cached visual scores
        row.needs_review = False
        if ai:
            row.ai_attributes = ai
    repo.commit()
    db.refresh(row)
    return _item_read(row)


def delete_item(db: Session, user: User, item_id: int) -> None:
    repo = WardrobeRepository(db)
    row = repo.get_item(item_id, user.id)
    if row is None:
        raise NotFoundError("Item not found")
    for outfit in repo.outfits_containing(item_id, user.id):
        if repo.history_for_outfit(outfit.id, user.id):
            # Keep her diary: the outfit stays (minus this piece) under a retired signature.
            outfit.items = [oi for oi in outfit.items if oi.item_id != item_id]
            outfit.signature = f"retired-{outfit.id}"
            outfit.core_signature = f"retired-{outfit.id}"
            outfit.is_favorite = False
            outfit.result = None
            outfit.score = None
        else:
            repo.delete_picks_for_outfits([outfit.id])
            repo.delete_obj(outfit)
    repo.delete_obj(row)
    repo.commit()


def get_item_image(db: Session, user: User, item_id: int, size: str) -> tuple[bytes, str]:
    row = WardrobeRepository(db).get_item(item_id, user.id, with_images=True)
    if row is None:
        raise NotFoundError("Item not found")
    return (row.thumb_data if size == "thumb" else row.image_data), row.image_mime


def reanalyze_items(db: Session, user: User, item_ids: list[int] | None = None) -> dict:
    """Run the vision model over saved items that were added before AI analysis existed.

    Fills in the stored embedding and probability distributions. It never overwrites
    anything she entered herself (category, colours, tags, name).
    """
    engine = get_engine()
    try:
        engine.warm()
    except VisionUnavailable as exc:
        raise InvalidInputError(str(exc)) from None
    repo = WardrobeRepository(db)
    rows = repo.list_items(user.id)
    if item_ids:
        rows = [r for r in rows if r.id in set(item_ids)]
    todo = [r for r in rows if not (r.ai_attributes or {}).get("ai_used")]
    done = 0
    for r in todo:
        full = repo.get_item(r.id, user.id, with_images=True)
        img = analysis.decode(full.image_data)
        ai = engine.analyse_garment(img)
        palette = attributes.palette_from_clusters(analysis.dominant_colors(img))
        sug = attributes.suggest(ai, palette)
        stored = attributes.to_storage(ai, sug) or {}
        stored["category_edited"] = True  # her category is authoritative
        stored["pattern_edited"] = True
        if ai.scene.probs.get("person", 0) > 0.8:
            seg = engine.segment_person(img)
            if seg.face_found and any(g.category in ("top", "bottom", "dress") for g in seg.garments):
                stored["person_photo"] = True
                stored["review_reason"] = ("This photo shows a person wearing an outfit, not a single garment. "
                                           "Re-add it in outfit-photo mode so the top and bottom are saved separately.")
                full.needs_review = True
        full.ai_attributes = stored
        full.embedding = attributes.embedding_to_bytes(ai.embedding)
        full.analysis_model = ai.model
        full.revision = (full.revision or 1) + 1
        done += 1
    repo.commit()
    return {"analysed": done, "already_analysed": len(rows) - len(todo)}


# --------------------------------------------------------------------------- #
# Context, views, visual provider
# --------------------------------------------------------------------------- #

def _safe_weather(user: User) -> dict | None:
    """Optional, free (Open-Meteo). Any failure simply means 'no weather'."""
    try:
        from app.services import weather_service

        w = weather_service.get_weather(user.city)
        return {"temp_c": w.temp_c, "condition": w.condition, "icon": w.icon, "city": w.city}
    except Exception:  # noqa: BLE001 - weather must never break outfit suggestions
        return None


def _core_sig(outfit: WardrobeOutfit) -> str:
    return outfit.core_signature or outfit.signature


def _build_context(
    db: Session, user: User, today: date, *, occasion=None, excluded=None, weather: dict | None = None
) -> Context:
    repo = WardrobeRepository(db)
    temp = weather["temp_c"] if weather else None
    raining = bool(weather and any(w in weather["condition"].lower() for w in ("rain", "drizzle", "thunder")))
    prefs = repo.get_preferences(user.id)
    ctx = Context(
        today=today, season=season_for(today, temp), temp_c=temp, raining=raining, occasion=occasion,
        excluded_item_ids=set(excluded or []),
        pref_styles=set(prefs.favorite_styles) if prefs else set(),
        fav_colors=set(prefs.favorite_colors) if prefs else set(),
        avoided_colors=set(prefs.avoided_colors) if prefs else set(),
    )
    since = today - timedelta(days=30)
    rows = db.execute(
        select(WardrobeOutfit.core_signature, WardrobeOutfit.signature, func.max(WardrobeOutfitHistory.worn_on))
        .join(WardrobeOutfitHistory, WardrobeOutfitHistory.outfit_id == WardrobeOutfit.id)
        .where(WardrobeOutfitHistory.user_id == user.id, WardrobeOutfitHistory.worn_on >= since)
        .group_by(WardrobeOutfit.core_signature, WardrobeOutfit.signature)
    ).all()
    ctx.worn_signatures = {(cs or sig): d for cs, sig, d in rows}
    favs = db.execute(
        select(WardrobeOutfit.core_signature, WardrobeOutfit.signature).where(
            WardrobeOutfit.user_id == user.id, WardrobeOutfit.is_favorite.is_(True)
        )
    ).all()
    ctx.favorite_signatures = {(cs or sig) for cs, sig in favs}
    return ctx


def _available_rows(db: Session, user: User) -> list[WardrobeItem]:
    """Wearable items. A person photo awaiting review is skipped: it isn't one garment."""
    rows = WardrobeRepository(db).list_items(user.id, status="available")
    return [r for r in rows if not (r.needs_review and (r.ai_attributes or {}).get("person_photo"))]


def _views(rows: list[WardrobeItem]) -> list[ItemView]:
    return [make_item_view(r) for r in rows]


def _provider(db: Session, user: User) -> CachedVisualProvider | None:
    engine = get_engine()
    st = engine.status()
    if not st["available"]:
        return None
    repo = WardrobeRepository(db)

    def load_cached(keys: list[str]) -> dict[str, float]:
        if not keys:
            return {}
        rows = db.scalars(
            select(WardrobePairScore).where(WardrobePairScore.user_id == user.id, WardrobePairScore.group_key.in_(keys),
                                            WardrobePairScore.model == st["models"]["vision"])
        ).all()
        return {r.group_key: r.coordination for r in rows}

    def save(fresh: dict[str, float]) -> None:
        for k, v in fresh.items():
            db.add(WardrobePairScore(user_id=user.id, group_key=k, coordination=v, model=st["models"]["vision"]))
        try:
            db.commit()
        except Exception:  # noqa: BLE001 - a concurrent request cached the same pair; harmless
            db.rollback()

    def load_images(ids: list[int]):
        out = {}
        for r in repo.get_items(ids, user.id, with_images=True):
            out[r.id] = (r.category, analysis.decode(r.image_data))
        return out

    return CachedVisualProvider(engine, st["models"]["vision"], load_cached, save, load_images)


# --------------------------------------------------------------------------- #
# Ranking → persisted outfits
# --------------------------------------------------------------------------- #

def _jitter(*parts: object) -> float:
    digest = hashlib.sha1("|".join(str(p) for p in parts).encode()).digest()
    return digest[0] / 255.0


def _factor_note(f) -> str:
    d = f.detail
    if not f.available:
        return d.get("reason", "not available")
    if f.name == "color":
        if d.get("single_piece"):
            return f"{d.get('a_color')} palette"
        return f"{d['a_color']} + {d['b_color']} ({d['relation']})"
    if f.name == "visual":
        return f"model coordination {round(d['raw'] * 100)}%"
    if f.name == "style":
        return f"{d['a_style']} {round(d['a_conf'] * 100)}% / {d['b_style']} {round(d['b_conf'] * 100)}%"
    if f.name == "pattern":
        return "single piece" if d.get("single_piece") else f"{d['a_pattern']} + {d['b_pattern']}"
    if f.name == "occasion":
        return f"for {d['requested']}" if "requested" in d else f"overlap on {d.get('shared', '—')}"
    return ""


def _result_json(scored: ScoredOutfit, views: dict[int, ItemView], ctx: Context, visual_model: str | None) -> dict:
    items = [views[i] for i in scored.item_ids if i in views]
    factors = []
    for f in scored.factors:
        factors.append({
            "name": f.name, "label": FACTOR_LABELS[f.name], "available": f.available,
            "value": round(f.value, 3) if f.value is not None else None,
            "weight": round(scored.weights.get(f.name, 0.0), 3),
            "points": scored.contributions.get(f.name),
            "note": _factor_note(f),
        })
    return {
        "score": scored.score, "grade": grade(scored.score), "base_score": scored.base_score,
        "factors": factors,
        "adjustments": [{"name": a.name, "points": a.points, "reason": a.reason} for a in scored.adjustments],
        "explanation": explain(items, scored, ctx),
        "attributes": attributes_used(items),
        "core_ids": list(scored.core_ids), "extras": list(scored.extras),
        "scored_on": ctx.today.isoformat(), "visual_model": visual_model,
        "revisions": {str(i.id): i.revision for i in items},
    }


def _persist(repo: WardrobeRepository, user: User, scored: ScoredOutfit, result: dict, occasion: str | None) -> WardrobeOutfit:
    outfit = repo.outfit_by_signature(user.id, scored.signature)
    if outfit is None:
        outfit = WardrobeOutfit(user_id=user.id, signature=scored.signature, occasion=occasion)
        outfit.items = [WardrobeOutfitItem(item_id=i) for i in scored.item_ids]
        repo.add(outfit)
    outfit.core_signature = signature(scored.core_ids)
    outfit.score = scored.score
    outfit.result = result
    repo.db.flush()
    return outfit


def _stats_out(views: list[ItemView], rs: ranking.RankingStats, provider, elapsed_ms: int, cfg: ScoringConfig) -> RankingStatsOut:
    count = lambda c: sum(1 for v in views if v.category == c)  # noqa: E731
    return RankingStatsOut(
        tops=count("top"), bottoms=count("bottom"), dresses=count("dress"),
        considered=rs.considered, shortlisted=rs.shortlisted, visual_used=rs.visual_used,
        visual_cached=provider.from_cache if provider else 0,
        visual_computed=provider.computed if provider else 0,
        elapsed_ms=elapsed_ms, weights={k: round(v, 3) for k, v in cfg.normalised().items()},
    )


def _rank(db: Session, user: User, ctx: Context, *, limit: int):
    rows = _available_rows(db, user)
    views = _views(rows)
    cfg = default_config()
    provider = _provider(db, user)
    t0 = time.time()
    ranked, rs = ranking.generate(views, ctx, cfg, provider, limit=limit)
    stats = _stats_out(views, rs, provider, int((time.time() - t0) * 1000), cfg)
    return ranked, {v.id: v for v in views}, provider, stats, views


# --------------------------------------------------------------------------- #
# Reading outfits
# --------------------------------------------------------------------------- #

def _to_reads(db: Session, user: User, outfits: list[WardrobeOutfit], ctx: Context | None = None) -> list[OutfitRead]:
    repo = WardrobeRepository(db)
    ids = sorted({oi.item_id for o in outfits for oi in o.items})
    rows = {r.id: r for r in repo.get_items(ids, user.id)}
    hist: dict[int, tuple[int, date | None]] = {}
    if outfits:
        for h in db.execute(
            select(WardrobeOutfitHistory.outfit_id, func.count(), func.max(WardrobeOutfitHistory.worn_on))
            .where(WardrobeOutfitHistory.user_id == user.id, WardrobeOutfitHistory.outfit_id.in_([o.id for o in outfits]))
            .group_by(WardrobeOutfitHistory.outfit_id)
        ).all():
            hist[h[0]] = (int(h[1]), h[2])

    rescored = 0
    reads: list[OutfitRead] = []
    for o in outfits:
        item_rows = sorted((rows[oi.item_id] for oi in o.items if oi.item_id in rows),
                           key=lambda r: CATEGORY_ORDER.get(r.category, 9))
        result = o.result
        if result is not None:
            stale = any(str(r.id) in result.get("revisions", {}) and result["revisions"][str(r.id)] != r.revision
                        for r in item_rows)
            if stale:
                result = None
        if result is None and ctx is not None and rescored < MAX_RESCORE_PER_REQUEST and item_rows:
            result = _rescore(db, user, o, item_rows, ctx)
            rescored += 1
        worn = hist.get(o.id, (0, None))
        r = result or {}
        reads.append(OutfitRead(
            id=o.id, items=[_item_read(x) for x in item_rows], occasion=o.occasion, is_favorite=o.is_favorite,
            score=r.get("score"), grade=r.get("grade"), base_score=r.get("base_score"),
            factors=[FactorOut(**f) for f in r.get("factors", [])],
            adjustments=[AdjustmentOut(**a) for a in r.get("adjustments", [])],
            attributes=r.get("attributes", []), explanation=r.get("explanation"),
            scored_on=date.fromisoformat(r["scored_on"]) if r.get("scored_on") else None,
            core_ids=r.get("core_ids", []), times_worn=worn[0], last_worn_on=worn[1], created_at=o.created_at,
        ))
    return reads


def _rescore(db: Session, user: User, outfit: WardrobeOutfit, item_rows: list[WardrobeItem], ctx: Context) -> dict | None:
    """Score a saved outfit with the current engine (uses/fills the visual cache)."""
    views = {r.id: make_item_view(r) for r in item_rows}
    core = [views[r.id] for r in item_rows if r.category in CORE]
    extras = [views[r.id] for r in item_rows if r.category not in CORE]
    if not core or (len(core) == 1 and core[0].category != "dress") or len(core) > 2:
        return None
    provider = _provider(db, user)
    raw = provider.scores([tuple(core)])[0] if provider else None
    scored = score_core(core, extras, ctx, default_config(), visual_raw=raw, visual_model=provider.model if provider else None)
    result = _result_json(scored, views, ctx, provider.model if provider else None)
    outfit.core_signature = signature(scored.core_ids)
    outfit.score = scored.score
    outfit.result = result
    db.commit()
    return result


def _read_one(db: Session, user: User, outfit: WardrobeOutfit, today: date) -> OutfitRead:
    return _to_reads(db, user, [outfit], _build_context(db, user, today))[0]


def generate_outfits(db: Session, user: User, req: GenerateRequest, today: date) -> GenerateResponse:
    repo = WardrobeRepository(db)
    views = _views(_available_rows(db, user))
    gaps = ranking.wardrobe_gaps(views)
    if gaps:
        return GenerateResponse(outfits=[], message=gaps[0])

    ctx = _build_context(db, user, today, occasion=req.occasion, excluded=req.exclude_item_ids, weather=_safe_weather(user))
    want = max(req.limit * 3, 12) if req.seed else req.limit
    ranked, vmap, provider, stats, _ = _rank(db, user, ctx, limit=want)
    if req.seed:
        ranked.sort(key=lambda s: s.score + 3.0 * _jitter(req.seed, s.signature), reverse=True)
        ranked = ranked[: req.limit]
    if not ranked:
        why = "None of your pieces pair up well enough yet."
        if req.occasion:
            why = f"I couldn't find a good {req.occasion} look in your closet yet."
        return GenerateResponse(outfits=[], message=why, stats=stats)

    repo.prune_stale_outfits(user.id)
    persisted = [(_persist(repo, user, s, _result_json(s, vmap, ctx, provider.model if provider else None), req.occasion), s) for s in ranked]
    repo.commit()
    reads = _to_reads(db, user, [o for o, _ in persisted])
    return GenerateResponse(outfits=reads, stats=stats)


def save_outfit(db: Session, user: User, item_ids: list[int], occasion: str | None) -> OutfitRead:
    repo = WardrobeRepository(db)
    unique = sorted(set(item_ids))
    rows = repo.get_items(unique, user.id)
    if len(rows) != len(unique):
        raise InvalidInputError("Some of those pieces aren't in your closet.")
    cats = [r.category for r in rows]
    if "dress" not in cats and not ("top" in cats and "bottom" in cats):
        raise InvalidInputError("An outfit needs a dress, or a top and a bottom.")
    if "dress" in cats and ("top" in cats or "bottom" in cats):
        raise InvalidInputError("Pick either a dress or a top with a bottom, not both.")
    if any(cats.count(c) > 1 for c in ("top", "bottom", "dress", "shoes", "outerwear")):
        raise InvalidInputError("Only one piece per category (accessories excepted).")
    sig = signature(unique)
    outfit = repo.outfit_by_signature(user.id, sig)
    if outfit is None:
        outfit = WardrobeOutfit(user_id=user.id, signature=sig, occasion=occasion)
        outfit.items = [WardrobeOutfitItem(item_id=i) for i in unique]
        repo.add(outfit)
    outfit.core_signature = signature(r.id for r in rows if r.category in CORE)
    repo.commit()
    return _read_one(db, user, outfit, date.today())


def get_outfit(db: Session, user: User, outfit_id: int, today: date) -> OutfitRead:
    outfit = WardrobeRepository(db).get_outfit(outfit_id, user.id)
    if outfit is None:
        raise NotFoundError("Outfit not found")
    return _read_one(db, user, outfit, today)


def list_outfits(db: Session, user: User, *, favorites_only: bool, limit: int, today: date) -> list[OutfitRead]:
    outfits = WardrobeRepository(db).list_outfits(user.id, favorites_only=favorites_only, limit=limit)
    return _to_reads(db, user, outfits, _build_context(db, user, today))


def set_favorite(db: Session, user: User, outfit_id: int, favorite: bool) -> OutfitRead:
    repo = WardrobeRepository(db)
    outfit = repo.get_outfit(outfit_id, user.id)
    if outfit is None:
        raise NotFoundError("Outfit not found")
    outfit.is_favorite = favorite
    outfit.favorited_at = datetime.now(timezone.utc) if favorite else None
    repo.commit()
    return _read_one(db, user, outfit, date.today())


def get_preview_pieces(db: Session, user: User, item_ids: list[int]) -> list[preview.Piece]:
    rows = WardrobeRepository(db).get_items(item_ids, user.id, with_images=True)
    if len(rows) != len(set(item_ids)):
        raise NotFoundError("Item not found")
    rows.sort(key=lambda r: CATEGORY_ORDER.get(r.category, 9))
    return [preview.Piece(r.category, r.image_data, r.has_cutout) for r in rows]


def outfit_item_ids(db: Session, user: User, outfit_id: int) -> list[int]:
    outfit = WardrobeRepository(db).get_outfit(outfit_id, user.id)
    if outfit is None:
        raise NotFoundError("Outfit not found")
    return [oi.item_id for oi in outfit.items]


def scoring_config() -> dict:
    return default_config().describe()


# --------------------------------------------------------------------------- #
# Diary
# --------------------------------------------------------------------------- #

def mark_worn(db: Session, user: User, outfit_id: int, worn_on: date, note: str | None) -> HistoryEntry:
    repo = WardrobeRepository(db)
    outfit = repo.get_outfit(outfit_id, user.id)
    if outfit is None:
        raise NotFoundError("Outfit not found")
    if worn_on > date.today() + timedelta(days=1):
        raise InvalidInputError("You can't log an outfit for a future date.")
    affected = {oi.item_id for oi in outfit.items}
    entry = repo.history_for_day(user.id, worn_on)
    if entry is not None:
        affected |= {oi.item_id for oi in repo.get_outfit(entry.outfit_id, user.id).items}
        entry.outfit_id = outfit.id
        entry.note = note
    else:
        entry = WardrobeOutfitHistory(user_id=user.id, outfit_id=outfit.id, worn_on=worn_on, note=note)
        repo.add(entry)
    repo.db.flush()
    repo.recompute_wear(sorted(affected), user.id)
    repo.commit()
    return _entry_read(db, user, entry, worn_on)


def unmark_worn(db: Session, user: User, day: date) -> None:
    repo = WardrobeRepository(db)
    entry = repo.history_for_day(user.id, day)
    if entry is None:
        raise NotFoundError("Nothing logged for that day")
    outfit = repo.get_outfit(entry.outfit_id, user.id)
    affected = [oi.item_id for oi in outfit.items] if outfit else []
    repo.delete_obj(entry)
    repo.db.flush()
    repo.recompute_wear(affected, user.id)
    repo.commit()


def _entry_read(db: Session, user: User, entry: WardrobeOutfitHistory, today: date) -> HistoryEntry:
    outfit = WardrobeRepository(db).get_outfit(entry.outfit_id, user.id)
    return HistoryEntry(id=entry.id, worn_on=entry.worn_on, note=entry.note, outfit=_to_reads(db, user, [outfit])[0])


def history(db: Session, user: User, start: date, end: date) -> list[HistoryEntry]:
    repo = WardrobeRepository(db)
    entries = repo.history_range(user.id, start, end)
    outfits = {o.id: o for o in repo.get_outfits([e.outfit_id for e in entries], user.id)}
    reads = {r.id: r for r in _to_reads(db, user, list(outfits.values()))}
    return [HistoryEntry(id=e.id, worn_on=e.worn_on, note=e.note, outfit=reads[e.outfit_id])
            for e in entries if e.outfit_id in reads]


def history_day(db: Session, user: User, day: date) -> HistoryEntry:
    entry = WardrobeRepository(db).history_for_day(user.id, day)
    if entry is None:
        raise NotFoundError("Nothing logged for that day")
    return _entry_read(db, user, entry, day)


# --------------------------------------------------------------------------- #
# Daily recommendation
# --------------------------------------------------------------------------- #

def _day_bias(vmap: dict[int, ItemView], scored: ScoredOutfit, day: date) -> float:
    """Tiny nudge: weekends favour casual/date/party, weekdays favour office."""
    weekend = day.weekday() >= 5
    wanted = {"casual", "date", "party", "travel"} if weekend else {"office"}
    best = 0.0
    for i in scored.core_ids:
        v = vmap.get(i)
        if v and v.occasion_probs:
            best += sum(p for o, p in v.occasion_probs.items() if o in wanted)
    return 2.0 * best / max(1, len(scored.core_ids))


def daily_recommendation(db: Session, user: User, day: date, *, regenerate: bool = False) -> DailyRecommendation:
    repo = WardrobeRepository(db)
    worn = repo.history_for_day(user.id, day)
    pick = repo.get_pick(user.id, day)

    if worn is not None:
        outfit = repo.get_outfit(worn.outfit_id, user.id)
        read = _read_one(db, user, outfit, day) if outfit else None
        return DailyRecommendation(date=day, outfit=read, already_worn=True,
                                   skipped_count=len(pick.skipped_outfit_ids) if pick else 0)

    rows = _available_rows(db, user)
    views = _views(rows)
    gaps = ranking.wardrobe_gaps(views)
    if gaps:
        return DailyRecommendation(date=day, outfit=None, already_worn=False, message=gaps[0])

    weather = _safe_weather(user)
    if pick is not None and pick.outfit_id and not regenerate:
        outfit = repo.get_outfit(pick.outfit_id, user.id)
        ids = {oi.item_id for oi in outfit.items} if outfit else set()
        if outfit is not None and ids <= {v.id for v in views}:
            ctx = _build_context(db, user, day, weather=weather)
            read = _to_reads(db, user, [outfit], ctx)[0]
            return DailyRecommendation(date=day, outfit=read, already_worn=False, weather=weather,
                                       skipped_count=len(pick.skipped_outfit_ids))

    if pick is None:
        pick = WardrobeDailyPick(user_id=user.id, pick_date=day, skipped_outfit_ids=[])
        repo.add(pick)
    skipped = list(pick.skipped_outfit_ids or [])
    if regenerate and pick.outfit_id:
        skipped.append(pick.outfit_id)

    ctx = _build_context(db, user, day, weather=weather)
    blocked: set[str] = set()
    yesterday = repo.history_for_day(user.id, day - timedelta(days=1))
    for oid in ([yesterday.outfit_id] if yesterday else []) + skipped:
        o = repo.get_outfit(oid, user.id)
        if o:
            blocked.add(_core_sig(o))
    ctx.blocked_signatures = blocked

    ranked, vmap, provider, stats, _ = _rank(db, user, ctx, limit=8)
    if not ranked and blocked:
        ctx.blocked_signatures = set()
        skipped = []
        ranked, vmap, provider, stats, _ = _rank(db, user, ctx, limit=8)
    if not ranked:
        pick.outfit_id = None
        repo.commit()
        return DailyRecommendation(date=day, outfit=None, already_worn=False, weather=weather, stats=stats,
                                   message="Nothing in your closet pairs well enough yet. Try adding another piece.")

    best = max(ranked[:5], key=lambda s: s.score + _day_bias(vmap, s, day) + 1.5 * _jitter(user.id, day, s.signature))
    outfit = _persist(repo, user, best, _result_json(best, vmap, ctx, provider.model if provider else None), None)
    pick.outfit_id = outfit.id
    pick.skipped_outfit_ids = skipped
    repo.commit()
    read = _to_reads(db, user, [outfit])[0]
    return DailyRecommendation(date=day, outfit=read, already_worn=False, weather=weather,
                               skipped_count=len(skipped), runners_up=max(0, len(ranked) - 1), stats=stats)


# --------------------------------------------------------------------------- #
# Preferences & summary
# --------------------------------------------------------------------------- #

def get_preferences(db: Session, user: User) -> Preferences:
    p = WardrobeRepository(db).get_preferences(user.id)
    if p is None:
        return Preferences()
    return Preferences(favorite_styles=p.favorite_styles, favorite_colors=p.favorite_colors, avoided_colors=p.avoided_colors)


def set_preferences(db: Session, user: User, data: Preferences) -> Preferences:
    repo = WardrobeRepository(db)
    p = repo.get_preferences(user.id)
    if p is None:
        p = WardrobePreference(user_id=user.id)
        repo.add(p)
    p.favorite_styles = data.favorite_styles
    p.favorite_colors = data.favorite_colors
    p.avoided_colors = data.avoided_colors
    repo.commit()
    return data


def summary(db: Session, user: User, today: date) -> WardrobeSummary:
    repo = WardrobeRepository(db)
    counts = dict(db.execute(
        select(WardrobeItem.category, func.count(WardrobeItem.id))
        .where(WardrobeItem.user_id == user.id).group_by(WardrobeItem.category)
    ).all())
    last = db.scalar(select(func.max(WardrobeItem.created_at)).where(WardrobeItem.user_id == user.id))
    total, favs = repo.outfit_count(user.id)
    return WardrobeSummary(
        item_count=sum(counts.values()), outfit_count=total, favorite_count=favs,
        worn_today=repo.history_for_day(user.id, today) is not None,
        by_category={k: int(v) for k, v in counts.items()}, last_added=last,
    )

"""My Wardrobe: closet, outfit generation, previews, daily pick and diary."""

from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import ValidationError
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.wardrobe import (
    DailyRecommendation,
    FavoriteRequest,
    GenerateRequest,
    GenerateResponse,
    HistoryEntry,
    AiStatus,
    AnalysisResponse,
    CropRequest,
    ItemCreateFields,
    ItemRead,
    ItemUpdate,
    MarkWornRequest,
    OutfitCreate,
    OutfitRead,
    Preferences,
    WardrobeSummary,
)
from app.services import wardrobe_service as svc
from app.services.wardrobe_service import NotFoundError
from app.wardrobe import color as colorlib
from app.wardrobe import preview
from app.wardrobe.analysis import MAX_UPLOAD_BYTES

router = APIRouter(prefix="/wardrobe")

PRIVATE_CACHE = {"Cache-Control": "private, max-age=3600"}


def _handle(exc: svc.WardrobeError) -> HTTPException:
    if isinstance(exc, NotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, svc.ExpiredError):
        code = status.HTTP_410_GONE
    else:
        code = status.HTTP_422_UNPROCESSABLE_ENTITY
    return HTTPException(status_code=code, detail=exc.message)


async def _read_upload(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Image is too large (max 8 MB).")
    return data


def _split(value: str | None) -> list[str]:
    return [p.strip() for p in (value or "").split(",") if p.strip()]


# ------------------------------- items -------------------------------------- #

@router.get("/items", response_model=list[ItemRead], summary="List closet items")
def list_items(
    category: str | None = Query(None),
    item_status: str | None = Query(None, alias="status"),
    q: str | None = Query(None, max_length=60),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return svc.list_items(db, user, category=category, status=item_status, query=q)


@router.get("/ai/status", response_model=AiStatus, summary="Is the local vision model available / loaded?")
def ai_status(warm: bool = Query(False), user: User = Depends(get_current_user)):
    return svc.ai_status(warm)


@router.get("/scoring/config", summary="The factor weights and adjustments used for scoring")
def scoring_config(user: User = Depends(get_current_user)):
    return svc.scoring_config()


@router.post("/items/analyze", response_model=AnalysisResponse, summary="Analyse a photo with the vision model (nothing saved)")
async def analyze_item(
    file: UploadFile = File(...),
    mode: str = Form("item"),
    tidy_background: bool = Form(True),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = await _read_upload(file)
    try:
        return await run_in_threadpool(svc.analyse_upload, db, user, data, mode, tidy_background)
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.post("/items/analyze/{token}/crop", response_model=AnalysisResponse, summary="Analyse a manually selected region")
async def crop_item(token: str, payload: CropRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return await run_in_threadpool(svc.crop_candidate, db, user, token, payload.box)
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.post("/items/reanalyze", summary="Run the vision model over items saved before AI analysis existed")
async def reanalyze(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return await run_in_threadpool(svc.reanalyze_items, db, user, None)
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.post("/items", response_model=ItemRead, status_code=status.HTTP_201_CREATED, summary="Save a reviewed garment")
async def create_item(
    file: UploadFile | None = File(None),
    token: str | None = Form(None),
    candidate_key: str | None = Form(None),
    name: str = Form(...),
    category: str = Form(...),
    primary_color: str = Form(...),
    primary_hex: str = Form(...),
    secondary_color: str | None = Form(None),
    secondary_hex: str | None = Form(None),
    pattern: str = Form("solid"),
    styles: str | None = Form(None),
    occasions: str | None = Form(None),
    seasons: str | None = Form(None),
    notes: str | None = Form(None),
    tidy_background: bool = Form(True),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        fields = ItemCreateFields(
            name=name, category=category, primary_color=primary_color, primary_hex=primary_hex,
            secondary_color=secondary_color or None, secondary_hex=secondary_hex or None,
            pattern=pattern, styles=_split(styles), occasions=_split(occasions), seasons=_split(seasons),
            notes=notes or None, tidy_background=tidy_background,
        )
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.errors(include_url=False, include_context=False, include_input=False))
    data = await _read_upload(file) if file is not None else None
    try:
        return await run_in_threadpool(svc.create_item, db, user, fields, token=token, key=candidate_key, data=data)
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.get("/items/{item_id}", response_model=ItemRead, summary="Get an item")
def get_item(item_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return svc.get_item(db, user, item_id)
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.put("/items/{item_id}", response_model=ItemRead, summary="Edit an item")
def update_item(item_id: int, payload: ItemUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return svc.update_item(db, user, item_id, payload)
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove an item")
def delete_item(item_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        svc.delete_item(db, user, item_id)
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.get("/items/{item_id}/image", summary="Item photo (owner only)")
def item_image(
    item_id: int,
    size: str = Query("thumb", pattern="^(thumb|full)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        data, mime = svc.get_item_image(db, user, item_id, size)
    except svc.WardrobeError as exc:
        raise _handle(exc)
    return Response(content=data, media_type=mime, headers=PRIVATE_CACHE)


# ------------------------------- outfits ------------------------------------ #

@router.get("/outfits", response_model=list[OutfitRead], summary="Saved and generated outfits")
def list_outfits(
    favorites: bool = Query(False),
    limit: int = Query(60, ge=1, le=200),
    on: date | None = Query(None, description="The client's local date"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return svc.list_outfits(db, user, favorites_only=favorites, limit=limit, today=on or date.today())


@router.post("/outfits", response_model=OutfitRead, status_code=status.HTTP_201_CREATED, summary="Save a hand-picked combination")
def create_outfit(payload: OutfitCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return svc.save_outfit(db, user, payload.item_ids, payload.occasion)
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.post("/outfits/generate", response_model=GenerateResponse, summary="Generate ranked outfits from the closet")
def generate_outfits(
    payload: GenerateRequest,
    on: date | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return svc.generate_outfits(db, user, payload, on or date.today())


@router.get("/outfits/{outfit_id}", response_model=OutfitRead, summary="Outfit details")
def get_outfit(outfit_id: int, on: date | None = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return svc.get_outfit(db, user, outfit_id, on or date.today())
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.post("/outfits/{outfit_id}/favorite", response_model=OutfitRead, summary="Favourite / unfavourite")
def favorite_outfit(outfit_id: int, payload: FavoriteRequest | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return svc.set_favorite(db, user, outfit_id, payload.favorite if payload else True)
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.post("/outfits/{outfit_id}/mark-worn", response_model=HistoryEntry, summary="Log an outfit in the diary")
def mark_worn(outfit_id: int, payload: MarkWornRequest | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    payload = payload or MarkWornRequest()
    try:
        return svc.mark_worn(db, user, outfit_id, payload.worn_on or date.today(), payload.note)
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.get("/outfits/{outfit_id}/preview", summary="Editorial outfit board (JPEG)")
def outfit_preview(
    outfit_id: int,
    w: int = Query(800, ge=240, le=1000),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ids = svc.outfit_item_ids(db, user, outfit_id)
        pieces = svc.get_preview_pieces(db, user, ids)
    except svc.WardrobeError as exc:
        raise _handle(exc)
    if not pieces:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This outfit has no pieces left")
    return Response(content=preview.compose(pieces, width=w), media_type="image/jpeg", headers=PRIVATE_CACHE)


@router.get("/preview", summary="Board for any selection of items (JPEG)")
def selection_preview(
    item_ids: str = Query(..., description="Comma separated item ids"),
    w: int = Query(800, ge=240, le=1000),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ids = sorted({int(p) for p in item_ids.split(",") if p.strip()})
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "item_ids must be integers")
    if not 1 <= len(ids) <= 8:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Pick between 1 and 8 items")
    try:
        pieces = svc.get_preview_pieces(db, user, ids)
    except svc.WardrobeError as exc:
        raise _handle(exc)
    return Response(content=preview.compose(pieces, width=w), media_type="image/jpeg", headers=PRIVATE_CACHE)


# ------------------------------ daily pick ---------------------------------- #

@router.get("/daily-recommendation", response_model=DailyRecommendation, summary="Today's look")
def daily_recommendation(on: date | None = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.daily_recommendation(db, user, on or date.today())


@router.post("/daily-recommendation/regenerate", response_model=DailyRecommendation, summary="Try another look")
def regenerate_daily(on: date | None = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.daily_recommendation(db, user, on or date.today(), regenerate=True)


# -------------------------------- diary ------------------------------------- #

@router.get("/history", response_model=list[HistoryEntry], summary="Outfit diary in a date range")
def history(
    start: date = Query(..., alias="from"),
    end: date = Query(..., alias="to"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if end < start or (end - start).days > 400:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid date range")
    return svc.history(db, user, start, end)


@router.get("/history/{day}", response_model=HistoryEntry, summary="What was worn on a day")
def history_day(day: date, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return svc.history_day(db, user, day)
    except svc.WardrobeError as exc:
        raise _handle(exc)


@router.delete("/history/{day}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove a diary entry")
def delete_history_day(day: date, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        svc.unmark_worn(db, user, day)
    except svc.WardrobeError as exc:
        raise _handle(exc)


# --------------------------- preferences & summary --------------------------- #

@router.get("/preferences", response_model=Preferences, summary="Style preferences")
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.get_preferences(db, user)


@router.put("/preferences", response_model=Preferences, summary="Update style preferences")
def put_preferences(payload: Preferences, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.set_preferences(db, user, payload)


@router.get("/color-name", summary="Friendly name for a hex colour")
def color_name(hex: str = Query(..., pattern="^#?[0-9a-fA-F]{6}$"), user: User = Depends(get_current_user)):
    value = "#" + hex.lstrip("#").lower()
    return {"hex": value, "name": colorlib.describe(value).name}


@router.get("/summary", response_model=WardrobeSummary, summary="Counts for cards")
def wardrobe_summary(on: date | None = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.summary(db, user, on or date.today())


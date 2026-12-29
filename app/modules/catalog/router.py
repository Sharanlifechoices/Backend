from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.rate_limit import rate_limit
from fastapi.concurrency import run_in_threadpool

from app.modules.auth.dependencies import CurrentUser, optional_user
from app.modules.catalog.recommend import recommend
from app.modules.catalog.types import is_deliverable
from app.modules.downloads.translations import TranslationStore, get_translations
from app.modules.orders.repo import OrdersRepo, get_orders_repo
from app.modules.catalog.repo import CatalogRepo, get_catalog_repo, public_view

router = APIRouter(tags=["catalog"])


def _with_languages(item: dict, translations: TranslationStore) -> dict:
    """The public view plus, for books and courses, the languages the file can be downloaded in."""
    view = public_view(item)
    if is_deliverable(item["type"]):
        view["languages"] = ["en", *translations.for_item(item["id"])]
    return view


@router.get("/catalog")
def list_catalog(repo: CatalogRepo = Depends(get_catalog_repo), translations: TranslationStore = Depends(get_translations)):
    return {"items": [_with_languages(i, translations) for i in repo.all_active()]}


@router.get("/catalog/{item_id}")
def get_item(item_id: str, repo: CatalogRepo = Depends(get_catalog_repo), translations: TranslationStore = Depends(get_translations)):
    item = repo.get(item_id)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Item not found")
    return _with_languages(item, translations)


class RecommendationRequest(BaseModel):
    item_ids: list[str] = Field(default_factory=list, max_length=50)


@router.post("/cart/recommendations", dependencies=[Depends(rate_limit("recommendations", 60, 60))])
async def recommendations(
    body: RecommendationRequest, repo: CatalogRepo = Depends(get_catalog_repo),
    user: CurrentUser | None = Depends(optional_user), orders: OrdersRepo = Depends(get_orders_repo),
):
    """Works for guests too (the client sends the ids in its cart). Logged-in users never get books they already own."""
    owned = await run_in_threadpool(orders.owned_item_ids, user.id) if user else []
    picks = recommend(body.item_ids, await run_in_threadpool(repo.all_active), owned_ids=owned)
    return {"recommendations": [{"item": public_view(p["item"]), "reason": p["reason"]} for p in picks]}

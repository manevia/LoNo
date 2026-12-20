"""Internal distribution deal register. No endpoint launches or proxies a feed."""
import re
from datetime import date
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..audit import audit
from ..db import db
from ..security import get_admin
from ..util import now_iso, today, uid

router = APIRouter(prefix="/admin/partnerships", tags=["media partnerships"])
MODES = ("external_link", "authorized_embed", "licensed_retransmission",
         "channel_carriage", "content_licensing", "co_production",
         "advertising", "app_distribution", "simulcast")
Mode = Literal["external_link", "authorized_embed", "licensed_retransmission",
               "channel_carriage", "content_licensing", "co_production",
               "advertising", "app_distribution", "simulcast"]
Stages = Literal["prospect", "negotiation", "review", "approved", "revoked"]
# Explicitly never equivalent to active transmission. Every record has one scope.
TRANSITIONS = {"prospect": {"negotiation", "revoked"},
               "negotiation": {"review", "revoked"},
               "review": {"negotiation", "approved", "revoked"},
               "approved": {"revoked"}, "revoked": set()}


class DealIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    partner: str = Field(min_length=2, max_length=150)
    title: str = Field(min_length=2, max_length=150)
    mode: Mode
    direction: Literal["incoming", "outgoing", "mutual"]
    asset_kind: Literal["station", "content", "external", "service"]
    asset_ref: str = Field(min_length=1, max_length=150)
    territories: list[str] = Field(default_factory=list, max_length=250)
    rights_start: date | None = None
    rights_end: date | None = None
    agreement_ref: str = Field(default="", max_length=200)
    rights_holder: str = Field(default="", max_length=150)
    official_url: str = Field(default="", max_length=500)
    delivery: Literal["none", "link", "embed", "HLS", "SRT", "RTMP", "satellite", "IPTV", "OTT", "file", "other"] = "none"
    technical_requirements: str = Field(default="", max_length=2000)
    commercial_terms: str = Field(default="", max_length=2000)
    notes: str = Field(default="", max_length=2000)
    rights_verified: bool = False
    technical_reviewed: bool = False
    commercial_reviewed: bool = False
    revision: int = Field(default=0, ge=0)

    @field_validator("territories")
    @classmethod
    def territories_codes(cls, values):
        codes = sorted(set(x.strip().upper() for x in values))
        if len(codes) > 250 or any(not re.fullmatch(r"[A-Z]{2}", x) for x in codes):
            raise ValueError("Use two-letter territory codes; no worldwide wildcard")
        return codes

    @field_validator("official_url")
    @classmethod
    def public_url(cls, value):
        if not value:
            return value
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username
                or parsed.password or parsed.query or parsed.fragment):
            raise ValueError("Use a public HTTPS information URL without credentials or tokens")
        return value


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    stage: Stages
    revision: int = Field(ge=0)
    reason: str = Field(min_length=3, max_length=500)


def fields(body):
    row = body.model_dump(mode="json", exclude={"revision"})
    if row["rights_start"] and row["rights_end"] and row["rights_end"] < row["rights_start"]:
        raise HTTPException(422, "Rights end must not precede start")
    if row["mode"] == "external_link" and row["delivery"] not in ("none", "link"):
        raise HTTPException(422, "External access must not be a retransmission")
    return row


async def blockers(row):
    missing = []
    for field, label in (("agreement_ref", "Written agreement or permission reference"),
                         ("rights_holder", "Rights holder"), ("territories", "Territories"),
                         ("rights_start", "Rights start date"), ("rights_end", "Rights end date"),
                         ("rights_verified", "Rights verification"),
                         ("technical_reviewed", "Technical review"),
                         ("commercial_reviewed", "Commercial review")):
        if not row.get(field):
            missing.append(label)
    if row.get("rights_end") and row["rights_end"] < today():
        missing.append("Rights expired")
    if row.get("delivery") == "none":
        missing.append("Delivery method")
    if row["mode"] == "external_link" and (row["delivery"] != "link" or not row["official_url"]):
        missing.append("Official HTTPS link")
    if row["mode"] == "authorized_embed" and row["delivery"] != "embed":
        missing.append("Authorized embed method")
    if row["asset_kind"] == "station":
        station = await db.stations.find_one({"id": row["asset_ref"], "hidden": {"$ne": True}})
        if not station or not await db.users.find_one({"id": station["owner_id"], "suspended": {"$ne": True}, "broadcast_blocked": {"$ne": True}}):
            missing.append("Visible, eligible LoNo station")
    if row["asset_kind"] == "content":
        content = await db.content.find_one({"id": row["asset_ref"], "gated": {"$ne": True}})
        if not content or content.get("is_premium"):
            missing.append("Published, unrestricted LoNo content")
        else:
            ch = await db.channels.find_one({"id": content.get("channel_id")})
            if not ch or not await db.users.find_one({"id": ch["owner_id"], "suspended": {"$ne": True}}):
                missing.append("Eligible content owner")
    return missing


async def view(row):
    result = dict(row)
    result.pop("_id", None)
    result["blockers"] = await blockers(result)
    result["rights_current"] = bool(result.get("rights_start") and result.get("rights_end")
                                    and result["rights_start"] <= today() <= result["rights_end"])
    result["planning_ready"] = (result["stage"] == "approved" and not result["blockers"]
                                and result["rights_current"])
    return result


async def load(deal_id):
    row = await db.distribution_deals.find_one({"id": deal_id}, {"_id": 0})
    if not row:
        raise HTTPException(404, "Partnership not found")
    return row


@router.get("")
async def list_deals(offset: int = Query(default=0, ge=0, le=10000), admin=Depends(get_admin)):
    rows = await db.distribution_deals.find({}, {"_id": 0}).sort([("updated_at", -1), ("id", 1)]).skip(offset).limit(51).to_list(51)
    return {"items": [await view(r) for r in rows[:50]], "has_more": len(rows) > 50,
            "counts": {s: await db.distribution_deals.count_documents({"stage": s}) for s in TRANSITIONS}}


@router.post("")
async def create(body: DealIn, admin=Depends(get_admin)):
    row = {**fields(body), "id": uid(), "stage": "prospect", "revision": 0,
           "created_at": now_iso(), "updated_at": now_iso()}
    await db.distribution_deals.insert_one(dict(row))
    await audit("distribution_deal_created", admin, target=row["id"])
    return await view(row)


@router.put("/{deal_id}")
async def update(deal_id: str, body: DealIn, admin=Depends(get_admin)):
    row = await load(deal_id)
    if row["stage"] not in ("prospect", "negotiation"):
        raise HTTPException(409, "Return a review to negotiation before editing; approved or revoked scopes are immutable")
    result = await db.distribution_deals.update_one(
        {"id": deal_id, "revision": body.revision, "stage": row["stage"]},
        {"$set": {**fields(body), "updated_at": now_iso()}, "$inc": {"revision": 1}})
    if not result.matched_count:
        raise HTTPException(409, "Record changed; reload")
    await audit("distribution_deal_updated", admin, target=deal_id)
    return await view(await load(deal_id))


@router.post("/{deal_id}/decision")
async def decide(deal_id: str, body: Decision, admin=Depends(get_admin)):
    row = await load(deal_id)
    if body.revision != row["revision"] or body.stage not in TRANSITIONS[row["stage"]]:
        raise HTTPException(409, "Invalid transition or stale revision")
    if body.stage == "approved":
        missing = await blockers(row)
        if missing:
            raise HTTPException(422, "Approval blocked: " + "; ".join(missing))
    result = await db.distribution_deals.update_one(
        {"id": deal_id, "revision": body.revision, "stage": row["stage"]},
        {"$set": {"stage": body.stage, "updated_at": now_iso(), "decision_reason": body.reason},
         "$inc": {"revision": 1}})
    if not result.matched_count:
        raise HTTPException(409, "Record changed; reload")
    await audit("distribution_deal_" + body.stage, admin, target=deal_id,
                details={"from": row["stage"], "reason": body.reason})
    return await view(await load(deal_id))


@router.get("/{deal_id}/guide-preview")
async def guide_preview(deal_id: str, territory: str = Query(min_length=2, max_length=2),
                        admin=Depends(get_admin)):
    """Internal EPG readiness preview only, never a licensed playable manifest."""
    row = await view(await load(deal_id))
    if (not row["planning_ready"] or row["asset_kind"] != "station"
            or row["direction"] == "incoming" or territory.upper() not in row["territories"]):
        raise HTTPException(403, "Current approved outbound station scope and territory required")
    station = await db.stations.find_one({"id": row["asset_ref"], "hidden": {"$ne": True}})
    if not station:
        raise HTTPException(404, "Station unavailable")
    programmes = [{k: p.get(k) for k in ("title", "start", "end", "format")}
                  for p in station.get("programmes", [])
                  if p["end"] > now_iso() and p["start"][:10] >= row["rights_start"]
                  and p["end"][:10] <= row["rights_end"]]
    return {"station": station["name"], "territory": territory.upper(),
            "preview_only": True, "programmes": sorted(programmes, key=lambda p: p["start"])[:100]}

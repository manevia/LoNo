"""Bounded, near-real-time public chat for live sessions and permanent stations."""
import hashlib
import json
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from ..audit import audit
from ..db import db
from ..security import get_admin, get_user, get_user_optional, is_admin
from ..util import now, now_iso, uid
from .teams import access

router=APIRouter(prefix="/chat",tags=["live chat"])
RoomKind=Literal["broadcast","station"]
DEFAULTS={"enabled":True,"slow_seconds":3}


async def room(kind,identifier):
    if kind=="broadcast":
        r=await db.broadcast_sessions.find_one({"content_id":identifier,"visibility":"public","status":"live"},{"_id":0,"id":1,"owner_id":1,"title":1})
        if not r or not await db.content.find_one({"id":identifier,"broadcast_session_id":r["id"],"gated":{"$ne":True}},{"id":1}):raise HTTPException(404,"Public broadcast chat is not available")
    else:
        r=await db.stations.find_one({"id":identifier,"hidden":{"$ne":True}},{"_id":0,"id":1,"owner_id":1,"name":1,"channel_id":1})
        if not r:raise HTTPException(404,"Station chat is not available")
    if not await db.users.find_one({"id":r["owner_id"],"suspended":{"$ne":True},"broadcast_blocked":{"$ne":True}},{"id":1}):raise HTTPException(404,"Chat is not available")
    return {"key":f"{kind}:{r['id']}","owner_id":r["owner_id"],"title":r.get("title") or r.get("name"),"channel_id":r.get("channel_id")}


async def moderator(r,user):
    if not user or user.get("suspended"):return False
    if is_admin(user) or user["id"]==r["owner_id"]:return True
    if r.get("channel_id"):
        try:await access(r["channel_id"],user,"channel.edit");return True
        except HTTPException:return False
    return False


async def settings(key):
    r=await db.chat_settings.find_one({"room":key},{"_id":0,"enabled":1,"slow_seconds":1})
    return {**DEFAULTS,**(r or {})}


async def muted(key,user):
    return bool(user and await db.chat_mutes.find_one({"room":key,"user_id":user["id"],"until":{"$gt":now()}},{"_id":1}))


@router.get("/rooms/{kind}/{identifier}")
async def read(kind:RoomKind,identifier:str,cursor:str=Query(default="",max_length=64),lite:bool=False,user=Depends(get_user_optional)):
    r=await room(kind,identifier);key=r["key"];cfg=await settings(key);limit=20 if lite else 50
    rows=await db.chat_messages.find({"room":key,"hidden":{"$ne":True},"expires_at":{"$gt":now()}},{"_id":0}).sort([("created_at",-1),("id",-1)]).limit(limit).to_list(limit)
    users=list({m["user_id"] for m in rows});authors={u["id"]:u.get("name","Member") for u in await db.users.find({"id":{"$in":users},"suspended":{"$ne":True}},{"_id":0,"id":1,"name":1}).to_list(len(users) or 1)}
    messages=[{"id":m["id"],"text":m["text"],"author":authors[m["user_id"]],"at":m["created_at"],"mine":bool(user and user["id"]==m["user_id"]),"host":m["user_id"]==r["owner_id"]} for m in reversed(rows) if m["user_id"] in authors]
    state={"title":r["title"],"enabled":cfg["enabled"],"slow_seconds":cfg["slow_seconds"],"muted":await muted(key,user),"moderator":await moderator(r,user),"messages":messages}
    token=hashlib.sha256(json.dumps(state,sort_keys=True).encode()).hexdigest()
    if cursor==token:return {"unchanged":True,"cursor":token}
    return {**state,"cursor":token,"unchanged":False}


class MessageIn(BaseModel):
    text:str=Field(min_length=1,max_length=500)


@router.post("/rooms/{kind}/{identifier}/messages")
async def send(kind:RoomKind,identifier:str,body:MessageIn,user=Depends(get_user)):
    r=await room(kind,identifier);key=r["key"];cfg=await settings(key);text=body.text.strip()
    if not text:raise HTTPException(422,"Enter a message")
    if not cfg["enabled"]:raise HTTPException(409,"Chat is paused")
    if await muted(key,user):raise HTTPException(403,"You are temporarily muted in this chat")
    t=now();q={"room":key,"user_id":user["id"]}
    try:
        await db.chat_rate.update_one({**q,"next_at":{"$lte":t}},{"$set":{"next_at":t+timedelta(seconds=cfg["slow_seconds"]),"expires_at":t+timedelta(hours=1)}},upsert=True)
    except DuplicateKeyError:raise HTTPException(429,"Please wait before sending another message")
    row={"id":uid(),"room":key,"user_id":user["id"],"text":text,"created_at":now_iso(),"expires_at":t+timedelta(days=7),"hidden":False}
    await db.chat_messages.insert_one(row);return {"ok":True}


class SettingsIn(BaseModel):
    enabled:bool=True
    slow_seconds:int=Field(default=3,ge=2,le=60)


@router.put("/rooms/{kind}/{identifier}/settings")
async def configure(kind:RoomKind,identifier:str,body:SettingsIn,user=Depends(get_user)):
    r=await room(kind,identifier)
    if not await moderator(r,user):raise HTTPException(403,"Chat moderators only")
    await db.chat_settings.update_one({"room":r["key"]},{"$set":body.model_dump()},upsert=True)
    await audit("live_chat_settings",user,target=r["key"],details=body.model_dump());return {"ok":True}


class ActionIn(BaseModel):
    action:Literal["hide","mute","unmute"]


@router.post("/rooms/{kind}/{identifier}/messages/{mid}/moderate")
async def moderate(kind:RoomKind,identifier:str,mid:str,body:ActionIn,user=Depends(get_user)):
    r=await room(kind,identifier);key=r["key"]
    if not await moderator(r,user):raise HTTPException(403,"Chat moderators only")
    m=await db.chat_messages.find_one({"id":mid,"room":key})
    if not m:raise HTTPException(404,"Message not found")
    if body.action=="hide":await db.chat_messages.update_one({"id":mid},{"$set":{"hidden":True}})
    elif body.action=="mute":
        if m["user_id"]==r["owner_id"] or m["user_id"]==user["id"]:raise HTTPException(422,"Cannot mute the host or yourself")
        await db.chat_mutes.update_one({"room":key,"user_id":m["user_id"]},{"$set":{"until":now()+timedelta(minutes=10)}},upsert=True)
    else:await db.chat_mutes.delete_one({"room":key,"user_id":m["user_id"]})
    await audit("live_chat_"+body.action,user,target=mid);return {"ok":True}


class ReportIn(BaseModel):
    reason:Literal["spam","harassment","hate","inappropriate","other"]


@router.post("/rooms/{kind}/{identifier}/messages/{mid}/report")
async def report(kind:RoomKind,identifier:str,mid:str,body:ReportIn,user=Depends(get_user)):
    r=await room(kind,identifier)
    m=await db.chat_messages.find_one({"id":mid,"room":r["key"],"hidden":{"$ne":True},"expires_at":{"$gt":now()}})
    if not m:raise HTTPException(404,"Message not found")
    if m["user_id"]==user["id"]:raise HTTPException(422,"Cannot report your own message")
    try:await db.chat_reports.insert_one({"id":uid(),"room":r["key"],"message_id":mid,"user_id":user["id"],"reason":body.reason,"status":"open","created_at":now_iso(),"expires_at":now()+timedelta(days=14)})
    except DuplicateKeyError:raise HTTPException(409,"Message already reported")
    return {"ok":True}


@router.get("/admin/reports")
async def reports(admin=Depends(get_admin)):
    rows=await db.chat_reports.find({"status":"open","expires_at":{"$gt":now()}},{"_id":0,"user_id":0,"expires_at":0}).sort("created_at",-1).limit(100).to_list(100)
    for r in rows:r["message"]=await db.chat_messages.find_one({"id":r["message_id"]},{"_id":0,"text":1,"hidden":1})
    return rows


class ResolveIn(BaseModel):
    action:Literal["hide","dismiss"]
    reason:str=Field(min_length=3,max_length=500)


@router.post("/admin/reports/{rid}/resolve")
async def resolve(rid:str,body:ResolveIn,admin=Depends(get_admin)):
    if len(body.reason.strip())<3:raise HTTPException(422,"Enter a moderation reason")
    r=await db.chat_reports.find_one({"id":rid,"status":"open"})
    if not r:raise HTTPException(404,"Open report not found")
    if body.action=="hide":
        await db.chat_messages.update_one({"id":r["message_id"]},{"$set":{"hidden":True}})
        await db.chat_reports.update_many({"message_id":r["message_id"],"status":"open"},{"$set":{"status":"resolved","resolution":"hide"}})
    else:await db.chat_reports.update_one({"id":rid,"status":"open"},{"$set":{"status":"resolved","resolution":"dismiss"}})
    await audit("live_chat_report_"+body.action,admin,target=r["message_id"],details={"reason":body.reason.strip()});return {"ok":True}

"""Public title discussions, reactions and accountable moderation."""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from ..audit import audit
from ..db import db
from ..security import get_admin, get_user, get_user_optional
from ..util import now, now_iso, uid
from .teams import access

router=APIRouter(prefix="/community",tags=["community"])
REACTIONS=("love","applause","insightful","inspiring")
VISIBLE={"status":"visible"}


async def title(cid):
    row=await db.content.find_one({"id":cid,"gated":{"$ne":True}},{"_id":0,"id":1,"channel_id":1,"title":1})
    if not row:raise HTTPException(404,"Published title not found")
    return row


async def visible_comment(cid,comment_id):
    row=await db.community_comments.find_one({"id":comment_id,"content_id":cid,**VISIBLE},{"_id":0})
    if not row:raise HTTPException(404,"Comment not found")
    if not await db.users.find_one({"id":row["user_id"],"suspended":{"$ne":True}},{"id":1}):raise HTTPException(404,"Comment not found")
    if row.get("parent_id"):
        parent=await db.community_comments.find_one({"id":row["parent_id"],"content_id":cid,**VISIBLE},{"user_id":1})
        if not parent or not await db.users.find_one({"id":parent["user_id"],"suspended":{"$ne":True}},{"id":1}):raise HTTPException(404,"Discussion not found")
    return row


async def public_rows(rows,user):
    ids=list({r["user_id"] for r in rows})
    authors={u["id"]:u.get("name","Member") for u in await db.users.find({"id":{"$in":ids},"suspended":{"$ne":True}},{"_id":0,"id":1,"name":1}).to_list(len(ids) or 1)}
    return [{"id":r["id"],"parent_id":r.get("parent_id"),"text":r["text"],"author":authors[r["user_id"]],"created_at":r["created_at"],"updated_at":r.get("updated_at"),"mine":bool(user and user["id"]==r["user_id"])} for r in rows if r["user_id"] in authors]


@router.get("/titles/{cid}")
async def discussion(cid:str,offset:int=Query(default=0,ge=0,le=10000),user=Depends(get_user_optional)):
    await title(cid)
    rows=await db.community_comments.find({"content_id":cid,"parent_id":None,**VISIBLE},{"_id":0}).sort([("created_at",-1),("id",1)]).skip(offset).limit(21).to_list(21)
    results=await public_rows(rows[:20],user)
    for r in results:
        r["replies"]=await db.community_comments.count_documents({"content_id":cid,"parent_id":r["id"],**VISIBLE})
    counts={k:0 for k in REACTIONS}
    for r in await db.community_reactions.aggregate([{"$match":{"content_id":cid}},{"$group":{"_id":"$reaction","count":{"$sum":1}}}]).to_list(4):
        if r["_id"] in counts:counts[r["_id"]]=r["count"]
    own=await db.community_reactions.find_one({"content_id":cid,"user_id":user["id"]},{"reaction":1}) if user else None
    return {"comments":results,"has_more":len(rows)>20,"reactions":counts,"my_reaction":(own or {}).get("reaction")}


@router.get("/titles/{cid}/comments/{comment_id}/replies")
async def replies(cid:str,comment_id:str,offset:int=Query(default=0,ge=0,le=10000),user=Depends(get_user_optional)):
    await title(cid);parent=await visible_comment(cid,comment_id)
    if parent.get("parent_id"):raise HTTPException(404,"Discussion not found")
    rows=await db.community_comments.find({"content_id":cid,"parent_id":comment_id,**VISIBLE},{"_id":0}).sort([("created_at",1),("id",1)]).skip(offset).limit(21).to_list(21)
    return {"items":await public_rows(rows[:20],user),"has_more":len(rows)>20}


class CommentIn(BaseModel):
    text:str=Field(min_length=1,max_length=2000)
    parent_id:str|None=None


@router.post("/titles/{cid}/comments")
async def create_comment(cid:str,body:CommentIn,user=Depends(get_user)):
    await title(cid)
    text=body.text.strip()
    if not text:raise HTTPException(422,"Enter a comment")
    if body.parent_id:
        parent=await visible_comment(cid,body.parent_id)
        if parent.get("parent_id"):raise HTTPException(422,"Reply to the original comment")
    if await db.community_comments.count_documents({"user_id":user["id"],"created_at":{"$gte":(now()-timedelta(minutes=1)).isoformat()}})>=5:raise HTTPException(429,"Please wait before posting more comments")
    row={"id":uid(),"content_id":cid,"user_id":user["id"],"parent_id":body.parent_id,"text":text,"status":"visible","created_at":now_iso()}
    await db.community_comments.insert_one(dict(row));return (await public_rows([row],user))[0]


@router.delete("/titles/{cid}/comments/{comment_id}")
async def remove_comment(cid:str,comment_id:str,user=Depends(get_user)):
    result=await db.community_comments.update_one({"id":comment_id,"content_id":cid,"user_id":user["id"],"status":{"$ne":"deleted"}},{"$set":{"status":"deleted","text":"","updated_at":now_iso()}})
    if not result.matched_count:raise HTTPException(404,"Comment not found")
    return {"ok":True}


class ReactionIn(BaseModel):
    reaction:Literal["love","applause","insightful","inspiring"]|None=None


@router.put("/titles/{cid}/reaction")
async def reaction(cid:str,body:ReactionIn,user=Depends(get_user)):
    await title(cid);q={"content_id":cid,"user_id":user["id"]}
    if body.reaction is None:await db.community_reactions.delete_one(q)
    else:
        try:await db.community_reactions.update_one(q,{"$set":{"reaction":body.reaction,"updated_at":now_iso()}},upsert=True)
        except DuplicateKeyError:await db.community_reactions.update_one(q,{"$set":{"reaction":body.reaction,"updated_at":now_iso()}})
    return {"ok":True}


class ReportIn(BaseModel):
    reason:Literal["spam","harassment","hate","inappropriate","other"]


@router.post("/titles/{cid}/comments/{comment_id}/report")
async def report(cid:str,comment_id:str,body:ReportIn,user=Depends(get_user)):
    await title(cid);row=await visible_comment(cid,comment_id)
    if row["user_id"]==user["id"]:raise HTTPException(422,"You can remove your own comment")
    try:await db.community_reports.insert_one({"id":uid(),"comment_id":comment_id,"content_id":cid,"user_id":user["id"],"reason":body.reason,"status":"open","created_at":now_iso()})
    except DuplicateKeyError:raise HTTPException(409,"You already reported this comment")
    return {"ok":True}


class ModerationIn(BaseModel):
    action:Literal["hide","dismiss"]
    reason:str=Field(min_length=3,max_length=500)


@router.get("/admin/reports")
async def reports(admin=Depends(get_admin)):
    rows=await db.community_reports.find({"status":"open"},{"_id":0,"user_id":0}).sort("created_at",-1).limit(100).to_list(100)
    for r in rows:
        c=await db.community_comments.find_one({"id":r["comment_id"]},{"_id":0,"text":1,"status":1})
        r["comment"]=c
    return rows


@router.post("/admin/reports/{rid}/resolve")
async def resolve(rid:str,body:ModerationIn,admin=Depends(get_admin)):
    if len(body.reason.strip())<3:raise HTTPException(422,"Enter a moderation reason")
    r=await db.community_reports.find_one({"id":rid,"status":"open"})
    if not r:raise HTTPException(404,"Open report not found")
    if body.action=="hide":
        await db.community_comments.update_one({"id":r["comment_id"],"status":"visible"},{"$set":{"status":"hidden","updated_at":now_iso()}})
        await db.community_reports.update_many({"comment_id":r["comment_id"],"status":"open"},{"$set":{"status":"resolved","resolution":"hide","resolved_at":now_iso()}})
    else:await db.community_reports.update_one({"id":rid,"status":"open"},{"$set":{"status":"resolved","resolution":"dismiss","resolved_at":now_iso()}})
    await audit("community_report_"+body.action,admin,target=r["comment_id"],details={"reason":body.reason.strip()})
    return {"ok":True}


@router.post("/creator/{channel_id}/titles/{cid}/comments/{comment_id}/hide")
async def creator_hide(channel_id:str,cid:str,comment_id:str,user=Depends(get_user)):
    await access(channel_id,user,"channel.edit");row=await title(cid)
    if row.get("channel_id")!=channel_id:raise HTTPException(404,"Title not found")
    result=await db.community_comments.update_one({"id":comment_id,"content_id":cid,"status":"visible"},{"$set":{"status":"hidden","updated_at":now_iso()}})
    if not result.matched_count:raise HTTPException(404,"Comment not found")
    await audit("community_creator_hide",user,target=comment_id);return {"ok":True}

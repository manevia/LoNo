from test_course_builder import make_user


def test_comments_reactions_reports_and_permissions(client,user,admin):
    other=make_user(client)["h"]
    titles=client.get("/api/content",params={"kind":"movie"}).json()
    cid=next(x["id"] for x in titles if not x.get("gated"))
    root=f"/api/community/titles/{cid}"
    h=user["h"]
    assert client.post(root+"/comments",json={"text":"Guest"}).status_code==401
    r=client.post(root+"/comments",headers=h,json={"text":"A helpful discussion"})
    assert r.status_code==200,r.text
    c=r.json()["id"]
    assert client.post(root+"/comments",headers=other,json={"text":"Reply","parent_id":c}).status_code==200
    assert len(client.get(root+f"/comments/{c}/replies").json()["items"])==1
    assert client.delete(root+f"/comments/{c}",headers=other).status_code==404
    assert client.put(root+"/reaction",headers=h,json={"reaction":"love"}).status_code==200
    assert client.put(root+"/reaction",headers=h,json={"reaction":"applause"}).status_code==200
    data=client.get(root,headers=h).json()
    assert data["my_reaction"]=="applause" and data["reactions"]["applause"]>=1
    assert client.put(root+"/reaction",headers=h,json={"reaction":None}).status_code==200
    report=root+f"/comments/{c}/report"
    assert client.post(report,headers=other,json={"reason":"spam"}).status_code==200
    assert client.post(report,headers=other,json={"reason":"spam"}).status_code==409
    assert client.get("/api/community/admin/reports",headers=h).status_code==403
    row=next(r for r in client.get("/api/community/admin/reports",headers=admin["h"]).json() if r["comment_id"]==c)
    assert "user_id" not in row
    assert client.post(f"/api/community/admin/reports/{row['id']}/resolve",headers=admin["h"],json={"action":"hide","reason":"Moderation test"}).status_code==200
    assert all(r["id"]!=c for r in client.get(root).json()["comments"])
    assert client.get(root+f"/comments/{c}/replies").status_code==404
    assert client.delete(root+f"/comments/{c}",headers=h).status_code==200

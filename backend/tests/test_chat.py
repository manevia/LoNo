from test_course_builder import make_user


def test_station_chat_permissions_moderation_and_cursor(client,user,admin):
    h=user["h"];viewer=make_user(client)["h"]
    station=client.put("/api/creator/stations/live_tv",headers=h,json={"name":"Chat station"}).json()
    root=f"/api/chat/rooms/station/{station['id']}"
    first=client.get(root).json();assert first["messages"]==[] and not first["moderator"]
    assert client.get(root,params={"cursor":first["cursor"]}).json()["unchanged"] is True
    assert client.post(root+"/messages",json={"text":"Guest"}).status_code==401
    assert client.post(root+"/messages",headers=viewer,json={"text":"Hello LoNo"}).status_code==200
    assert client.post(root+"/messages",headers=viewer,json={"text":"Too soon"}).status_code==429
    row=client.get(root,headers=h).json();assert row["moderator"] and row["messages"][0]["text"]=="Hello LoNo"
    mid=row["messages"][0]["id"]
    assert "user_id" not in row["messages"][0]
    settings={"enabled":False,"slow_seconds":10}
    assert client.put(root+"/settings",headers=viewer,json=settings).status_code==403
    assert client.put(root+"/settings",headers=h,json=settings).status_code==200
    assert client.post(root+"/messages",headers=h,json={"text":"Paused"}).status_code==409
    assert client.put(root+"/settings",headers=h,json={"enabled":True,"slow_seconds":3}).status_code==200
    ep=root+f"/messages/{mid}/moderate"
    assert client.post(ep,headers=viewer,json={"action":"mute"}).status_code==403
    assert client.post(ep,headers=h,json={"action":"mute"}).status_code==200
    assert client.post(root+"/messages",headers=viewer,json={"text":"Muted"}).status_code==403
    assert client.post(ep,headers=h,json={"action":"unmute"}).status_code==200
    assert client.post(root+f"/messages/{mid}/report",headers=h,json={"reason":"spam"}).status_code==200
    assert client.get("/api/chat/admin/reports",headers=viewer).status_code==403
    r=next(r for r in client.get("/api/chat/admin/reports",headers=admin["h"]).json() if r["message_id"]==mid)
    assert client.post(f"/api/chat/admin/reports/{r['id']}/resolve",headers=admin["h"],json={"action":"hide","reason":"Test moderation"}).status_code==200
    assert client.get(root).json()["messages"]==[]
    assert client.post(f"/api/admin/stations/{station['id']}/visibility",headers=admin["h"],json={"hidden":True,"reason":"Test visibility"}).status_code==200
    assert client.get(root).status_code==404
    assert client.get("/api/chat/rooms/broadcast/not-public").status_code==404

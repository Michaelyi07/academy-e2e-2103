# -*- coding: utf-8 -*-
"""mocks/activity_service.py — 活动模块 mock（契约对齐 S3-MINI 族接口）。

端点契约（README mock-contract source 表的正源）：
  POST /activities        请求 {org_id, site_id, session_id, course_id, title, starts_at}
                          响应 200 {activity_id, status:"created"}；409 同 session_id 重复同步
  GET  /activities/{id}   响应 200 {activity_id, session_id, title, status}；404 不存在
  GET  /_test/state       测试状态查询 {activities:[...]}（仅 mock 提供，真实服务替换时删除）
"""
from __future__ import annotations

import os
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException

app = FastAPI(title="activity-service-mock")
STATE: dict[str, list[dict[str, Any]]] = {"activities": []}


def reset() -> None:
    STATE["activities"] = []


@app.get("/health")
def health() -> dict[str, str]:
    return {"ok": "1"}


@app.post("/activities")
def create_activity(payload: dict[str, Any]) -> dict[str, Any]:
    for field in ("org_id", "site_id", "session_id", "course_id", "title", "starts_at"):
        if field not in payload:
            raise HTTPException(status_code=422, detail=f"missing field: {field}")
    for act in STATE["activities"]:
        if act["session_id"] == payload["session_id"]:
            raise HTTPException(status_code=409, detail="activity already synced for session")
    activity_id = str(uuid.uuid4())
    rec = {"activity_id": activity_id, **payload, "status": "created"}
    STATE["activities"].append(rec)
    return {"activity_id": activity_id, "status": "created"}


@app.get("/activities/{activity_id}")
def get_activity(activity_id: str) -> dict[str, Any]:
    for act in STATE["activities"]:
        if act["activity_id"] == activity_id:
            return act
    raise HTTPException(status_code=404, detail="activity not found")


@app.post("/_test/reset")
def _test_reset() -> dict[str, str]:
    reset()
    return {"ok": "1"}


@app.get("/_test/state")
def state() -> dict[str, Any]:
    return {"activities": list(STATE["activities"])}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("ACTIVITY_PORT", "8101")))

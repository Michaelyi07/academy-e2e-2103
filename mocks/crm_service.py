# -*- coding: utf-8 -*-
"""mocks/crm_service.py — CRM mock（契约对齐 S2-CRM 核心对象接口）。

端点契约（README mock-contract source 表的正源）：
  POST /interactions    请求 {org_id, user_id, session_id, checkin_event_id, type}
                        响应 200 {interaction_id, status:"recorded"}；409 同 checkin_event_id 幂等冲突
  POST /behavior-tags   请求 {org_id, user_id, tag, checkin_event_id}
                        响应 200 {tag_id, status:"tagged"}；422 缺字段
  GET  /_test/state     测试状态查询 {interactions:[...], behavior_tags:[...]}
                        （仅 mock 提供，真实服务对接时按 S2-CRM 契约替换）
"""
from __future__ import annotations

import os
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException

app = FastAPI(title="crm-service-mock")
STATE: dict[str, list[dict[str, Any]]] = {"interactions": [], "behavior_tags": []}


def reset() -> None:
    STATE["interactions"] = []
    STATE["behavior_tags"] = []


@app.get("/health")
def health() -> dict[str, str]:
    return {"ok": "1"}


@app.post("/interactions")
def create_interaction(payload: dict[str, Any]) -> dict[str, Any]:
    for field in ("org_id", "user_id", "session_id", "checkin_event_id", "type"):
        if field not in payload:
            raise HTTPException(status_code=422, detail=f"missing field: {field}")
    for it in STATE["interactions"]:
        if it["checkin_event_id"] == payload["checkin_event_id"]:
            raise HTTPException(status_code=409, detail="interaction already recorded for checkin")
    interaction_id = str(uuid.uuid4())
    STATE["interactions"].append({"interaction_id": interaction_id, **payload})
    return {"interaction_id": interaction_id, "status": "recorded"}


@app.post("/behavior-tags")
def create_tag(payload: dict[str, Any]) -> dict[str, Any]:
    for field in ("org_id", "user_id", "tag", "checkin_event_id"):
        if field not in payload:
            raise HTTPException(status_code=422, detail=f"missing field: {field}")
    tag_id = str(uuid.uuid4())
    STATE["behavior_tags"].append({"tag_id": tag_id, **payload})
    return {"tag_id": tag_id, "status": "tagged"}


@app.post("/_test/reset")
def _test_reset() -> dict[str, str]:
    reset()
    return {"ok": "1"}


@app.get("/_test/state")
def state() -> dict[str, Any]:
    return {
        "interactions": list(STATE["interactions"]),
        "behavior_tags": list(STATE["behavior_tags"]),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("CRM_PORT", "8102")))

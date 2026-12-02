# Academy v1 End-to-End Integration Tests

End-to-end integration test suite for Academy v1 (Member Space Platform · Academy module), covering the five main flows: course publishing, member benefit enrollment, non-member public enrollment, bootcamp admissions, and session cancellation.

All data fictional; no real personal or enterprise information; no client name.

## Stack

- Python 3.11+ / pytest / SQLAlchemy 2 / Alembic / FastAPI
- PostgreSQL 16 test database (required — the suite runs migrations and real SQL against it)
- Activity module and CRM: contract-aligned HTTP mock services (`mocks/`)

## Running (single command)

Two single-command paths, both fully reproducible:

**A. With a running PostgreSQL 16** (any instance reachable via DATABASE_URL):

```bash
export DATABASE_URL=postgresql://postgres@127.0.0.1:5433/academy_e2e_2103
python -m pytest -q tests/integration/
```

**B. Fully self-contained via docker compose** (starts its own PostgreSQL 16 container, then runs the suite inside a container wired to it):

```bash
docker compose up --build --abort-on-container-exit --exit-code-from tests
```

That one command: starts the two mock services (HTTP), runs `alembic upgrade head` against the test database, truncates all tables and resets mock state before each test, executes the five flow tests, and finishes in well under 5 minutes (measured: ~12 s).

Expected tail of output: `5 passed` with exit code 0.

## Environment variables

| Variable | Required | Meaning |
|---|---|---|
| `DATABASE_URL` | yes | PostgreSQL 16 test database URL (SQLAlchemy/psycopg 3 format) |
| `MOCK_ACTIVITY_URL` | no | Activity mock base URL; defaulted by the test fixture (`http://127.0.0.1:8101`) |
| `MOCK_CRM_URL` | no | CRM mock base URL; defaulted by the test fixture (`http://127.0.0.1:8102`) |
| `ACTIVITY_PORT` / `CRM_PORT` | no | Mock service ports; defaults 8101 / 8102 |

Configuration and secrets are read from environment variables only. All fixtures are fictional.

## The five flows and their final-state assertions

Each flow module ends with ORM-read assertions on concrete tables/columns (not status codes), plus event-count assertions. Every flow has at least 3 such assertions.

| Flow | Test module | Key final-state assertions (≥3 each) |
|---|---|---|
| ① 运营专员建课 → 排课（同步活动）→ 提交审核 → 运营主管审批发布 | `tests/integration/test_flow1_publish.py` | course.status=='published'; activity mock received exactly 1 sync record (session_id/course_id match); course_session 1 row status=='scheduled'; checkin_event COUNT==0 |
| ② 会员报名权益课 → 扣 1 门 → 签到 → 学习记录 completed → CRM 互动+行为标签 → 评价 → 汇总更新 | `tests/integration/test_flow2_member_benefit.py` | entitlement qty_before-1==qty_after (3→2); checkin_event COUNT==1; learning_record status=='completed' COUNT==1; CRM interaction+behavior_tag each 1 (checkin_event_id match); review submitted; review_aggregate count==1 avg==5.0 |
| ③ 非会员报名公开课 → 写入招商线索 → 签到后不生成学习记录 | `tests/integration/test_flow3_nonmember_public.py` | lead COUNT==1 (user_id/course_id/source match); learning_record COUNT==0 (negative); checkin_event COUNT==1; enrollment 1 row is_member==false; CRM interactions==0 |
| ④ 训练营：会员与非会员各 1 份申请 → 初审 → 面试 → 录取与不录取 → 录取者获得报名 | `tests/integration/test_flow4_bootcamp.py` | application stages admitted/rejected (state machine transitions enforced); enrollment COUNT==1 only for admitted member; notification 'bootcamp_admitted' COUNT==1; rejected applicant has no enrollment |
| ⑤ 课期取消 → 全部报名取消 → 权益退回 → 通知发送 | `tests/integration/test_flow5_cancel.py` | course_session.status=='cancelled'; enrollment COUNT cancelled==2==total; entitlement qty restored 4→5 for both members; notification 'session_cancelled' COUNT==2 |

A negative check (`evidence/negative_check.md`) proves the assertions are real: breaking the CRM mock contract turns flow 2 red (client-side contract validation raises), restoring it returns the suite to green.

## Mock service contract source

The dependent tickets (S3-MINI member mini program, S2-CRM core objects) are stubbed by two HTTP mock services. Contracts were defined from this ticket's brief ("接口桩或 mock 先行，并在 README 写明对接点"); they are plain HTTP/JSON so the real services can replace them without touching test code — only the two `MOCK_*_URL` env vars change.

### Activity mock (`mocks/activity_service.py`, default port 8101)

| Endpoint | Request | Response | Errors |
|---|---|---|---|
| `POST /activities` | `{org_id, site_id, session_id, course_id, title, starts_at}` | `200 {activity_id, status:"created"}` | `409` same session_id already synced; `422` missing field |
| `GET /activities/{id}` | — | `200 {activity_id, session_id, course_id, title, starts_at, status}` | `404` not found |
| `GET /_test/state` | — | `200 {activities:[...]}` | test-only |
| `POST /_test/reset` | — | `200 {ok:"1"}` | test-only |

### CRM mock (`mocks/crm_service.py`, default port 8102)

| Endpoint | Request | Response | Errors |
|---|---|---|---|
| `POST /interactions` | `{org_id, user_id, session_id, checkin_event_id, type}` | `200 {interaction_id, status:"recorded"}` | `409` same checkin_event_id already recorded; `422` missing field |
| `POST /behavior-tags` | `{org_id, user_id, tag, checkin_event_id}` | `200 {tag_id, status:"tagged"}` | `422` missing field |
| `GET /_test/state` | — | `200 {interactions:[...], behavior_tags:[...]}` | test-only |
| `POST /_test/reset` | — | `200 {ok:"1"}` | test-only |

Client-side contract validation (`src/academy/clients.py::_check`) raises on any missing required response field, so a contract mismatch fails loudly instead of passing silently.

### Swap-in points for the real dependent implementations

| Stub | Replace by | What changes |
|---|---|---|
| Activity mock | Real S3-MINI family activity service | Set `MOCK_ACTIVITY_URL` to the real base URL; keep the `POST /activities` request/response contract or adjust `_check` required keys |
| CRM mock | Real S2-CRM service | Set `MOCK_CRM_URL`; `GET /_test/state` is a mock-only test hook — final-state assertions on the CRM side then read the real service's query endpoints per the S2-CRM contract |

Integration points are isolated in `src/academy/clients.py`; the academy service layer calls the clients, never the mocks directly.

## 口径说明（实现选择显式声明）

- 学习记录：签到后创建为 in_progress，随后立即置 completed（订单口径「签到事件 → 学习记录 completed」，两步落库保证状态机真实存在）
- Redis：通知在本单用 notification 表记录承载（订单统一约定表结构；Redis 为部署组件，mock 场景下通知断言落在表上，事件计数口径不变）
- pgvector：本单测试范围无向量字段，未引入
- 权益退回：仅会员的权益课（benefit）报名退回 1 门；公开课/训练营报名不涉及权益

## Data conventions

All business tables carry the uniform columns `id (UUID), org_id, site_id, created_at, created_by, updated_at, deleted_at` (soft delete); monetary amounts are stored as integer cents (no monetary fields in this suite's scope); configuration and secrets come from environment variables only; no third-party SDK that sends data to overseas servers; all test data is fictional.

## CI

`.github/workflows/ci.yml` runs the same single command against a PostgreSQL 16 service container on every push and pull request.

## Repository layout

```
alembic/            migrations (0001_academy_v1: full schema incl. uniform columns)
mocks/              activity_service.py, crm_service.py (contract-aligned HTTP mocks)
src/academy/        models.py, services.py (5 flows), clients.py (integration points)
tests/integration/  conftest.py + test_flow1..5
evidence/           captured run logs, negative check, verification log
.github/workflows/  ci.yml
```

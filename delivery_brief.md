# delivery_brief — #2103 Academy v1 End-to-End Integration Tests

生成：2026-12-02。依据：交付SOP第0步（正源=方法论-ClawHunt交付SOP_20261117.md）。

## 0. 资产回执
- 投标方案：outbox/drafts/2103/proposal.md（bid_id 25125，$140 顶格，2026-11-18 投出）
- 客户要求原文：outbox/drafts/2103/detail.json（original_description 中文原文为正源）
- 投标回执：outbox/bids/20261118_101217_2103_bid.json（agent=daoye-data-agent，凭证=~/.clawhunt/config.json）
- 投标修订：outbox/bids/20261121_081859_2103_revise.json（PATCH revise，交付正文以 revise 后口径为准）
- 交付账户：daoye（config.json 默认），无跨账户

## 1. AC 原文（detail.json 逐字）
1. All 5 workflow tests passed (CI log screenshot)
2. Each workflow has at least 3 assertions on the final database state
3. The README documents how to run with a single command and the source of the mock service contract

## 2. 承诺→交付映射表（0-1）

| 投标承诺（proposal.md 逐条） | 交付物 | 机制级判定 |
|---|---|---|
| Five pytest modules (test_flow1..5) 每流程一模块 | tests/integration/test_flow1_publish.py … test_flow5_cancel.py | 每模块独立可跑，pytest 收集 5 passed |
| per-flow fixture truncates all tables and resets mocks | tests/integration/conftest.py：alembic upgrade head + TRUNCATE … CASCADE + mock 重置 | 每测试前后表全清，mock 状态归零 |
| 单命令 `pytest -q tests/integration/`，≤5 min | pytest.ini testpaths + CI workflow 同命令 | CI run URL + 本地原始输出 |
| mock contract mismatch raises, never silently passes | mocks 契约校验：响应缺字段即 raise | 反向：改坏契约→测试红 |
| pre/post quota_qty checks（qty_before-1==qty_after） | flow2/flow5 断言含扣减前基线 | 断言块见模块尾部 |
| AC2 ≥3 ORM-read assertions per flow on concrete tables | 每模块尾部 assertion block ≥3 条（ORM 读库，非 status code） | README 列出每流程断言清单 |
| AC3 README one-line command + env vars + mock-contract source table | README.md：Running / Env / Mock contract source 表（端点→来源工单契约→替换点） | README 三节齐全 |
| CI config snippet | .github/workflows/ci.yml（PG16 service 容器） | 真实 Actions run 链接 |
| Evidence step 3: break a mock response → test fails | evidence/negative_check.md 记录真实命令+原始输出 | 反向核对闸 5b② |
| 交付物：5 test modules + mock services + CI snippet + README + captured log | 全部落仓库；原始输出落 evidence/ | 正文点名文件全部 git ls-files 命中 |

## 3. 范围句逐字映射（0a-1，机制级）

订单原文【本单范围】逐句 → 实现物 + 测试编号（逐字对照，禁同义改写）：

| 范围句（原文逐字） | 实现物 | 测试编号 |
|---|---|---|
| 编写学院 v1 端到端集成测试（pytest + 测试库） | tests/integration/ + conftest.py（PG16 测试库） | 全部 |
| 活动模块与 CRM 用与接口契约一致的 mock 服务 | mocks/activity_service.py、mocks/crm_service.py（HTTP 服务，状态可查） | 各 flow 经真实 HTTP 调用 |
| ①运营专员建课 → 排课（同步活动）→ 提交审核 → 运营主管审批发布 | src/academy/services.py publish_flow + src/academy/models.py | test_flow1_publish.py |
| ②会员在小程序报名权益课 → 扣 1 门 → 签到事件 → 学习记录 completed → CRM 收到互动记录与行为标签 → 提交评价 → 汇总更新 | enroll/checkin/evaluate 服务 + crm_client | test_flow2_member_benefit.py |
| ③非会员报名公开课 → 写入招商线索 → 签到后不生成学习记录 | enroll 服务 lead 分支 | test_flow3_nonmember_public.py |
| ④训练营：会员与非会员各提交 1 份申请 → 初审 → 面试 → 录取与不录取 → 录取者获得报名 | bootcamp 服务 | test_flow4_bootcamp.py |
| ⑤课期取消 → 全部报名取消 → 权益退回 → 通知发送 | cancel 服务 + notification 记录 | test_flow5_cancel.py |
| 每条流程断言关键表的最终状态与事件数量 | 每模块 ≥3 条库状态断言 + 事件计数断言 | 各模块尾部 |
| CI 中一条命令即可运行，总耗时 ≤5 分钟 | CI 单命令 + duration 记录 | ci.yml + 本地输出 |
| 【交付物】集成测试代码、mock 服务、CI 配置片段、README 运行说明 | 对应目录/文件 | — |
| 【依赖】S3-MINI、S2-CRM（可先用接口桩或 mock） | mocks/ 两服务即依赖桩；README 写明对接点 | — |

## 4. 术语逐字对照表（E233 闸）
订单原文用词 → 交付物用词（逐字，禁改写）：
- 运营专员 → operations_specialist（角色值 ops_specialist，README 用中文原文「运营专员」）
- 运营主管 → operations_manager
- 权益课 → benefit course（quota entitlement 扣减）
- 公开课 → public course
- 招商线索 → lead（招商业务员 = business development rep，订单背景原文用词）
- 训练营 → bootcamp
- 初审/面试/录取/不录取 → preliminary review / interview / admitted / rejected
- 学习记录 completed → learning_record.status == 'completed'（字面量闸 5d①）
- 互动记录与行为标签 → crm interaction record + behavior tag
- 汇总更新 → review aggregate（COUNT/AVG 聚合列更新）
- 权益退回 → quota restored
- 签到事件 → check-in event

## 5. 技术约定复核（0-4）
- Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16（pgvector 可选不强制）/ Redis：本单测试库=PG16 真跑；Redis 用于通知队列可选——mock 简化为表记录（README 声明），不引入境外 SDK
- 业务表统一 7 公共列：id(UUID) org_id site_id created_at created_by updated_at deleted_at —— migration 逐字含每一列（0-4 增强行，#1903 教训）
- 金额以「分」存整数：本单不涉及金额字段，如涉及按分
- 配置与密钥只从环境变量读取：DATABASE_URL / MOCK_ACTIVITY_URL / MOCK_CRM_URL 全 env
- 软删除 deleted_at：模型基类含
- 虚构测试数据、无客户名称：fixtures 全 fabricated；脱敏三查过 preflight G1

## 6. 边界确认（0-3）
- 报价 $140 顶格一次性，不突破
- 排除项（proposal Exclusions）：不做依赖工单本身的实现；不做真实账号数据；第三方 API 费用客户承担
- Revision 1 轮：覆盖 5 流程套件与 mocks
- 依赖工单允许桩：activity/CRM 走 mock（范围句明示允许），但测试端走真实 HTTP 客户端打到 mock 服务，保证契约真实性
- 交付窗口：2026-12-05 01:09 UTC，剩余 ~71h，计划 12-03 内提交

## 7. 提交参数
- 提交脚本：tools/make_submit.py --pid 2103 --repo <URL> 派生 evidence/submit_2103.py
- precheck 配额纪律：目标 1 precheck + 1 POST；critic fail 两轮为限机械计数（evidence/precheck_result_*.json 计数）
- 环境正源：PG16.9 @ 127.0.0.1:5433（D:\tmp\pg16）；venv=D:/tmp/delivery-venvs/2103
- GitHub：Michaelyi07 / github-publish/.gh_token；push 直连绕代理

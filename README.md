# 会员空间平台 · 活动上下文组装器（S5-OPS-005）

`EventContextBuilder.build(event_id) -> dict`：把活动、报名、CRM 标签组装成方案/文案模板可用的变量。
本仓库只包含这一个工单的交付物：组装器、活动/CRM/票务接口桩、3 组虚构样例、单元测试、README。

- 后端：Python 3.11+ / FastAPI / Pydantic v2（接口桩替代尚未联调的活动模块与 CRM）
- 不写库、不发消息、不调外网；只读上游、纯函数式组装
- 全部样例数据为虚构，不含任何真实的个人信息或企业信息，也不出现客户名称

## 快速开始

```bash
pip install -r requirements-test.txt

python -m pytest                      # 全部单元测试（36 项）
python scripts/build_samples.py --check   # 校准 3 组样例输出
uvicorn app.main:app --port 8000      # 本地起服务，接口见下
curl http://127.0.0.1:8000/api/v1/events/evt_1001/context
```

接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/events/{event_id}/context` | 返回模板变量 dict；活动不存在 → 404 `EVENT_NOT_FOUND`；变量契约被破坏 → 500 `CONTEXT_CONTRACT_VIOLATION` |
| GET | `/healthz` | 存活探针，不依赖上游 |

## 目录

```
app/
  main.py                     FastAPI 路由
  runtime.py                  依赖装配：按环境变量选接口桩或真实上游
  config.py                   配置（只从环境变量读）
  event_context/
    builder.py                EventContextBuilder（本工单核心）
    models.py                 输出变量模型（extra=forbid，字段即契约）
    templates.py              max_len、占位符、变量顺序
    formatting.py             时间/金额显示口径（票务格式化的参照实现）
    guard.py                  变量白名单 + 会员企业名扫描
  integrations/
    protocols.py              活动模块 / CRM 端口定义
    stubs.py                  活动模块接口桩（含票务 fee_text 生成）
    crm.py                    CRM 接口桩（行业分布 + 企业名仅用于越界扫描）
    http_clients.py           真实上游 HTTP 实现（超时、重试、错误码）
fixtures/events/*.json        3 组虚构活动输入
fixtures/event_history.json   近 6 个月历史活动（含应被排除的脏数据）
fixtures/crm_industry_tags.json 虚构 CRM 标签与企业名
samples/*.context.json        3 组对应的输出变量样例
scripts/build_samples.py      样例生成 / --check 校验
tests/                        单元测试（按验收标准分文件）
evidence/                     实跑记录
```

## 变量契约

| 变量 | 含义 | 缺失时 | max_len | 来源 |
| --- | --- | --- | --- | --- |
| `event_title` | 活动标题 | 待确认 | 60 | 活动模块 |
| `event_type` | 沙龙 / 闭门会 / 路演 / 参访 / 资源对接会 | 待确认 | 12 | 活动模块（不在枚举内按缺失处理） |
| `start_at` / `end_at` | 站点时区 `YYYY-MM-DD HH:MM` | 待确认 | 20 | 活动模块 |
| `venue_name` | 场地名称 | 待确认 | 80 | 活动模块 |
| `capacity` | 名额（整数） | 待确认 | - | 活动模块 |
| `signup_mode` | 公开 / 会员专享 / 需审核 | 待确认 | 12 | 活动模块 |
| `fee_text` | 票务配置格式化后的费用文字，**逐字引用** | 待确认 | 120 | 活动模块（票务） |
| `speakers` | 嘉宾列表 `[{name,title,org}]` | 待确认 | 40/40/60 | 活动模块 |
| `target_industries` | 行业分布 `[{industry, company_count}]` | 待确认 | 24 | CRM 标签 |
| `past_stats` | 近 6 个月同类型活动：场次、平均报名、到场率 | 待确认 | - | 活动模块（历史活动） |
| `past_stats_text` | 上面这段的可直接引用文案 | 待确认 | 120 | 组装器拼装（仅数字，不含名单） |
| `signup_link_placeholder` | 固定 `{{signup_link}}` | 不会缺失 | - | 常量 |
| `missing_fields` / `truncated_fields` / `degraded_sources` | 前端提示用元信息 | `[]` | - | 组装器 |

规则：

1. 缺字段一律填「待确认」并记入 `missing_fields`（顺序固定，去重），前端据此显示"待补充"提示；
2. 文本按上表 max_len 截断，被截断的字段进 `truncated_fields`（不补省略号，避免占用正文额度）；
3. `capacity` 为负或非整数按缺失处理；`event_type` / `signup_mode` 不在枚举内按缺失处理；
4. 活动类型缺失时 `past_stats` 一并缺失——无法按"同类型"统计，不做兜底估算；
5. `fee_text` 只做逐字透传：不 strip、不改写、不按档位金额重算折扣；
6. 单个上游失败只影响对应变量（`degraded_sources` 标注 `crm` / `event_history`），
   不把整页模板打挂；活动详情本身拿不到才是 502。

## 数据来源与对接点

| 数据 | 当前实现 | 真实对接点（联调时替换） |
| --- | --- | --- |
| 活动详情（含场地、嘉宾、票务配置） | `StubEventModuleClient.get_event` | `GET {EVENT_MODULE_BASE_URL}/api/v1/events/{event_id}` |
| 历史活动（报名数、到场数） | `StubEventModuleClient.list_past_events` | `GET {EVENT_MODULE_BASE_URL}/api/v1/events?org_id=&event_type=&start_from=&start_to=&status=finished&limit=` |
| 费用文字 | 票务服务随活动详情下发 `ticket_config.fee_text` | 由活动模块票务服务格式化，本服务只读 |
| 行业分布 | `StubCrmClient.industry_distribution` | `GET {CRM_BASE_URL}/api/v1/tags/industry-distribution?org_id=` |

配置只从环境变量读取（代码里没有任何地址、密钥、客户名）：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `EVENT_MODULE_BASE_URL` | 空 | 留空用接口桩；与 `CRM_BASE_URL` 同时给出才走真实上游 |
| `CRM_BASE_URL` | 空 | 同上 |
| `INTERNAL_SERVICE_TOKEN` | 空 | 服务间令牌，走 `X-Service-Token` |
| `INTEGRATION_TIMEOUT_SECONDS` | 2.0 | 连接/读取超时 |
| `INTEGRATION_MAX_RETRIES` | 2 | 仅对连接错误、超时、429/5xx 重试，指数退避 |
| `PAST_STATS_WINDOW_MONTHS` | 6 | 历史统计窗口（以活动 `start_at` 为基准回退，保证样例可复现） |

CRM 契约里**没有企业名单**：接口只返回行业名与企业数。接口桩额外返回 `company_names`，
只用于"输出里不得出现会员企业名"的越界扫描；真实联调时该字段不参与任何变量。

## 验收标准对照

| 验收原文 | 交付物 | 用例名 | 断言 | 复跑命令 |
| --- | --- | --- | --- | --- |
| 1. 活动缺少场地与嘉宾时，对应变量为「待确认」且 missing_fields 含这两项（单元测试） | `app/event_context/builder.py` 的 `_assemble` / `_speakers` | `test_missing_venue_and_speakers_fall_back_to_pending` | `evt_1002` 的 `venue_name`、`speakers` 均为「待确认」，`missing_fields` 含 `venue_name` 与 `speakers` | `python -m pytest tests/test_ac1_missing_venue_and_speakers.py` |
| 2. 输出变量中不含任何会员企业名称（单元测试断言） | `app/event_context/guard.py` + `_target_industries` 只取行业分布 | `test_output_variables_contain_no_member_company_names` | 3 组输出的 JSON 里不含 CRM 中任一企业全名及其核心名；`target_industries` 只有 `industry`/`company_count` | `python -m pytest tests/test_ac2_no_member_company_names.py` |
| 3. fee_text 与票务配置格式化结果逐字一致（单元测试） | `app/event_context/formatting.py` 的 `format_fee_text` + builder 的 `_fee_text` 透传 | `test_fee_text_equals_ticket_config_formatting` | 输出与 `format_fee_text(config)`、票务下发的 `fee_text` 三者完全相等；另有用例证明不会按档位金额重算 | `python -m pytest tests/test_ac3_fee_text_verbatim.py` |
| 4. 3 组虚构样例的输出变量文件存在于仓库中 | `samples/evt_1001.context.json`、`evt_1002`、`evt_1003` | `test_three_sample_output_files_exist` | 恰好 3 个 `*.context.json`，变量齐全，且与组装器当前输出逐字段一致 | `python -m pytest tests/test_ac4_sample_files.py` |

## 样例

| 输入（fixtures/events） | 场景 | 输出变量 | 覆盖点 |
| --- | --- | --- | --- |
| `evt-1001-salon.json` | 会员沙龙，数据齐全 | `samples/evt_1001.context.json` | 完整路径、3 位嘉宾、4 类行业、近 6 个月 4 场统计 |
| `evt-1002-roadshow.json` | 路演，未定场地、未定嘉宾 | `samples/evt_1002.context.json` | 验收 1：`venue_name` / `speakers` 为「待确认」并进 missing_fields |
| `evt-1003-closed-door.json` | 资源对接闭门会，未定名额、票务未配置、无同类型历史 | `samples/evt_1003.context.json` | `capacity` / `fee_text` / `past_stats` 同时缺失，费用不会被臆造成 0 元或"免费" |

`fixtures/event_history.json` 里有 6 月旧场次、软删除记录、缺到场数的记录、另一个 org 的记录，
用来证明统计窗口与过滤条件（见 `test_past_stats_window_excludes_old_deleted_other_org_and_incomplete`）。

三组样例的 `event_id`、输入文件与输出文件一一对应：

| event_id | 输入 | 输出 |
| --- | --- | --- |
| `evt_1001` | `fixtures/events/evt-1001-salon.json` | `samples/evt_1001.context.json` |
| `evt_1002` | `fixtures/events/evt-1002-roadshow.json` | `samples/evt_1002.context.json` |
| `evt_1003` | `fixtures/events/evt-1003-closed-door.json` | `samples/evt_1003.context.json` |

缺失变量的类型是固定契约：`speakers`、`target_industries`、`past_stats` 在数据齐全时分别是
对象数组、对象数组、对象；缺失时统一降级为字符串「待确认」（不是 `null`、不是空数组）。
前端与模板侧用 `missing_fields` 判断类型分支，不要靠 `isinstance` 猜。

## 生产可行性

- **无状态、可多实例**：组装器不写库、不持有请求级状态，FastAPI 多副本水平扩容即可；
  同一 `event_id` 并发请求互不影响（只读上游，无共享可变状态）。
- **幂等与重试**：只读接口天然幂等；HTTP 客户端只对连接错误、超时、429/5xx 重试，
  指数退避（0.2s、0.4s），不做写补偿。前端重复拉取同一活动不会产生副作用。
- **超时与降级**：单次上游调用 2s 超时，最多 2 次重试；CRM 或历史接口失败时对应变量降级为
  「待确认」并在 `degraded_sources` 标注，模板侧仍可出稿；只有活动详情本身不可用才返回 502。
- **数据来源与租户隔离**：`org_id` / `site_id` 从活动记录带出，历史统计与 CRM 标签都按 `org_id`
  过滤；真实实现必须在 SQL 层带 `org_id` 条件与 `deleted_at IS NULL`，不能只在应用层过滤。
- **名单不出域**：输出走 Pydantic `extra="forbid"` + 变量白名单 + 企业名扫描，三道机械检查
  全部在进程内完成；日志只打 `event_id` 与字段名，不打变量值与企业名。
- **可观测**：建议按 `event_id` 记录耗时、`missing_fields` 命中数、`degraded_sources`；
  `missing_fields` 突增通常意味着上游字段改名，比 500 更早暴露问题。
- **容量**：单次组装固定 3 次上游读（活动详情、历史列表、CRM 标签），历史列表 `limit=200`，
  无 N+1；如需更高频调用，可按 `event_id` 做 30–60s 短缓存（费用与名额变化不敏感），
  缓存键必须含 `org_id`，避免跨租户串数据。

## 范围与边界

- 不做：活动的创建/编辑、报名写操作、费用计算与折扣、消息发送、提示词模板渲染（模板由后续工单提供，本单只供变量）。
- 不含：管理端 UI、数据库迁移、鉴权网关（沿用平台既有中间件）。
- 修改边界：上游字段改名或票务口径变化 → 先改 `app/integrations/*` 与 `templates.py`，
  再补一条用例；评审要求"变量新增必须同步 `guard.ALLOWED_VARIABLES` 与 `models.py`"。
- 数据：全部为虚构样例（企业名、人名、场地、金额均为编造），可直接用于演示与测试。

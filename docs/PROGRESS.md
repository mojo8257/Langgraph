# PROGRESS — 开发进度 / 历史记录 / 环境与验证证据（持续更新）

> 这份文档不仅记录“现在做到哪”，还要记录“过去怎么做到的、在什么环境里验证、关键证据是什么”。

---

## A) 环境信息（由用户维护；实现代理只能指导补充）
### A1. 本地环境
- OS：Windows（PowerShell）
- 项目路径：C:\work\lg-sandbox
- 运行方式：langgraph dev（本地开发 in-memory runtime）
- Studio：通过终端日志给出的 baseUrl 打开 LangSmith Studio 进行 Submit / interrupt / Resume 验证

### A2. 交互与验证方式
- 主要验证在 LangSmith Studio 完成：
  - New Thread：用于隔离 state（每次验证建议新建）
  - Submit：提交初始输入（可用表单或 View Raw JSON）
  - interrupt：出现 approval_request / manual_prompt 时，使用 JSON/YAML 在 Resume 框提交恢复 payload
- 注意：
  - Studio 页面中 “RAW” 可能只是查看原始数据的页面，不是 resume 输入模式；resume 输入以 JSON/YAML 下拉为准。

### A3. 本地线程/历史清理
- 用户观察到：旧 thread 在 Studio 中可继续跑（可能由于本地持久化/缓存机制）。
- 清理策略：如需彻底清理，停止服务后删除本地运行时数据目录（具体目录名以仓库实际情况为准；如需要可在后续补充确认）。

---

## B) 开发历史（按时间顺序，保留关键问题与解决方式）

### B1. 初始原型与导入问题（已解决）
- 现象：langgraph dev 加载 graph 报 ImportError / ModuleNotFoundError（相对导入、模块路径等）
- 处理方向：改为模块方式加载 graph（避免相对导入 “no known parent package”）
- 证据：用户终端日志显示 graph 加载报错与修复后进入 Studio

### B2. Step1：Approval Bus v1（已完成并验证）
目标：批量勾选审批 + low_risk 免审批但审计，支持 interrupt/resume。

关键实现点：
- pending_actions 拆分为 auto_actions / gated_actions，low_risk 自动执行，其余触发 approval_request interrupt。
- Resume payload 支持批量 approve/reject。
- 将拒绝原因固化为 execution_constraints。
- 修复点：request_approval 的 resume payload 解析必须鲁棒（Studio 可能包一层或传入格式差异），并且不应强依赖 batch_id 严格匹配；应以“本次 gated action_id 过滤”为准。

验证证据（用户已提供截图）：
- Approved Action Ids 非空
- Rejected 非空且带 reason
- Pending Actions 清空
- Execution Constraints 写入 reject reason

### B3. Step2：MANUAL v1（已完成并验证）
目标：自动进入（fail_streak>=5 或冲突），仅人工退出，且遵守治理约束。

关键实现点：
- 进入条件：fail_streak>=5 或 conflict 标记为真 → 自动进入 MANUAL。
- 退出方式：仅 manual_exit 可退出；退出时重置 fail_streak/冲突标记，避免立刻回跳。
- MANUAL 内动作：通过 manual_actions 产生动作列表，动作不绕过审批总线。

验证证据：
- 触发 MANUAL 成功进入 manual_prompt
- manual_exit 生效且不立即回跳
- manual_actions 后进入 approval_request 并可批量审批

### B4. 概念与路由不变量更新（新增记录，已落地并验证）
本次更新的核心理念：
- 人工介入（MANUAL）的意义是“下一步动作不确定，需要人工确认/决策”，因此进入 MANUAL 前不应产生“待审批动作”；
- 一旦产生待审批动作，就应该立即进入审批（批量勾选），而不是先进入/停留在 MANUAL。

落地为硬性不变量（已实现）：
- 不变量 A：进入 MANUAL 前不得生成待审批动作（进入时 pending_actions 必为空；触发判断必须发生在任何动作生成/推进之前）。
- 不变量 B：一旦存在 pending_actions，下一步必须先进入审批总线处理（approval_bus 永远优先于 manual）。
- 不变量 C：MANUAL 只负责决策与指挥；在 MANUAL 中产生 actions 后立即进入审批。
- 不变量 D：退出 MANUAL 后不得立刻因同一触发条件回跳（v1 采用 manual_exit 时重置 fail_streak/冲突标记）。

实现调整摘要：
- MainGraph 改为先 check_manual_trigger，再决定是否允许生成动作；避免“先生成 pending_actions 再进入 manual”的无效状态。
- route 优先级固定为：approval_bus > manual > action-generation（保证 pending_actions 必优先审批）。
- manual_exit 重置 fail_streak/冲突标记（避免退出后立刻被拉回）。

验证证据（用户确认“成功”）：
- 输入 fail_streak=5 时进入 MANUAL，且 pending_actions_count=0
- MANUAL 中提交 manual_actions 后进入 approval_request
- 审批后 pending_actions 清空、constraints/audit 正确更新


### B5. Step3-1：Execution 数据结构落地（已完成）
目标：为 ExecutionGraph v1 准备 Plan/Task/Verification 等字段与类型，不改动运行行为。

关键实现点：
- schemas/types.py 增加 Plan/Milestone/Task/ArtifactRef/VerificationResult 类型
- schemas/state.py 增加 plan/backlog/current_task_id/artifacts/last_verification 字段

验证证据：
- 仅静态修改，未运行 langgraph dev


### B6. Step3-2：Execution 节点骨架（已完成）
目标：新增执行节点占位实现，为 ExecutionGraph 接线做准备。

关键实现点：
- 新增 src/agent/nodes/execution.py（ExecutionPlanner/TaskSelector/ActionProposer/Verify/Replan 占位实现）

验证证据：
- 仅静态修改，未运行 langgraph dev


### B7. Step3-3：Execution 子图接入（已完成）
目标：新增 Execution 子图并接入主图默认执行路径。

关键实现点：
- 新增 src/agent/graphs/execution.py（执行循环子图骨架）
- main graph 接入 execution_graph，默认路径由 execution 驱动

验证证据：
- 仅静态修改，未运行 langgraph dev

### B8. 2026-02-06：完整开发方案文档（已完成）
目标：以 `docs/lang_graph_通用开发系统_需求+范式.txt` 为目标约束，产出完整开发方案，并在索引中登记。

关键实现点：
- 新增/重写 docs/PLAN_NEXT.md（完整开发方案，覆盖 SpecGraph + ExecutionGraph + 验证）
- INDEX.md 中登记新增文档

验证证据：
- 仅文档更新，未运行 langgraph dev

### B9. 2026-02-06：方案决策锁定（已完成）
目标：按用户指令锁定“复用现有代码 + LLM 占位 + 无样例先跑通图”的方案方向。

关键实现点：
- 更新 docs/PLAN_NEXT.md：从“关键决策点”改为“已确认决策”
- 调整阶段：加入“图跑通验证”，端到端样例暂缓

验证证据：
- 仅文档更新，未运行 langgraph dev

---

## C) 当前状态（最新）
- 当前阶段：Step3-3 已完成，进入 ExecutionGraph v1 的验证阶段
- 已完成：
  - Approval Bus v1：已验证通过
  - MANUAL v1：已验证通过（满足“不变量更新版”路由语义）
  - Step3-1：Execution 数据结构落地（plan/backlog/task/verification 等字段）
  - Step3-2：Execution 节点骨架（nodes/execution.py）
  - Step3-3：Execution 子图接入（graphs/execution.py + main 接入）
  - 文档：后续实现方案已生成（docs/PLAN_NEXT.md）
- 仍需完成：
  - Studio 验证：至少完成 1 个 task；拒绝动作触发 constraints -> replan

---

## D) 下一步实施计划（Step3：ExecutionGraph v1）
> 说明：Step3-1~3 已完成，当前进入验证阶段。

- 详细实施方案：见 /docs/PLAN_NEXT.md
- Studio 验证用例：
  - 正常推进：至少完成 1 个 task
  - 拒绝动作：constraints 写入 -> replan 插入/调整 task

---

## E) 关键提醒（供协作）
- 实现代理不运行命令；只给出可复制的操作步骤与预期结果。
- 不得在文档中记录任何密钥；如发现暴露必须提醒轮换。

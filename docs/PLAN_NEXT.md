# 完整开发方案（以 需求+范式 为目标）

本文以 `docs/lang_graph_通用开发系统_需求+范式.txt` 为最终目标约束，重新制定从“规格对齐”到“端到端可验证”的完整开发方案。目标是交付一个可运行、可审计、可中断/恢复、具备审批与人工介入治理的 LangGraph 通用开发系统。

## 总体目标（产品效果）
1. 全流程闭环：从 Intake → Clarify → Destination 冻结 → Paradigm 冻结 → Options/Choice → Execution（Plan→Task→Action→Verify→Replan）跑通至少 1 条完整路径。
2. 治理闭环：spec_write/repo_write/high_cost/irreversible 全部进入审批总线，低风险可自动但必审计。
3. MANUAL 语义严格：触发条件命中进入 MANUAL，退出仅 manual_exit；进入前 pending_actions 必为空。
4. Context Pack 生效：LLM 只接收最小充分上下文，不是全量 state。
5. 可验证：Studio 中完成核心用例验证并记录证据。

## 已确认决策（2026-02-06）
1. 尽可能复用现有代码，采用“最小改动对齐规范 v1”的结构策略。
2. LLM 先占位跑通流程，Context Pack 机制先定义结构后接入。
3. 暂无端到端样例，当前优先保证图逻辑跑通；样例阶段暂缓。

## 阶段化计划

**阶段 0 — 规范对齐与基线确认**  
目标：统一对“当前代码结构 vs 规范 v1”差异的认知。  
工作项：  
1. 盘点 state 字段与规范 v1 的差距，明确映射策略与过渡期字段命名。  
2. 确认路由不变量 A–D 在主图与 MANUAL/ApprovalBus 的语义一致性。  
验收：  
1. 形成“字段映射与迁移策略”结论，并写入文档或注释约定。  

**阶段 1 — State Schema v1 与类型对齐**  
目标：让 state/types 与规范 v1 的字段级定义一致，并能被节点读写。  
工作项：  
1. 在 `state.py` 与 `types.py` 中补齐 Execution/Governance/Snapshots/ChangeLog/Audit 等核心字段。  
2. 明确 `backlog/tasks`、`constraints`、`verification` 等字段的单一权威入口。  
验收：  
1. State 类型与节点读写一致，无“孤岛字段”。  

**阶段 2 — Approval Bus 与 MANUAL 巩固**  
目标：确保治理与人工介入的约束落地，且与不变量一致。  
工作项：  
1. ApprovalBus 完整支持 batch approve/reject、低风险自动执行与审计。  
2. MANUAL 进入/退出规则与 pending_actions 优先级不违反 A–D 不变量。  
验收：  
1. pending_actions 非空必进入审批；进入 MANUAL 前 pending_actions 必为空。  

**阶段 3 — SpecGraph 全流程落地**  
目标：实现 Clarify → Destination → Paradigm → Options/Choice 的确认流程。  
工作项：  
1. Clarify Loop：问题生成、回答合并、冻结条件判断。  
2. Destination/Paradigm/Choice 的 spec_write 必经审批总线。  
3. Options 生成对比矩阵并支持用户选择。  
验收：  
1. Studio 中可完成至少一次完整 Spec 流程，并生成版本化 spec。  

**阶段 4 — Context Pack 机制**  
目标：LLM 仅接收与当前任务相关的最小上下文。  
工作项：  
1. 定义 Context Pack 结构与拼装策略。  
2. 在 LLM 节点接入 Context Pack，避免直接全量 state。  
验收：  
1. 任一 LLM 节点调用时能看到 Context Pack，并包含约束与证据片段。  

**阶段 5 — ExecutionGraph v1 完整闭环**  
目标：实现 Plan→Task→Action→Verify→Replan 与冲突检测。  
工作项：  
1. Planner 生成 plan + backlog，TaskSelector 按约束与依赖选任务。  
2. ActionProposer 生成动作，进入审批总线。  
3. Verify 根据 approve/reject 更新任务状态与 verification。  
4. Replan 在约束变化或失败积累时调整 backlog。  
5. DetectConflict 触发 MANUAL。  
验收：  
1. 完成 1 个 task 的闭环。  
2. 拒绝动作触发 constraints 与 replan。  
3. fail_streak>=5 或冲突触发 MANUAL。  

**阶段 6 — 图跑通验证（无端到端样例）**  
目标：在无样例条件下验证主图/子图可运行、可中断/恢复。  
工作项：  
1. 用最小输入触发 SpecGraph 与 ExecutionGraph 流转。  
2. 覆盖审批总线、MANUAL 进入/退出、拒绝→约束→Replan 的路径。  
验收：  
1. Studio 中完成核心用例验证并记录证据。  

**阶段 7 — 端到端验证样例（暂缓）**  
目标：用固定样例需求跑完 A–E 交付物闭环。  
说明：待样例需求确定后启动。  

**阶段 8 — 文档与证据归档**  
目标：确保进度、索引与验证证据可追溯。  
工作项：  
1. 更新 `docs/PROGRESS.md`：记录每个阶段的完成情况与验证证据。  
2. 更新 `docs/INDEX.md`：登记新增文档或结构变更。  
验收：  
1. 文档与代码状态一致，具备可审计的执行记录。  

## 验收总清单（最终）
1. 全流程闭环：SpecGraph + ExecutionGraph 跑通，并能在 Studio 验证。  
2. 治理闭环：审批与审计覆盖所有副作用动作。  
3. MANUAL 语义与不变量 A–D 通过验证。  
4. Context Pack 可用且替代全量 state 输入。  
5. 图跑通验证完成并有证据记录。  
6. 端到端样例输出 A–E 交付物（暂缓，待样例提供）。  

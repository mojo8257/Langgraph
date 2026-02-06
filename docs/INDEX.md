# INDEX — 项目与文档总目录（权威索引）

## 1) 本项目是什么
- 目标：实现一个 LangGraph “通用开发系统”工作流：从需求出发，经澄清与冻结、通用范式（语义契约）、多方案选择，到执行阶段 Plan→Task→Action + Replan，并具备治理（审批总线）与人工介入（MANUAL）。
- 本索引的职责：告诉你“该读什么文档、在哪个文件改什么代码、当前系统由哪些子系统组成”。

## 2) 文档目录（所有指导性文档都必须在此列出）
### 2.1 核心规格文档（权威来源）
> 这两份是系统的“设计合同”。实现与行为必须服从它们。  
1) 需求与范式确认版（已确认要点）
- 路径：C:\work\lg-sandbox\docs\lang_graph_通用开发系统_需求+范式.txt

2) State + Graph v1 规格（字段级 State + 节点级 Graph）
- 路径：C:\work\lg-sandbox\docs\lang_graph_通用开发系统规格_v_1_（state_graph）.txt

### 2.2 实施与协作文档（工作流）
3) Codex 行为规则（Codex 必须先读并遵守）
- 文件：/docs/INDEX_CODEX.md
- 作用：规定 Codex 的读文档顺序、工作方式、文档更新要求、安全边界与验证协作方式。

4) 开发进度与运行记录（持续更新）
- 文件：/docs/PROGRESS.md
- 作用：记录从零到现在的开发历程、关键决策、验证证据、环境细节、当前阶段与下一步任务。

5) 后续实现方案（ExecutionGraph v1 完成与验证）
- 文件：/docs/PLAN_NEXT.md
- 作用：在当前实现基础上给出后续执行计划、步骤与验收要点。

> 其他文档（如果未来新增）必须在此目录注册，并注明用途与读取顺序。

## 3) 运行与调试入口（高层定位）
- 启动方式：用户在项目根目录运行 `langgraph dev`，从终端日志获取 Studio baseUrl。
- 交互方式：主要通过 Studio 的 Submit / interrupt / Resume 完成验证；后续将自建前端。
- Graph 入口：由 langgraph.json 指向模块导入（例如 src.agent.graph:graph）；以“模块方式加载”避免相对导入错误。

## 4) 代码结构索引（按职责；如变更必须同步更新）
> 以下为建议结构；实际以仓库为准。  
- src/agent/graph.py
  - 入口：对外暴露变量 `graph`
- src/agent/graphs/
  - main.py：主路由/全局拦截器（MANUAL/Approval/Execution 的调度；遵守核心规格约束）
  - approval_bus.py：审批总线子图
  - manual.py：人工介入子图
  - execution.py：执行循环子图（Plan→Task→Action + Replan）
- src/agent/nodes/
  - approval_bus.py：动作拆分、interrupt、批准/拒绝解析、执行、审计、约束固化
  - manual.py：manual_prompt interrupt、manual_exit、manual_actions 注入 pending_actions
  - execution.py：ExecutionPlanner / TaskSelector / ActionProposer / Verify / Replan
- src/agent/schemas/
  - state.py：DevState（含审批/人工介入/执行相关字段）
  - types.py：Action、ApprovalDecision、Snapshots 等类型
- src/agent/policies/
  - policy.py：low_risk 判定与 needs_human_approval 策略

## 5) 阅读顺序建议
- 新接手（人或 Codex）：
  1) INDEX.md
  2) PROGRESS.md
  3) 两份核心规格文档
  4) 再去看代码结构对应文件

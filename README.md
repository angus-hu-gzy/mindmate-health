# MindMate — 面向大学生的 AI 身心健康与生活成长伙伴

> 阶段 1～4 的核心实现已全部接入：Garmin 导入、数据完整度、今日状态、用户反馈、身心趋势分析、规则建议及可选 LLM 辅助、兴趣探索与亲和度演化、成长周报与活动关联分析。

## 目录结构

- `backend/`：Python FastAPI 后端服务、SQLAlchemy 模型、Alembic 数据库迁移、pytest 测试
- `frontend/`：Vue 3 + Vite + Tailwind CSS + ECharts 移动端优先前端

## 阶段 2 功能

- Garmin Connect 导出文件导入：支持 UDS JSON、睡眠 JSON、活动 CSV 与 ZIP 导出包；提供重复数据跳过、同日指标合并、字段校验和批次结果。
- 今日状态：`GET /api/v1/status/today` 汇总穿戴指标、缺失字段、近期采样、活动、主观打卡及数据完整度；只有真实穿戴数据参与个人 7 日基线。
- 手动记录：`POST /api/v1/activities` 记录活动，`POST /api/v1/checkins` 记录精力、心情与紧绷感；记录按用户隔离并支持活动幂等键。
- 演示数据：`POST /api/v1/demo/seed` 加载明确标记的演示数据，`DELETE /api/v1/demo/clear` 只清理演示记录。
- 前端「今日状态」提供数据完整度提示、穿戴指标、趋势图、主观打卡和手动活动时间线；「设置与数据」页提供 Garmin 文件导入及演示数据管理。
- 建议引擎：使用真实穿戴数据的 14 日窗口和主观打卡/活动统计；数据不足时隐藏生理趋势并退回本地规则。演示数据不会进入分析。
- LLM 辅助：可通过 `LLM_BASE_URL`、`LLM_MODEL`、`LLM_API_KEY`、`LLM_TIMEOUT_SECONDS` 配置 OpenAI Chat Completions 兼容服务。仅在用户开启 AI、非静默时段且已配置 Key 时调用；仅发送脱敏结构化统计及必要建议偏好，不发送身份、备注、标签、原始载荷或密钥。
- 建议闭环：`POST /api/v1/recommendations/generate` 生成建议；`POST /api/v1/recommendations/{id}/decision` 接受、修改或拒绝；`POST /api/v1/feedback` 保存行动后的主观反馈。
- 偏好设置支持 AI 授权、沟通风格、静默时间、屏蔽建议类型与偏好时长。
- 当前文件导入器支持 `.json`、`.csv` 和 `.zip` 中识别的 JSON/活动 CSV；Garmin 官方还提供 Wellness `.FIT` 导出，本项目尚未解析 FIT。Garmin Personal API 端点当前只验证 token 响应结构，不执行健康数据同步。

## 阶段 4 功能

- 兴趣探索：`GET/POST/PATCH/DELETE /api/v1/interests` 管理兴趣清单，`POST /api/v1/interests/{id}/try` 记录单次体验（快乐感、投入感、恢复感、复试意愿）并动态演化亲和度，`GET /api/v1/interests/suggestions` 结合亲和度与近期主观状态生成推荐。
- 成长报告：`GET /api/v1/reports/weekly?days=7|14|30` 聚合睡眠、压力、心率、步数、主观心情与精力趋势，并按活动类型对比同日情绪关联与兴趣亲和度排行；真实数据优先，无真实数据时自动回退并明确标注为演示数据。
- 前端体验：完成「兴趣探索」与「成长报告」（ECharts 双轴趋势图与关联分析），并在首页新增「一键体验演示模式」方便快速预览完整功能。

## 多设备协同、可解释评估与反馈学习闭环

- 建议反馈学习闭环：`POST /api/v1/recommendations/generate` 支持可选 `available_minutes` 适配当前可支配时间，综合近期穿戴指标、主观打卡、兴趣亲和度与近 30 天历史接受/拒绝及行动反馈（自动降低多次拒绝或低愉悦类别优先级、优先推荐正向反馈类别与高亲和兴趣）；接受/修改建议自动创建 `ActionRecord`，提交反馈自动标记行动完成并联动演化关联兴趣亲和度。
- 可解释身心状态评估与体成分实测：`GET /api/v1/status/today` 输出 4 维度透明加权身心状态评分（缺失维度自动剔除并归一化重加权，不伪造数据）；`POST/GET /api/v1/body-measurements` 按实际测量时间记录体重与体脂。
- 报告样本量诚实度与验证指标：`GET /api/v1/reports/weekly` 为活动情绪关联标注 `sample_days` 与 `confidence`（样本少于 3 天明确提示低置信度），并返回建议采纳率、反馈完成率、平均快乐/投入评分与已完成行动数。
- 自然语言轻对话与中文语音播报：`POST /api/v1/companion/chat` 支持手机文本与耳机简短陪伴（`earphone_brief`），`POST /api/v1/companion/tts` 提供微软中文神经网络语音合成（含 Windows 本地 SAPI 离线兜底）。
- 智能手表快捷入口：顶部栏内置圆形表盘交互模拟器，支持抬腕速览身体电量/心率/睡眠、3 秒快捷情绪打卡（实时同步至手机端）与一键触发耳机简短陪伴。

## 快速运行

### 1. 启动后端

```powershell
cd backend
copy .env.example .env
.\.venv\Scripts\activate
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

访问 API 文档：http://127.0.0.1:8000/docs

### 2. 运行后端测试

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### 3. 启动前端（可选联调）

```powershell
cd frontend
copy .env.example .env
npm.cmd install
npm.cmd run dev
```

访问前端页面：http://127.0.0.1:5173

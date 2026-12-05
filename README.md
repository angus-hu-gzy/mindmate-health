# MindMate — 面向大学生的 AI 身心健康与生活成长伙伴

> 当前处于 **阶段 1（工程骨架、数据库模型与迁移、身份认证、偏好与数据主权）**。

## 目录结构

- `backend/`：Python FastAPI 后端服务、SQLAlchemy 模型、Alembic 数据库迁移、pytest 测试
- `frontend/`：Vue 3 + Vite + Tailwind CSS + ECharts 移动端优先前端

## 快速运行（阶段 1）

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

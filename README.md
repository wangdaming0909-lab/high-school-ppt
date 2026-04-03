# 高中智能课件生成（大模型驱动）

教师在前端选择**科目、阶段、基础类型**，可选上传**教案**（PDF / Word / HTML / 文本），选择**大模型服务商与模型名**后，后端会：

1. 抽取教案正文（若有）；
2. **调用真实大模型 API**，让其输出结构化 JSON（标题 + 多页要点 + 讲稿备注）；
3. 用 `python-pptx` 将模型输出组装为可下载的 **`.pptx`**。

未上传教案时，提示词会要求模型按 **「导—思—议—展—评」** 五环（导入 → 思考探究 → 议学 → 展示 → 评价）组织课件，且不编造具体知识点条文。

## 运行方式

### 1. 配置密钥

```text
cd backend
copy .env.example .env
```

编辑 `backend/.env`。**默认**走通义千问（百炼 OpenAI 兼容），需配置：

- `DASHSCOPE_API_KEY` — 阿里云百炼 / 通义（界面默认选此项，模型默认 `qwen-plus`）

其他厂商（按需填写）：

- `OPENAI_API_KEY` — OpenAI 官方  
- `DEEPSEEK_API_KEY` — DeepSeek  
- `ANTHROPIC_API_KEY` — Claude  
- `CUSTOM_API_BASE` + `CUSTOM_API_KEY` — 任意 OpenAI 兼容网关  

### 2. 启动后端

**本项目后端固定用 8010 端口**（前端代理已指向该端口），避免和你其它占用了 **8000** 的项目冲突。

**推荐（避免进错目录）**：在资源管理器中打开 `d:\test6.0\backend`，双击 **`run.bat`**，或在 PowerShell 里执行：

```powershell
d:\test6.0\backend\run.ps1
```

脚本会自动 `cd` 到 `backend` 再启动，不会出现 `No module named 'app'`（在 `test4.0` 等其它文件夹里手动敲命令就会报这个错）。

---

手动启动时，**必须先**进入 `test6.0\backend`（不是 `test4.0`）：

```powershell
cd d:\test6.0\backend
```

若提示找不到 `.venv`，先创建并装依赖（只需做一次）：

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

启动：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

若你**必须在其它目录**执行，可指定应用目录（需把路径改成你的 `backend` 真实路径）：

```powershell
d:\test6.0\backend\.venv\Scripts\uvicorn.exe app.main:app --app-dir d:\test6.0\backend --reload --host 127.0.0.1 --port 8010
```

在浏览器打开 **http://127.0.0.1:8010/** ，若看到 JSON 里带有 `高中课件生成 API（test6.0）`，说明当前跑的是本项目后端，不是旧项目。

### 3. 启动前端

```powershell
cd frontend
npm run dev
```

浏览器打开 `http://localhost:5173`，填写表单后点击生成；成功时会自动下载 PPTX。

### 排错：Internal Server Error

多半是 **Vite 代理到的不是本项目 API**（例如 8000 上还在跑旧网站）。请确认：先停掉旧进程，再按上面命令在 **8010** 启动本后端；或在前端目录新建 `.env`，写入 `VITE_API_PROXY=http://127.0.0.1:你的端口` 后重启 `npm run dev`。

## 项目结构

- `backend/app/main.py` — 上传、`/api/generate`  
- `backend/app/services/extract.py` — PDF / DOCX / HTML 文本抽取  
- `backend/app/services/llm_client.py` — 多厂商 HTTP 调用与提示词（含无教案时的「导思议展评」说明）  
- `backend/app/services/pptx_build.py` — 将模型 JSON 转为幻灯片文件  
- `frontend/src/App.tsx` — 表单与下载逻辑  

## 说明

- API Key 放在服务端 `.env`，**不要**写进前端代码。界面上只选择厂商与模型名。  
- 老版 Word `.doc` 需先另存为 `.docx`。  
- 单次上传上限 15MB；教案正文传入模型前会截断至约 2.4 万字符以防超长。  

## 发布到 GitHub

仓库根目录已配置 `.gitignore`（忽略 `backend/.venv`、`node_modules`、`.env`、生成的 `.pptx` 等），**请勿**把含 API Key 的 `backend/.env` 提交上去。

1. 在 [GitHub](https://github.com) 新建 **Public** 空仓库（不要勾选自动添加 README）。
2. 在本机项目根目录 `test6.0` 下执行（将 `你的用户名/仓库名` 换成你的）：

```powershell
cd d:\test6.0
git init
git branch -M main
git add .
git status
git commit -m "chore: initial commit"
git remote add origin https://github.com/你的用户名/仓库名.git
git push -u origin main
```

3. 若 `git push` 要求登录：按提示用浏览器授权，或到 GitHub **Settings → Developer settings → Personal access tokens** 创建 token，密码处粘贴 token。

克隆仓库的人需要：复制 `backend/.env.example` 为 `backend/.env` 并自行填写密钥；在 `backend` 建虚拟环境安装依赖，在 `frontend` 执行 `npm install`（见上文「运行方式」）。

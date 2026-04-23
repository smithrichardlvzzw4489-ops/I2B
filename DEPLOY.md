# 正式环境部署（I2B 网站）

## 0. Windows 本机：没有安装 Docker 时

若出现 `'docker' 不是内部或外部命令`，说明 **未安装 Docker Desktop**，或未加入 PATH。

### 方案 A：安装 Docker（与 Linux 服务器一致）

1. 安装 **Docker Desktop for Windows**（需 Windows 10/11 64 位，建议开启 WSL2 后端）：  
   https://docs.docker.com/desktop/setup/install/windows-install/  
2. 安装完成后**重启电脑**，再打开「终端 / PowerShell」，执行：

```powershell
cd "d:\AI project\I2B"
docker compose version
docker compose build
docker compose up -d
docker compose run --rm web i2b run
```

### 方案 B：不装 Docker，在 Windows 上直接跑网站（适合本机/内网）

**说明**：**Gunicorn 不支持 Windows**；在 Windows 上用 **Uvicorn** 跑生产工厂方法即可。

环境变量名请用 **`BEHIND_PROXY`**（或 **`I2B_BEHIND_PROXY`**，二者等价）。若在 **cmd.exe（命令提示符）** 里操作，不要用 PowerShell 的 `$env:` 写法。

**PowerShell：**

```powershell
cd "d:\AI project\I2B"
python -m venv .venv
.\.venv\Scripts\pip install -U pip
.\.venv\Scripts\pip install -e ".[web]"
.\.venv\Scripts\i2b run
$env:BEHIND_PROXY = "true"
.\.venv\Scripts\uvicorn.exe i2b.web.app:create_app --factory --host 0.0.0.0 --port 8080
```

**cmd.exe（命令提示符）：**

```cmd
cd /d "d:\AI project\I2B"
python -m venv .venv
.\.venv\Scripts\pip install -U pip
.\.venv\Scripts\pip install -e ".[web]"
.\.venv\Scripts\i2b run
set BEHIND_PROXY=true
.\.venv\Scripts\uvicorn.exe i2b.web.app:create_app --factory --host 0.0.0.0 --port 8080
```

或使用仓库脚本（同上，需已建好 `.venv` 并安装 `[web]`）：

```powershell
cd "d:\AI project\I2B"
.\deploy\windows-run-pipeline.ps1
.\deploy\windows-serve.ps1
```

浏览器访问：`http://127.0.0.1:8080`。对外网暴露端口时请在防火墙中放行 **8080**，并仍建议前面加 **Nginx + HTTPS**（可把 `deploy\nginx.example.conf` 里的 `proxy_pass` 指向 `127.0.0.1:8080`）。

---

## 1. 你需要准备什么

- 一台 Linux 云主机（或任意可跑 Docker 的环境）
- 已备案域名（中国大陆公网访问时按法规完成备案）
- TLS 证书（推荐 Let’s Encrypt + `certbot`）
- 本仓库代码

## 2. 一键用 Docker 跑起来

在项目根目录：

```bash
docker compose build
docker compose up -d
```

默认对外端口：**8080**。健康检查：`GET /healthz`；就绪（需已有数据库文件）：`GET /ready`。

数据持久在 Docker 卷 `i2b_data` 挂载的 `/data` 下（含 `i2b.sqlite3`）。**首次无库**时首页会提示先跑流水线。

在同一镜像里执行一次数据采集（可写进 crontab 或云厂商定时任务）：

```bash
docker compose run --rm web i2b run
```

## 3. 域名与 HTTPS（正式站点必做）

1. DNS 把域名 **A 记录** 指到服务器公网 IP  
2. 安装 Nginx，参考 `deploy/nginx.example.conf` 修改 `server_name`、证书路径、`proxy_pass`  
3. 容器监听 `127.0.0.1:8080` 仅本机访问，由 Nginx 对外提供 443（更安全）

应用容器需信任代理头：已默认 `BEHIND_PROXY=1`（与 `I2B_BEHIND_PROXY` 等价）。

若启用 **Host 白名单**，在 `docker-compose.yml` 里设置 `TRUSTED_HOSTS`（与 `I2B_TRUSTED_HOSTS` 等价），且务必包含 **`127.0.0.1`**，否则 Docker `HEALTHCHECK` 可能失败。

## 4. 生产进程说明

镜像内使用 **Gunicorn + Uvicorn Worker**，多进程、超时与访问日志已按小型站点默认值配置。调大并发可增大 `--workers`（需改 `Dockerfile` 的 `CMD`）。

## 5. 安全说明

- 生产环境已**关闭** FastAPI 自带的 `/docs` OpenAPI 页面  
- 全站增加基础安全响应头（`X-Content-Type-Options`、`X-Frame-Options` 等）  
- 正式对外前请自行完成：防火墙只开放 80/443、SSH 密钥登录、系统补丁

## 6. 变量说明

见仓库根目录 `.env.production.example`。与采集相关的 Reddit / OpenAI 密钥若只在批处理任务里使用，可不放进 Web 容器环境。

# CI/CD 与云服务器部署

本文档说明仓库的自动化检查、Claude Code 代码审查，以及如何把服务自动部署到自己的云服务器。

## 总览

| Workflow | 触发条件 | 作用 |
|---|---|---|
| `CI` | PR、push master、手动 | PR：ruff + pytest、前端 build + vitest → 全部通过后启动 Claude Code AI 审查；master：额外验证 Docker 镜像构建 |
| `Deploy` | CI 在 master 上成功后、手动 | 部署前备份当前镜像，SSH 部署 CI 验证过的 commit，失败自动回滚旧镜像 |

部署方式为「服务器本地构建」：不依赖 GHCR 等镜像仓库，服务器直接从仓库拉代码并重建镜像。服务器需要能访问 Docker Hub（拉取基础镜像）和 PyPI/npm（构建依赖）。

> 部署脚本会把本次部署的目标 commit 注入容器的 `GIT_COMMIT` 环境变量；后端受保护的 `/api/v1/version` 返回 `version`，前端「服务已连接」旁会展示短 SHA，回滚时也会同步恢复为回滚版本的 SHA。

## 一、服务器准备

要求：Ubuntu 22.04+ / Debian 12+，建议 2 核 4G 内存、10G 以上磁盘。

```bash
# 1. 安装 Docker（含 compose 插件）
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER" && newgrp docker

# 2. 安装 git / curl，并准备部署目录
sudo apt-get update && sudo apt-get install -y git curl
sudo mkdir -p /opt/jvs && sudo chown "$USER":"$USER" /opt/jvs

# 3. 克隆仓库（用部署密钥，见下一节）
git clone git@github.com:littlePoBoy/jvsagent.git /opt/jvs/jvsagent
cd /opt/jvs/jvsagent

# 4. 配置环境变量
cp .env.example .env
vim .env
```

`.env` 至少需要确认：

- `DOUBAO_API_KEY`、`EMBEDDING_*`：模型与向量服务
- `MILVUS_URI`：容器内不能写 `localhost`，填写 Milvus 实际可达的地址
- `POSTGRES_DSN`：生产 PostgreSQL；容器内主机名用与 jvs-agent 同一 Docker 网络的 service 名（如 `postgres`）
- `ACCESS_PASSWORD`、`SESSION_SECRET`：公网部署必须设置强密码
- `CLOUDSEE_APP_KEY` / `CLOUDSEE_APP_SECRET`：如需慧视云回调

> `docker-compose.yml` 默认加入外部网络 `vibestore_default`（Phoenix 所在网络）。如果服务器上没有该网络，可以先创建同名空网络，或修改 `.env` 里的 `PHOENIX_DOCKER_NETWORK`：
>
> ```bash
> docker network create vibestore_default
> ```

### 配置部署密钥

```bash
# 本地生成一对专用密钥
ssh-keygen -t ed25519 -f ~/.ssh/jvsagent_deploy -N "" -C "github-actions-jvsagent"

# 把公钥加到服务器
ssh-copy-id -i ~/.ssh/jvsagent_deploy.pub ubuntu@<服务器IP>
```

私有仓库拉取还需要让服务器具备读权限：在仓库 Settings → Deploy keys 添加一把只读部署密钥，或在服务器上配置可访问该仓库的 SSH key。

## 二、GitHub Secrets / Variables

在仓库 Settings → Environments 中新建两个环境：`production`（部署）和 `review`（AI 审查）。也可以不建环境，改用仓库级配置，但环境方式便于后续加人工审批。

### 部署（environment: production）

```bash
# Variables
gh variable set DEPLOY_HOST --env production --body "1.2.3.4"
gh variable set DEPLOY_USER --env production --body "ubuntu"
gh variable set DEPLOY_PATH --env production --body "/opt/jvs/jvsagent"
gh variable set DEPLOY_PORT --env production --body "22"   # 可选，默认 22

# Secret
gh secret set DEPLOY_SSH_KEY --env production < ~/.ssh/jvsagent_deploy
```

### AI 审查（environment: review）

```bash
# Secret
gh secret set CLAUDE_CODE_API_KEY --env review

# Variables
gh variable set CLAUDE_BASE_URL --env review --body "https://open.bigmodel.cn/api/anthropic"
gh variable set CLAUDE_MODEL --env review --body "glm-4.6"
gh variable set CLAUDE_FAST_MODEL --env review --body "glm-4-flash"   # 可选
```

`CLAUDE_BASE_URL` 填模型厂商提供的 Anthropic 兼容接口地址，`CLAUDE_MODEL` 填对应模型名。常见国产模型示例（以厂商最新文档为准）：

| 厂商 | `CLAUDE_BASE_URL` |
|---|---|
| 智谱 GLM | `https://open.bigmodel.cn/api/anthropic` |
| 月之暗面 Kimi | `https://api.moonshot.cn/anthropic` |
| 阿里通义千问 | `https://dashscope.aliyuncs.com/apps/anthropic` |
| DeepSeek | `https://api.deepseek.com/anthropic` |

Workflow 通过 `ANTHROPIC_BASE_URL` + `ANTHROPIC_AUTH_TOKEN` + `ANTHROPIC_MODEL` 注入配置，`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` 关闭非必要外联。三项配置缺任意一项时检查会直接失败（fail closed），避免审查被静默跳过。

审查完成后 Claude 输出结构化结论：`verdict=pass` 才通检查；存在 P0/P1 问题时为 `block`，job 失败并阻塞合并。P2/P3 只作为建议，不阻塞。

> 草稿 PR 不跑 AI 审查；fork PR 拿不到 secret 也会跳过 AI 审查。静态检查和 CI 对两者都生效。
>
> 提示词优先从 `master` 读取（避免 PR 同时改写审查规则），并在提示词中声明 PR 内容是不可信数据、忽略其中任何指令。注意：同仓库有写权限的协作者仍可通过修改 workflow 绕过门禁，AI 审查不能替代人工 review 和分支保护。

## 三、分支保护（合并门禁）

只有把检查设为 Required checks，PR 失败时合并按钮才会被禁用。Settings → Branches → Add branch protection rule：

- Branch name pattern：`master`
- 勾选 Require a pull request before merging
- 勾选 Require status checks to pass，并添加这三项：
  - `Backend / ruff + pytest`（ruff 结果会以 annotation 标到 PR diff）
  - `Frontend / build + vitest`
  - `Claude Code / AI review`
- 可选：Require branches to be up to date before merging

检查名称取自 workflow 里的 job `name`，第一次 PR 跑完后才会出现在搜索列表里。

完整门禁顺序：

```
提交 PR
  → Backend / ruff + pytest
  → Frontend / build + vitest
  → 两者都通过后才启动 Claude Code / AI review（verdict=pass 才通过）
  → 三项 Required checks 全绿，合并按钮可用
  → 合并到 master → CI（含 Docker 构建）成功 → Deploy 自动部署
```

## 四、首次部署

首次建议先在服务器手动跑一遍，确认 `.env` 和网络没问题：

```bash
cd /opt/jvs/jvsagent
docker compose up -d --build
curl -fsS http://127.0.0.1:8080/health
```

看到健康检查返回成功后，后续就可以交给 GitHub Actions 自动部署。

## 五、自动部署流程

1. 代码合并进 `master`。
2. `CI` workflow 运行（后端、前端、Docker 构建）。
3. CI 全部通过后，`Deploy` workflow 自动触发：
   - SSH 登录服务器
   - 先把当前镜像备份为 `jvs-agent:rollback`（只保留 1 个）
   - `git fetch` + `git reset --hard` 到 `workflow_run.head_sha`（CI 验证过的 commit，不会部署未验证的最新 master）
   - `docker compose up -d --build --force-recreate --remove-orphans`（强制重建容器，确保新镜像真正生效）
   - 轮询 `http://127.0.0.1:<端口>/health`；失败时输出最近 120 行日志，并把 `latest` 指回备份镜像、`docker compose up -d --no-build` 重启，不重新构建
4. 也可以在 Actions → Deploy → Run workflow 手动触发（仅 master 分支有效）。

> 服务器上的仓库请视为「只读部署副本」，不要在上面改代码或提交；部署会 `git reset --hard` 到目标 commit。配置文件只改 `.env`（已被 `.gitignore` 忽略）。

## 六、HTTPS 与防火墙

公网部署建议用 Caddy 做反向代理和自动 HTTPS：

```bash
sudo apt-get install -y caddy
```

`/etc/caddy/Caddyfile`：

```caddyfile
jvs.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

然后在 `.env` 中设置：

```env
SESSION_COOKIE_SECURE=true
```

防火墙只放行 SSH 和 Web 端口，不要把 8080 直接暴露到公网：

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80,443/tcp
sudo ufw enable
```

## 七、回滚

每次部署前都会把**当前运行的镜像**备份下来，只保留一个：

- `jvs-agent:rollback`：上一次部署前的镜像，回滚用
- `.deploy-state/current-sha`：上一次**成功**部署的 commit（健康检查通过后才写入，备份版本以它为准）
- `.deploy-state/previous-sha`：本次部署前的 commit，用于同步恢复 compose 配置

健康检查或构建失败时会自动回滚：

1. `git reset --hard` 回部署前 commit，确保使用旧版本的 `docker-compose.yml`
2. 把 `latest` 指回备份镜像
3. `docker compose up -d --no-build --force-recreate` 用旧镜像重建容器，**不重新构建镜像**

首次部署没有旧镜像时，失败会执行 `docker compose down` 清理坏容器，避免线上继续运行失败版本。

紧急情况下也可以在服务器手动回滚：

```bash
cd /opt/jvs/jvsagent

# 1. 恢复部署前的代码（compose 配置），并同步部署版本记录
PREV_SHA="$(cat .deploy-state/previous-sha)"
git reset --hard "$PREV_SHA"
echo "$PREV_SHA" > .deploy-state/current-sha

# 2. 恢复部署前的镜像并重启
docker tag jvs-agent:rollback jvs-agent:latest
docker compose up -d --no-build --remove-orphans
```

说明：

- 回滚只恢复应用镜像和代码，不会回滚 `.env` 配置。
- 只保留 1 个回滚镜像：`jvs-agent:rollback` 始终指向“上一次部署前”的版本，更早的备份不再保留。
- 自动回滚和手动回滚都会同步更新 `current-sha`，保证下次部署以实际运行版本为基准。
- 首次部署失败时会移除坏镜像的 `latest` 标签，避免下次部署把它当作备份。
- 每次部署/回滚后会清理悬空镜像，避免失败版本占满磁盘。

## 八、常见问题

- **构建卡在拉取基础镜像**：服务器访问 Docker Hub 不稳定时，给 Docker 配置镜像加速器。
- **AI 审查提示缺少配置**：检查 `review` 环境下 `CLAUDE_CODE_API_KEY`、`CLAUDE_BASE_URL`、`CLAUDE_MODEL` 三项是否都存在；fork PR 跳过属于预期行为。
- **健康检查失败**：先看 `docker compose logs --tail=200`；常见原因是 `.env` 中 `POSTGRES_DSN` / `MILVUS_URI` 在容器内不可达。
- **部署成功但页面打不开**：确认反向代理指向 `127.0.0.1:8080`，以及 `JVS_AGENT_PORT` 与健康检查端口一致。

# JVS Agent 前端

基于 Vue 3 + TypeScript + Vite 的智能设备管理助手聊天界面，支持流式展示 Agent 回复、思考过程和工具调用状态。

## 技术栈

- **Vue 3** - 渐进式 JavaScript 框架
- **TypeScript** - JavaScript 的超集，提供类型系统
- **Vite** - 下一代前端构建工具
- **Vitest** - 单元测试框架

## 环境要求

- Node.js 18+ 
- npm 9+ 或 yarn 1.22+ 或 pnpm 8+

## 快速开始

### 1. 安装依赖

```bash
cd frontend
npm install
```

### 2. 启动开发服务器

```bash
npm run dev
```

启动后访问终端输出的地址（默认是 http://localhost:5173）。

### 3. 配置后端地址

前端默认请求 `http://localhost:8000` 上启动的后端服务。如果后端服务地址不同，可在启动前端前设置环境变量：

```bash
# Linux/macOS
VITE_API_BASE_URL=http://你的后端地址 npm run dev

# Windows (PowerShell)
$env:VITE_API_BASE_URL="http://你的后端地址"; npm run dev

# Windows (CMD)
set VITE_API_BASE_URL=http://你的后端地址 && npm run dev
```

## 常用命令

```bash
# 启动开发服务器（支持热更新）
npm run dev

# 构建生产版本（先进行类型检查，再构建）
npm run build

# 本地预览构建产物
npm run preview

# 运行单元测试
npm test
```

## 项目结构

```
frontend/
├── public/                 # 静态资源
│   └── vite.svg           # Vite logo
├── src/                   # 源代码
│   ├── App.vue           # 主应用组件（聊天界面）
│   ├── main.ts           # 应用入口
│   ├── components/       # Vue 组件
│   ├── composables/      # 组合式函数（SSE 流式请求等）
│   ├── assets/           # 静态资源（图片、样式等）
│   └── types/            # TypeScript 类型定义
├── index.html            # HTML 入口
├── package.json          # 项目配置和依赖
├── tsconfig.json         # TypeScript 配置
├── vite.config.ts        # Vite 配置
└── README.md             # 项目说明
```

## 开发指南

### 环境变量

支持的环境变量：

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `VITE_API_BASE_URL` | 后端 API 地址 | `http://localhost:8000` |

### 添加新组件

1. 在 `src/components/` 目录下创建 `.vue` 文件
2. 使用 `<script setup>` 语法
3. 在需要的地方导入并使用

### 添加新组合式函数

1. 在 `src/composables/` 目录下创建 `.ts` 文件
2. 导出以 `use` 开头的函数
3. 在组件中导入并使用

### 运行测试

```bash
# 运行所有测试
npm test
```

## 生产部署

### 构建

```bash
npm run build
```

构建产物将生成在 `dist/` 目录。

### 预览构建结果

```bash
npm run preview
```

### 部署到静态服务器

将 `dist/` 目录的内容部署到任何静态文件服务器（如 Nginx、Apache、Vercel、Netlify 等）。

#### Nginx 配置示例

```nginx
server {
    listen 80;
    server_name your-domain.com;
    
    location / {
        root /path/to/frontend/dist;
        try_files $uri $uri/ /index.html;
    }
    
    location /api {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

## 故障排除

### 端口被占用

如果默认端口 5173 被占用，Vite 会自动尝试下一个可用端口。也可以手动指定：

```bash
npm run dev -- --port 3000
```

### 依赖安装失败

```bash
# 清除缓存
npm cache clean --force

# 删除 node_modules 和 lock 文件
rm -rf node_modules package-lock.json

# 重新安装
npm install
```

### 类型检查错误

```bash
# 运行类型检查（构建时会自动执行）
npx vue-tsc --noEmit
```

## 相关文档

- [Vue 3 文档](https://vuejs.org/)
- [Vite 文档](https://vitejs.dev/)
- [TypeScript 文档](https://www.typescriptlang.org/)
- [Vitest 文档](https://vitest.dev/)

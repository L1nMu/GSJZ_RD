# admin · Web 管理端

Vue 3 + Vite + TypeScript + Element Plus + Pinia + Vue Router。供调度员和系统管理员使用，只在校内网访问，调用 `/api/admin/*`。部署在 Nginx 的 `/admin/` 路径下。

## 命令（在 `admin/` 目录）

```bash
npm install            # 首次安装依赖
npm run dev            # 开发：http://localhost:5173/admin/ ，/api 自动转发到 http://localhost:8000
npm test               # 全部测试（vitest）
npx vitest run tests/guard.spec.ts          # 单个文件
npx vitest run -t "须修改初始密码"           # 按用例名过滤
npm run typecheck      # 类型检查（vue-tsc）
npm run build          # 类型检查 + 打包到 dist/
```

本地联调需要先启动后端（见 `backend/README.md`），示例账号：`admin01`（系统管理员）、`dispatch01`（调度员），密码 `Hazard@2026`。

## 结构

```
src/
  api/http.ts        axios 封装：附带凭证、解析统一错误格式、401 跳登录、须改密跳改密页、全局错误提示
  api/auth.ts        登录、修改密码、当前用户
  stores/auth.ts     登录状态（Pinia），凭证保存在 localStorage
  router/menu.ts     侧边菜单及其角色限制；filterMenu / homePath
  router/guard.ts    路由守卫（纯函数）：未登录 → 登录页；须改密 → 改密页；角色不符 → 无权限页
  router/index.ts    路由表（meta.roles 必须与菜单一致，有测试检查）
  layouts/           主布局：侧边菜单 + 顶栏（用户名、修改密码、退出）
  views/             登录、修改密码、占位页、无权限、404
tests/               vitest + @vue/test-utils（jsdom）
```

## 约定

- 新页面：在 `router/index.ts` 加路由（带 `meta.title`、`meta.roles`），需要出现在菜单里时同时加到 `router/menu.ts`。
- 接口调用统一用 `api/http.ts` 的 `http`；需要页面自己处理错误时传 `{ silent: true }`。
- 照片用后端详情接口返回的签名链接直接放进 `<img>`（`<img>` 无法携带登录凭证）。
- Vitest 中 Element Plus 必须内联（`vite.config.ts` 的 `server.deps.inline`），否则表单校验在测试中会静默失效。

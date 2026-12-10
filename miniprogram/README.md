# miniprogram · 微信小程序

uni-app（Vue 3 + TS，命令行工程），编译成微信小程序。上报人和处置人员共用一个小程序，调用 `/api/mp/*`。

- **只改 `src/` 源码，不改 `dist/` 产物**（`dist/` 不提交）。
- uni-app 固定为 `3.0.0-5030420261029002`（其编译插件要求 Vite 5.2.8、Vue 3.4.21），升级时所有 `@dcloudio/*` 包要一起改成同一版本。
- AppID 暂用 `touristappid`（`src/manifest.json`），拿到正式 AppID 后替换。

## 命令

```bash
npm install
npm run dev:mp-weixin     # 开发版，监听改动，输出 dist/dev/mp-weixin
npm run build:mp-weixin   # 发布版，输出 dist/build/mp-weixin（必须设置 VITE_API_BASE，见下）
npm run typecheck         # vue-tsc 类型检查
npm test                  # vitest 单元测试
npx vitest run tests/auth.test.ts         # 运行单个测试文件
npx vitest run -t "绑定凭证过期"           # 按用例名运行
```

## 在微信开发者工具中运行

1. 先启动后端（`backend/` 下 `.venv/bin/uvicorn app.main:app --reload`，`WECHAT_MODE=mock` 为默认值）。
2. `npm run dev:mp-weixin`，保持运行。
3. 微信开发者工具 → 导入项目 → 目录选 `miniprogram/dist/dev/mp-weixin`，AppID 用测试号。
4. 已在工程配置中关闭"校验合法域名"（`urlCheck: false`），模拟器可直接访问 `http://localhost:8000`。
5. 首次进入跳到绑定页，用示例账号（如学生 `2026000001`、处置人员 `guard01`，密码 `Hazard@2026`）绑定。处置人员在"我的"页能看到"处置工作台"入口。

真机预览时手机访问不到 `localhost`：新建 `.env.development.local`，写入 `VITE_API_BASE=http://<电脑局域网 IP>:8000`，并让后端监听 `0.0.0.0`。

## 环境变量

见 `.env.example`。复制为 `.env.development.local` / `.env.production.local` 修改（`*.local` 不提交）。

| 变量 | 说明 |
|---|---|
| `VITE_API_BASE` | 后端地址（不含 `/api/mp`）。开发版默认 `http://localhost:8000`；**发布版必填 HTTPS**，否则构建直接报错 |
| `VITE_MOCK_LOGIN_ID` | 开发版模拟微信登录标识，默认 `devtools`。开发者工具每次 `wx.login` 的 code 都不同，后端模拟模式下 `mock:<标识>` 固定对应同一个 openid，绑定才能保持。换个值相当于换一个微信号；设为空改用真实 `wx.login`。发布版不能设置 |

## 结构

| 路径 | 作用 |
|---|---|
| `src/pages.json` | 页面与底部导航：上报、我的上报、消息、我的（原生 tabBar，不能按角色变化） |
| `src/manifest.json` | 小程序配置：AppID、定位权限说明 |
| `src/config.ts` | 读取环境变量 |
| `src/api/request.ts` | 请求封装：`request`、`uploadImage`（`wx.uploadFile`），自动带凭证、401 自动重新登录并重试一次、错误转 `ApiError` 并提示 |
| `src/stores/auth.ts` | 登录状态与流程：启动自动登录、绑定、改密码、解绑、刷新用户信息，凭证存本地 |
| `src/utils/routes.ts` | 页面路径常量与跳转（绑定页、强制改密页） |
| `src/pages/bind` | 学工号 + 密码绑定微信；仍是初始密码时要求同时设置新密码 |
| `src/pages/mine` | 个人信息；处置人员显示"处置工作台"入口；修改密码、解除绑定 |
| `src/pages/change-password` | 修改密码（`?force=1` 为强制修改初始密码） |
| `src/pages/report` `my-reports` `messages` `handler` | 业务页面，目前为占位 |
| `build-env.ts` | 构建时检查环境变量（发布版必须 HTTPS、不能模拟登录） |
| `tests/` | vitest 单元测试；`setup.ts` 模拟 `uni` 全局对象和后端 |

## 约定与注意

- 请求统一用 `request` / `uploadImage`，不要直接调用 `uni.request`。默认出错弹提示，`silent: true` 由页面自行处理。
- 微信 `wx.request` **不支持 PATCH**，给小程序的接口只用 GET / POST / PUT / DELETE。
- 照片用 `uploadImage` 上传到后端，`<image>` 显示用后端返回的签名链接（不能带请求头）。
- 组件库只能用支持小程序的（如 uni-ui），不能用依赖浏览器 DOM 的库。目前只用了内置组件。
- 存本地的数据要先 `toRaw`，不要存响应式代理。
- 单元测试只覆盖 TS 逻辑，页面效果需要在微信开发者工具里确认。
- 底部导航目前只有文字，图标待设计后补到 `src/static/` 并在 `pages.json` 中配置。

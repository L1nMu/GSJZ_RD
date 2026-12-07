# miniprogram · 微信小程序

uni-app（Vue 3 + TS，命令行工程）。上报人和处置人员共用一个小程序，处置入口放在"我的"页。调用 `/api/mp/*`。

- 开发：`npm run dev:mp-weixin`，在微信开发者工具中导入 `dist/dev/mp-weixin`
- 发布：`npm run build:mp-weixin`，导入 `dist/build/mp-weixin` 后上传
- 只改源码，不改 `dist/` 产物

工程在骨架第 8 步搭建。AppID 暂用 `touristappid` 占位。

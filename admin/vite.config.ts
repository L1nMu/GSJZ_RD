/// <reference types="vitest/config" />
import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// 管理端部署在 Nginx 的 /admin/ 路径下（设计文档 9.1 节），接口走 /api/admin
export default defineConfig({
  base: '/admin/',
  plugins: [vue()],
  build: {
    // Element Plus 全量引入约 1.1MB（gzip 约 360KB）。管理端只在校内网使用且会被缓存，
    // 暂不做按需引入；页面增多后如需优化，可改用 unplugin-vue-components 按需引入
    chunkSizeWarningLimit: 1200,
  },
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: 5173,
    // 本地开发：接口转发到本机后端
    proxy: { '/api': 'http://localhost:8000' },
  },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.spec.ts'],
    css: false,
    // 让 Vite 转换 Element Plus（与浏览器打包一致）。否则 Node 直接加载时
    // async-validator 的默认导出是对象而非类，表单校验会静默失效、空表单被判为通过
    server: { deps: { inline: ['element-plus'] } },
  },
})

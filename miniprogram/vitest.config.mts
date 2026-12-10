import { fileURLToPath, URL } from 'node:url'

import { defineConfig } from 'vitest/config'

// 单元测试只覆盖纯 TS 逻辑（请求封装、登录流程等），不加载 uni 编译插件；
// uni 全局对象在 tests/setup.ts 中模拟。
export default defineConfig({
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  test: {
    environment: 'node',
    include: ['tests/**/*.test.ts'],
    setupFiles: ['tests/setup.ts'],
  },
})

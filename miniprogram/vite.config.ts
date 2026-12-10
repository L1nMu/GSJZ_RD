import { fileURLToPath, URL } from 'node:url'

import uni from '@dcloudio/vite-plugin-uni'
import { defineConfig, loadEnv } from 'vite'

import { checkBuildEnv } from './build-env'

export default defineConfig(({ mode }) => {
  // 发布版必须指定 HTTPS 接口地址，避免把 localhost 打进正式包
  checkBuildEnv(mode, loadEnv(mode, process.cwd(), 'VITE_'))
  return {
    plugins: [uni()],
    resolve: {
      alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
    },
  }
})

/** 构建时检查环境变量（vite.config.ts 调用，单独成文件便于测试） */
export function checkBuildEnv(mode: string, env: Record<string, string | undefined>): void {
  if (mode !== 'production') return
  const base = env.VITE_API_BASE ?? ''
  if (!/^https:\/\/[^/]+/.test(base)) {
    throw new Error(
      '发布版必须设置 VITE_API_BASE 为学校公网 HTTPS 地址，例如 ' +
        'VITE_API_BASE=https://hazard.example.edu.cn npm run build:mp-weixin',
    )
  }
  if (env.VITE_MOCK_LOGIN_ID) {
    throw new Error('发布版不能设置 VITE_MOCK_LOGIN_ID（模拟微信登录只用于开发）')
  }
}

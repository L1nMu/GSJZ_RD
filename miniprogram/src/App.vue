<script setup lang="ts">
import { onLaunch } from '@dcloudio/uni-app'

import { bootstrap } from '@/stores/auth'

onLaunch(() => {
  // 网络异常等错误已由请求封装提示；页面再次请求时会重新尝试登录
  bootstrap().catch(() => {})
})
</script>

<style lang="scss">
page {
  background-color: $page-bg;
  color: $text-color;
  font-size: 28rpx;
}
</style>

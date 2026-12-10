<script setup lang="ts">
import { onShow } from '@dcloudio/uni-app'

import { fetchMe, isHandler, state, unbind } from '@/stores/auth'
import { roleText } from '@/utils/roles'
import { goChangePassword, ROUTES } from '@/utils/routes'

onShow(() => {
  // 角色、部门可能已被管理员调整，每次进入刷新；失败时沿用本地信息
  if (state.token) fetchMe().catch(() => {})
})

function openHandler() {
  uni.navigateTo({ url: ROUTES.handler })
}

function confirmUnbind() {
  uni.showModal({
    title: '解除绑定',
    content: '解除后当前微信将无法自动登录，需要重新用学工号和密码绑定。确定解除吗？',
    confirmColor: '#e5484d',
    success: (res) => {
      if (res.confirm) unbind().catch(() => {})
    },
  })
}
</script>

<template>
  <view class="mine">
    <view class="profile">
      <template v-if="state.user">
        <text class="profile__name">{{ state.user.name }}</text>
        <text class="profile__meta">学工号 {{ state.user.staff_no }}</text>
        <text v-if="state.user.department" class="profile__meta">{{ state.user.department.name }}</text>
        <text class="profile__meta">{{ roleText(state.user) }}</text>
      </template>
      <text v-else class="profile__meta">未登录</text>
    </view>

    <view class="cells">
      <!-- 处置入口只对处置人员显示（原生底部导航不能按角色变化） -->
      <view v-if="isHandler" class="cell" @tap="openHandler">
        <text>处置工作台</text>
        <text class="cell__arrow">›</text>
      </view>
      <view class="cell" @tap="goChangePassword()">
        <text>修改密码</text>
        <text class="cell__arrow">›</text>
      </view>
      <view v-if="state.user" class="cell cell--danger" @tap="confirmUnbind">
        <text>解除微信绑定</text>
      </view>
    </view>
  </view>
</template>

<style lang="scss" scoped>
.profile {
  display: flex;
  flex-direction: column;
  padding: 48rpx 32rpx;
  background: $card-bg;

  &__name {
    font-size: 40rpx;
    font-weight: 600;
  }

  &__meta {
    margin-top: 8rpx;
    color: $text-secondary;
  }
}

.cells {
  margin-top: 24rpx;
  background: $card-bg;
}

.cell {
  display: flex;
  justify-content: space-between;
  padding: 32rpx;
  border-bottom: 1rpx solid $border-color;

  &__arrow {
    color: $text-secondary;
  }

  &--danger {
    color: $danger;
  }
}
</style>

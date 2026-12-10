<script setup lang="ts">
defineProps<{ title: string; description?: string }>()
</script>

<template>
  <view class="placeholder">
    <text class="placeholder__title">{{ title }}</text>
    <text class="placeholder__desc">{{ description ?? '功能建设中' }}</text>
  </view>
</template>

<style lang="scss" scoped>
.placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  margin: 48rpx 32rpx;
  padding: 80rpx 32rpx;
  background: $card-bg;
  border-radius: 16rpx;

  &__title {
    font-size: 34rpx;
    font-weight: 600;
  }

  &__desc {
    margin-top: 16rpx;
    color: $text-secondary;
  }
}
</style>

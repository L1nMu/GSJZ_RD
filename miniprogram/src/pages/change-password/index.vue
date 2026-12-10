<script setup lang="ts">
import { onLoad } from '@dcloudio/uni-app'
import { reactive, ref } from 'vue'

import type { ApiError } from '@/api/request'
import { changePassword } from '@/stores/auth'
import { checkNewPassword, PASSWORD_HINT } from '@/utils/password'
import { goHome } from '@/utils/routes'

const form = reactive({ oldPassword: '', newPassword: '', confirm: '' })
/** 后端要求先修改初始密码时进入，改完回首页 */
const forced = ref(false)
const error = ref('')
const submitting = ref(false)

onLoad((query) => {
  forced.value = query?.force === '1'
})

async function submit() {
  error.value = ''
  if (!form.oldPassword) {
    error.value = '请输入原密码'
    return
  }
  const msg = checkNewPassword(form.newPassword, form.confirm, form.oldPassword)
  if (msg) {
    error.value = msg
    return
  }
  submitting.value = true
  try {
    await changePassword(form.oldPassword, form.newPassword)
    uni.showToast({ title: '密码已修改', icon: 'success' })
    if (forced.value) goHome()
    else setTimeout(() => uni.navigateBack(), 800)
  } catch (err) {
    error.value = (err as ApiError).message || '修改失败，请重试'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <view class="form">
    <text v-if="forced" class="form__tip">当前仍是初始密码，请先修改密码再继续使用。</text>
    <view class="form__item">
      <text class="form__label">原密码</text>
      <input v-model="form.oldPassword" class="form__input" password placeholder="请输入原密码" maxlength="128" />
    </view>
    <view class="form__item">
      <text class="form__label">新密码（{{ PASSWORD_HINT }}）</text>
      <input v-model="form.newPassword" class="form__input" password placeholder="请输入新密码" maxlength="64" />
    </view>
    <view class="form__item">
      <text class="form__label">确认新密码</text>
      <input v-model="form.confirm" class="form__input" password placeholder="请再次输入新密码" maxlength="64" />
    </view>
    <text v-if="error" class="form__error">{{ error }}</text>
    <button class="form__submit" :loading="submitting" :disabled="submitting" @tap="submit">确认修改</button>
  </view>
</template>

<style lang="scss" scoped>
@import '@/styles.scss';
</style>

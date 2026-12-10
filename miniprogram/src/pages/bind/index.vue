<script setup lang="ts">
import { reactive, ref } from 'vue'

import type { ApiError } from '@/api/request'
import { config } from '@/config'
import { bind } from '@/stores/auth'
import { checkNewPassword, PASSWORD_HINT } from '@/utils/password'
import { goChangePassword, goHome } from '@/utils/routes'

const form = reactive({ staffNo: '', password: '', newPassword: '', confirm: '' })
/** 账号仍是初始密码：后端返回 PASSWORD_CHANGE_REQUIRED 后显示新密码输入框 */
const needNewPassword = ref(false)
const error = ref('')
const submitting = ref(false)

async function submit() {
  error.value = ''
  if (!form.staffNo.trim() || !form.password) {
    error.value = '请输入学工号和密码'
    return
  }
  if (needNewPassword.value) {
    const msg = checkNewPassword(form.newPassword, form.confirm, form.password)
    if (msg) {
      error.value = msg
      return
    }
  }
  submitting.value = true
  try {
    const user = await bind({
      staffNo: form.staffNo,
      password: form.password,
      newPassword: needNewPassword.value ? form.newPassword : undefined,
    })
    uni.showToast({ title: '绑定成功', icon: 'success' })
    if (user.must_change_password) goChangePassword(true)
    else goHome()
  } catch (err) {
    const e = err as ApiError
    if (e.code === 'PASSWORD_CHANGE_REQUIRED') {
      needNewPassword.value = true
      error.value = '首次使用需要修改初始密码，请设置新密码'
    } else {
      error.value = e.message || '绑定失败，请重试'
    }
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <view class="form">
    <text class="form__tip">首次使用请用学工号和密码绑定当前微信，之后打开小程序将自动登录。</text>
    <view class="form__item">
      <text class="form__label">学工号</text>
      <input v-model="form.staffNo" class="form__input" placeholder="请输入学工号" maxlength="32" />
    </view>
    <view class="form__item">
      <text class="form__label">密码</text>
      <input v-model="form.password" class="form__input" password placeholder="请输入密码" maxlength="128" />
    </view>
    <template v-if="needNewPassword">
      <view class="form__item">
        <text class="form__label">新密码（{{ PASSWORD_HINT }}）</text>
        <input v-model="form.newPassword" class="form__input" password placeholder="请输入新密码" maxlength="64" />
      </view>
      <view class="form__item">
        <text class="form__label">确认新密码</text>
        <input v-model="form.confirm" class="form__input" password placeholder="请再次输入新密码" maxlength="64" />
      </view>
    </template>
    <text v-if="error" class="form__error">{{ error }}</text>
    <button class="form__submit" :loading="submitting" :disabled="submitting" @tap="submit">绑定</button>
    <text v-if="config.mockLoginId" class="form__tip">开发版：模拟微信标识 {{ config.mockLoginId }}</text>
  </view>
</template>

<style lang="scss" scoped>
@import '@/styles.scss';
</style>

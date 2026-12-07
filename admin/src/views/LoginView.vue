<script setup lang="ts">
import type { FormInstance, FormRules } from 'element-plus'
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toApiError } from '@/api/http'
import { homePath } from '@/router/menu'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const formRef = ref<FormInstance>()
const form = reactive({ staffNo: '', password: '' })
const rules: FormRules = {
  staffNo: [{ required: true, message: '请输入学工号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}
const loading = ref(false)
const errorMessage = ref('')

async function submit() {
  if (!(await formRef.value?.validate().catch(() => false))) return
  loading.value = true
  errorMessage.value = ''
  try {
    const user = await auth.login(form.staffNo.trim(), form.password)
    if (user.must_change_password) {
      await router.replace({ name: 'change-password' })
      return
    }
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    await router.replace(redirect.startsWith('/') ? redirect : homePath(user.roles))
  } catch (err) {
    errorMessage.value = toApiError(err).message
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="page">
    <el-card class="card" shadow="never">
      <h1 class="title">隐患上报与处置 · 管理端</h1>
      <el-alert v-if="errorMessage" :title="errorMessage" type="error" :closable="false" show-icon class="alert" />
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent="submit">
        <el-form-item label="学工号" prop="staffNo">
          <el-input v-model="form.staffNo" autocomplete="username" data-test="staff-no" />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            autocomplete="current-password"
            data-test="password"
          />
        </el-form-item>
        <el-button type="primary" native-type="submit" :loading="loading" class="submit" data-test="submit">
          登录
        </el-button>
      </el-form>
    </el-card>
  </div>
</template>

<style scoped>
.page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  background: var(--el-bg-color-page);
}
.card {
  width: 100%;
  max-width: 380px;
}
.title {
  margin: 0 0 20px;
  font-size: 20px;
  text-align: center;
}
.alert {
  margin-bottom: 16px;
}
.submit {
  width: 100%;
}
</style>

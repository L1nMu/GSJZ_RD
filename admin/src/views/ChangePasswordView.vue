<script setup lang="ts">
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { toApiError } from '@/api/http'
import { homePath } from '@/router/menu'
import { useAuthStore } from '@/stores/auth'
import { isStrongPassword, PASSWORD_HINT } from '@/utils/password'

const auth = useAuthStore()
const router = useRouter()

const formRef = ref<FormInstance>()
const form = reactive({ oldPassword: '', newPassword: '', confirm: '' })
const rules: FormRules = {
  oldPassword: [{ required: true, message: '请输入原密码', trigger: 'blur' }],
  newPassword: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    {
      validator: (_r, value: string, cb) =>
        isStrongPassword(value) ? cb() : cb(new Error(`新密码须为 ${PASSWORD_HINT}`)),
      trigger: 'blur',
    },
  ],
  confirm: [
    {
      validator: (_r, value: string, cb) =>
        value === form.newPassword ? cb() : cb(new Error('两次输入的新密码不一致')),
      trigger: 'blur',
    },
  ],
}
const loading = ref(false)
const errorMessage = ref('')

async function submit() {
  if (!(await formRef.value?.validate().catch(() => false))) return
  loading.value = true
  errorMessage.value = ''
  try {
    await auth.changePassword(form.oldPassword, form.newPassword)
    ElMessage.success('密码已修改')
    await router.replace(homePath(auth.roles))
  } catch (err) {
    errorMessage.value = toApiError(err).message
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <el-card shadow="never" class="card">
    <el-alert
      v-if="auth.mustChangePassword"
      title="首次登录请先修改初始密码"
      type="warning"
      :closable="false"
      show-icon
      class="alert"
    />
    <el-alert v-if="errorMessage" :title="errorMessage" type="error" :closable="false" show-icon class="alert" />
    <el-form ref="formRef" :model="form" :rules="rules" label-width="96px" @submit.prevent="submit">
      <el-form-item label="原密码" prop="oldPassword">
        <el-input v-model="form.oldPassword" type="password" show-password autocomplete="current-password" />
      </el-form-item>
      <el-form-item label="新密码" prop="newPassword">
        <el-input
          v-model="form.newPassword"
          type="password"
          show-password
          autocomplete="new-password"
          :placeholder="PASSWORD_HINT"
        />
      </el-form-item>
      <el-form-item label="确认新密码" prop="confirm">
        <el-input v-model="form.confirm" type="password" show-password autocomplete="new-password" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" native-type="submit" :loading="loading">确认修改</el-button>
      </el-form-item>
    </el-form>
  </el-card>
</template>

<style scoped>
.card {
  max-width: 520px;
}
.alert {
  margin-bottom: 16px;
}
</style>

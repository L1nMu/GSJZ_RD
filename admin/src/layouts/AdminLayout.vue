<script setup lang="ts">
import { ArrowDown, Document, Odometer, Setting, Tickets, User } from '@element-plus/icons-vue'
import { ElMessageBox } from 'element-plus'
import { computed, type Component } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { filterMenu, MENU } from '@/router/menu'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

// 须修改初始密码时只显示修改密码页，不显示菜单
const menu = computed(() => (auth.mustChangePassword ? [] : filterMenu(MENU, auth.roles)))
// 菜单图标：只引入用到的图标，避免把整个图标库打进包里
const ICONS: Record<string, Component> = { Document, Odometer, Setting, Tickets, User }
const icon = (name?: string) => (name ? ICONS[name] : undefined)

async function logout() {
  try {
    await ElMessageBox.confirm('确定退出登录吗？', '提示', { type: 'warning' })
  } catch {
    return
  }
  auth.logout()
  await router.push({ name: 'login' })
}
</script>

<template>
  <el-container class="layout">
    <el-aside width="208px" class="aside">
      <div class="brand">隐患处置管理端</div>
      <el-menu :default-active="route.path" router class="menu">
        <template v-for="item in menu" :key="item.title">
          <el-sub-menu v-if="item.children" :index="item.title">
            <template #title>
              <el-icon v-if="icon(item.icon)"><component :is="icon(item.icon)" /></el-icon>
              <span>{{ item.title }}</span>
            </template>
            <el-menu-item v-for="child in item.children" :key="child.path" :index="child.path!">
              {{ child.title }}
            </el-menu-item>
          </el-sub-menu>
          <el-menu-item v-else :index="item.path!">
            <el-icon v-if="icon(item.icon)"><component :is="icon(item.icon)" /></el-icon>
            <span>{{ item.title }}</span>
          </el-menu-item>
        </template>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">
        <span class="title">{{ route.meta.title }}</span>
        <el-dropdown v-if="auth.user" trigger="click">
          <span class="user" data-test="user-name">
            {{ auth.user.name }}
            <el-icon><ArrowDown /></el-icon>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item @click="router.push({ name: 'change-password' })">修改密码</el-dropdown-item>
              <el-dropdown-item divided @click="logout">退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </el-header>
      <el-main class="main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.layout {
  height: 100vh;
}
.aside {
  background: var(--el-bg-color);
  border-right: 1px solid var(--el-border-color-light);
}
.brand {
  height: 56px;
  line-height: 56px;
  padding: 0 20px;
  font-weight: 600;
  font-size: 16px;
  border-bottom: 1px solid var(--el-border-color-light);
}
.menu {
  border-right: none;
}
.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 56px;
  border-bottom: 1px solid var(--el-border-color-light);
  background: var(--el-bg-color);
}
.title {
  font-size: 16px;
  font-weight: 500;
}
.user {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}
.main {
  background: var(--el-bg-color-page);
}
</style>

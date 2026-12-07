<template>
  <el-result icon="warning" title="没有权限" sub-title="您的账号没有访问该页面的权限">
    <template #extra>
      <el-button type="primary" @click="$router.replace('/')">返回首页</el-button>
    </template>
  </el-result>
</template>

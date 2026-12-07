<script setup lang="ts">
import { useRoute } from 'vue-router'

const route = useRoute()
</script>

<template>
  <el-card shadow="never">
    <el-empty :description="`${route.meta.title ?? '该页面'}正在建设中`" />
  </el-card>
</template>

<script setup lang="ts">
import PlaceholderBlock from '@/components/PlaceholderBlock.vue'
import { isHandler } from '@/stores/auth'
</script>

<template>
  <PlaceholderBlock
    v-if="isHandler"
    title="处置工作台"
    description="待接单、处置中工单，接单、退回、提交处置结果（建设中）"
  />
  <PlaceholderBlock v-else title="没有权限" description="只有责任部门的处置人员可以使用处置工作台" />
</template>

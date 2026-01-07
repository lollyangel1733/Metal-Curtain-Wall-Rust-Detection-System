<template>
  <div class="page-card">
    <h1 class="card-title">金属幕墙锈蚀污损检测</h1>
    <p class="card-sub">正在跳转到登录页面...</p>
  </div>
</template>

<script setup lang="ts">
// 访问根路径时自动跳转到登录页
if (process.client) {
  navigateTo('/auth/login', { replace: true })
}
</script>

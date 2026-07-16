<template>
  <div class="app-layout">
    <aside class="sidebar">
      <div class="sidebar-header">
        <span>外卖分析平台</span>
      </div>
      <nav class="sidebar-nav">
        <div
          v-for="tab in tabs"
          :key="tab.key"
          :class="['nav-item', { active: activeTab === tab.key }]"
          @click="activeTab = tab.key"
        >
          <span>{{ tab.label }}</span>
        </div>
      </nav>
      <div class="sidebar-footer">
        <div class="sf-badge">Zomato 数据集</div>
      </div>
    </aside>

    <main class="main-area">
      <Overview  v-if="activeTab === 'overview'" />
      <Analytics v-else-if="activeTab === 'analytics'" />
      <Models    v-else-if="activeTab === 'models'" />
      <Monitor   v-else-if="activeTab === 'monitor'" />
      <Dashboard v-else-if="activeTab === 'dashboard'" />
    </main>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import Overview  from './pages/Overview.vue'
import Analytics from './pages/Analytics.vue'
import Models    from './pages/Models.vue'
import Monitor   from './pages/Monitor.vue'
import Dashboard from './pages/Dashboard.vue'

const tabs = [
  { key: 'overview',   label: '平台总览',   icon: '' },
  { key: 'analytics',  label: '深度分析',   icon: '' },
  { key: 'models',     label: '模型预测',   icon: '' },
  { key: 'monitor',    label: '监控中心',   icon: '' },
  { key: 'dashboard',  label: '交互大屏',   icon: '' },
]
const activeTab = ref('overview')
</script>

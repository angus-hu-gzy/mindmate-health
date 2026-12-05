<template>
  <div class="min-h-[100dvh] flex flex-col bg-slate-50 text-slate-900">
    <header class="sticky top-0 z-20 bg-white/90 backdrop-blur border-b border-slate-200 px-4 py-3">
      <div class="max-w-lg mx-auto flex items-center justify-between">
        <div>
          <h1 class="text-lg font-semibold text-slate-900">MindMate</h1>
          <p class="text-xs text-slate-500">身心状态与生活成长伙伴</p>
        </div>
        <RouterLink
          to="/settings"
          class="text-xs px-3 py-1.5 rounded-full bg-slate-100 text-slate-700 hover:bg-slate-200"
        >
          设置与数据
        </RouterLink>
      </div>
    </header>

    <main class="flex-1 max-w-lg w-full mx-auto px-4 py-4 pb-24">
      <RouterView />
    </main>

    <nav class="fixed bottom-0 inset-x-0 z-30 bg-white/95 backdrop-blur border-t border-slate-200 safe-pb">
      <div class="max-w-lg mx-auto grid grid-cols-4 text-xs">
        <RouterLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="flex flex-col items-center justify-center py-2.5 text-slate-500"
          active-class="text-brand-600 font-semibold"
        >
          <span>{{ item.label }}</span>
        </RouterLink>
      </div>
    </nav>
  </div>
</template>

<script setup>
const navItems = [
  { to: '/', label: '今日状态' },
  { to: '/companion', label: 'AI 陪伴' },
  { to: '/interests', label: '兴趣探索' },
  { to: '/report', label: '成长报告' }
]
</script>

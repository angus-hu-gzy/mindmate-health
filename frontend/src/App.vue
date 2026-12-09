<template>
  <div class="min-h-[100dvh] flex flex-col bg-canvas text-ink">
    <header class="sticky top-0 z-20 bg-canvas/85 backdrop-blur-md border-b border-line/70 px-4 py-3">
      <div class="max-w-lg mx-auto flex items-center justify-between">
        <RouterLink to="/" class="flex items-center gap-2.5">
          <span
            class="w-7 h-7 rounded-xl bg-brand-600 text-white flex items-center justify-center shadow-soft"
            aria-hidden="true"
          >
            <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 20c4.5-2.6 7-6.3 7-10.5A4.5 4.5 0 0 0 12 6a4.5 4.5 0 0 0-7 3.5C5 13.7 7.5 17.4 12 20Z" />
            </svg>
          </span>
          <span class="text-[17px] font-semibold tracking-tight text-ink">MindMate</span>
        </RouterLink>

        <div class="flex items-center gap-2">
          <button
            @click="watchOpen = true"
            class="inline-flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-full bg-brand-50 border border-brand-200/70 text-brand-700 hover:bg-brand-100 transition"
          >
            <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="6" />
              <polyline points="12 10 12 12 13.5 13.5" />
              <path d="M9.5 3.5h5L15 6H9l.5-2.5Z" />
              <path d="M9.5 20.5h5L15 18H9l.5 2.5Z" />
            </svg>
            <span>手表入口</span>
          </button>

          <RouterLink
            to="/settings"
            class="inline-flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-full bg-surface border border-line text-ink-muted hover:text-ink hover:border-ink/20 transition"
          >
            <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z" />
            </svg>
            <span>设置</span>
          </RouterLink>
        </div>
      </div>
    </header>

    <main class="flex-1 max-w-lg w-full mx-auto px-4 pt-4 pb-28">
      <RouterView />
    </main>

    <nav class="fixed bottom-0 inset-x-0 z-30 bg-surface/92 backdrop-blur-md border-t border-line/80 safe-pb">
      <div class="max-w-lg mx-auto grid grid-cols-4 px-2 pt-1.5">
        <RouterLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          v-slot="{ isExactActive, isActive }"
          custom
        >
          <a
            :href="item.to"
            @click.prevent="$router.push(item.to)"
            class="flex flex-col items-center justify-center gap-1 py-1.5 rounded-2xl transition"
            :class="(item.to === '/' ? isExactActive : isActive) ? 'text-brand-600' : 'text-ink-subtle hover:text-ink-muted'"
          >
            <span
              class="w-10 h-7 rounded-full flex items-center justify-center transition"
              :class="(item.to === '/' ? isExactActive : isActive) ? 'bg-brand-50' : ''"
            >
              <!-- 今日状态 -->
              <svg v-if="item.icon === 'today'" class="w-[18px] h-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="12" r="4" />
                <path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41" />
              </svg>
              <!-- AI 陪伴 -->
              <svg v-else-if="item.icon === 'companion'" class="w-[18px] h-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
              </svg>
              <!-- 兴趣探索 -->
              <svg v-else-if="item.icon === 'interests'" class="w-[18px] h-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="12" r="10" />
                <polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76" />
              </svg>
              <!-- 成长报告 -->
              <svg v-else class="w-[18px] h-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                <path d="M3 3v18h18" />
                <path d="m19 9-5 5-4-4-3 3" />
              </svg>
            </span>
            <span
              class="text-[11px] leading-none"
              :class="(item.to === '/' ? isExactActive : isActive) ? 'font-semibold' : 'font-medium'"
            >
              {{ item.label }}
            </span>
          </a>
        </RouterLink>
      </div>
    </nav>
    <WatchModal :open="watchOpen" @close="watchOpen = false" />
    <FatFishPet />
  </div>
</template>

<script setup>
import { ref } from 'vue'
import FatFishPet from './components/FatFishPet.vue'
import WatchModal from './components/WatchModal.vue'

const watchOpen = ref(false)

const navItems = [
  { to: '/', label: '今日状态', icon: 'today' },
  { to: '/companion', label: 'AI 陪伴', icon: 'companion' },
  { to: '/interests', label: '兴趣探索', icon: 'interests' },
  { to: '/report', label: '成长报告', icon: 'report' }
]
</script>

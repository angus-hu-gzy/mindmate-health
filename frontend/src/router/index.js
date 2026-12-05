import { createRouter, createWebHistory } from 'vue-router'
import TodayView from '../views/TodayView.vue'
import CompanionView from '../views/CompanionView.vue'
import InterestsView from '../views/InterestsView.vue'
import ReportView from '../views/ReportView.vue'
import SettingsView from '../views/SettingsView.vue'

const routes = [
  { path: '/', name: 'today', component: TodayView },
  { path: '/companion', name: 'companion', component: CompanionView },
  { path: '/interests', name: 'interests', component: InterestsView },
  { path: '/report', name: 'report', component: ReportView },
  { path: '/settings', name: 'settings', component: SettingsView }
]

export default createRouter({
  history: createWebHistory(),
  routes
})

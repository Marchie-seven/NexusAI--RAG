import { createRouter, createWebHistory } from 'vue-router'
import { readToken } from '../api/client'
import AppLayout from '../layouts/AppLayout.vue'

const auth = () => import('../views/AuthView.vue')

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: auth, meta: { title: '登录', public: true } },
    { path: '/register', name: 'register', component: auth, meta: { title: '注册', public: true } },
    {
      path: '/', component: AppLayout, children: [
        { path: '', redirect: { name: 'chat' } },
        { path: 'chat/:id?', name: 'chat', component: () => import('../views/ChatView.vue'), meta: { title: '智能问答' } },
        { path: 'knowledge', name: 'knowledge', component: () => import('../views/KnowledgeView.vue'), meta: { title: '我的知识库' } },
        { path: 'documents', name: 'documents', component: () => import('../views/DocumentsView.vue'), meta: { title: '文件管理' } },
        { path: 'history', name: 'history', component: () => import('../views/HistoryView.vue'), meta: { title: '历史对话' } },
        { path: 'settings', name: 'settings', component: () => import('../views/SettingsView.vue'), meta: { title: '系统设置' } },
        { path: 'settings/models', name: 'local-models', component: () => import('../views/LocalModelsView.vue'), meta: { title: '本地模型管理' } },
        { path: 'profile', name: 'profile', component: () => import('../views/ProfileView.vue'), meta: { title: '个人中心' } },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: { name: 'chat' } },
  ],
})

router.beforeEach((to) => {
  if (!to.meta.public && !readToken()) return { name: 'login', query: { next: to.fullPath } }
  if (to.meta.public && readToken()) return { name: 'chat' }
})
router.afterEach((to) => {
  document.title = (to.meta.title || '智能学习平台') + ' · NexusAI'
})

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, BookOpen, Eye, EyeOff, FileCheck2, LoaderCircle, Moon, ShieldCheck, Sun } from '@lucide/vue'
import { api } from '../api'
import { messageOf } from '../api/client'
import BrandMark from '../components/BrandMark.vue'
import { useAlerts, useAuth, useTheme } from '../stores'

const route = useRoute()
const router = useRouter()
const auth = useAuth()
const theme = useTheme()
const alerts = useAlerts()
const registering = computed(() => route.name === 'register')
const email = ref('')
const password = ref('')
const displayName = ref('')
const visible = ref(false)
const busy = ref(false)
const error = ref('')
watch(registering, () => {
  error.value = ''
  password.value = ''
  visible.value = false
})

async function submit() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    if (registering.value) {
      await api.register({ email: email.value, password: password.value, display_name: displayName.value })
      alerts.show('注册成功，请登录。')
      await router.replace({ name: 'login', query: route.query })
    } else {
      await auth.signIn(email.value, password.value)
      const next = route.query.next
      await router.replace(typeof next === 'string' && /^\/(?!\/)/.test(next) ? next : { name: 'chat' })
    }
  } catch (cause) {
    error.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="auth-shell">
    <section class="auth-intro">
      <div class="brand"><BrandMark /><strong>Nexus<span>AI</span></strong></div>
      <div class="auth-hero">
        <div class="auth-orbit" aria-hidden="true">
          <span class="orbit-ring orbit-one"></span><span class="orbit-ring orbit-two"></span><span class="orbit-ring orbit-three"></span>
          <span class="orbit-dot orbit-dot-one"></span><span class="orbit-dot orbit-dot-two"></span>
          <div class="orbit-glyph"><BrandMark :size="46" /></div>
          <span class="orbit-mini mini-file"><FileCheck2 :size="24" /></span>
          <span class="orbit-mini mini-book"><BookOpen :size="22" /></span>
        </div>
        <h1>你的资料，<br><span>随问随懂。</span></h1>
        <p>上传学习资料，建立私人知识库。<br>从原文找到答案，把阅读变成理解。</p>
      </div>
      <p class="auth-note"><ShieldCheck :size="16" /> 每个账号拥有独立的学习空间</p>
    </section>
    <section class="auth-content">
      <div class="auth-tools">
        <div class="brand mobile-only"><BrandMark /><strong>Nexus<span>AI</span></strong></div>
        <button class="icon-button" type="button" :aria-label="theme.theme === 'dark' ? '切换浅色模式' : '切换深色模式'" @click="theme.toggle">
          <Sun v-if="theme.theme === 'dark'" :size="19" /><Moon v-else :size="19" />
        </button>
      </div>
      <div class="auth-card">
        <h2>{{ registering ? '创建你的账号' : '欢迎回来' }}</h2>
        <p class="muted">{{ registering ? '每个邮箱只能注册一个账号。' : '请使用注册时填写的完整邮箱登录。' }}</p>
        <form class="form-stack" @submit.prevent="submit">
          <label v-if="registering" class="field">显示名称
            <input v-model.trim="displayName" required maxlength="80" autocomplete="nickname" placeholder="希望被怎么称呼">
          </label>
          <label class="field">邮箱
            <input v-model.trim="email" type="email" :autocomplete="registering ? 'email' : 'username'"
              required maxlength="254" placeholder="name@example.com">
          </label>
          <label class="field">密码
            <div class="password-field">
              <input v-model="password" :type="visible ? 'text' : 'password'" :autocomplete="registering ? 'new-password' : 'current-password'"
                :minlength="registering ? 8 : 1" maxlength="128" required :placeholder="registering ? '至少 8 个字符' : '输入密码'">
              <button class="icon-button small" type="button" :aria-label="visible ? '隐藏密码' : '显示密码'" @click="visible = !visible">
                <EyeOff v-if="visible" :size="17" /><Eye v-else :size="17" />
              </button>
            </div>
          </label>
          <p v-if="error" class="inline-error" role="alert">{{ error }}</p>
          <button class="button primary auth-submit" type="submit" :disabled="busy">
            {{ registering ? '注册' : '登录' }}<LoaderCircle v-if="busy" class="spin" :size="18" /><ArrowRight v-else :size="18" />
          </button>
        </form>
        <div class="auth-switch">
          {{ registering ? '已有账号？' : '第一次使用 NexusAI？' }}
          <RouterLink :to="{ name: registering ? 'login' : 'register', query: route.query }">{{ registering ? '登录' : '创建账号' }}</RouterLink>
        </div>
      </div>
    </section>
  </main>
</template>

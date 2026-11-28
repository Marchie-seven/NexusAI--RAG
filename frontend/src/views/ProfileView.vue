<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { KeyRound, LoaderCircle, LogOut, UserRound } from '@lucide/vue'
import { api } from '../api'
import { messageOf } from '../api/client'
import EmptyState from '../components/EmptyState.vue'
import Modal from '../components/Modal.vue'
import { dateText } from '../composables/format'
import { useAlerts, useAuth } from '../stores'

const auth = useAuth()
const alerts = useAlerts()
const router = useRouter()
const displayName = ref(auth.user?.display_name || '')
const currentPassword = ref('')
const newPassword = ref('')
const repeatedPassword = ref('')
const loading = ref(false)
const busy = ref('')
const error = ref('')
const profileError = ref('')
const passwordError = ref('')
const logoutOpen = ref(false)
const initials = computed(() => Array.from(auth.user?.display_name || '学')[0])

async function load() {
  loading.value = true
  error.value = ''
  try {
    auth.user = await api.profile()
    displayName.value = auth.user.display_name
  } catch (cause) {
    error.value = messageOf(cause)
  } finally {
    loading.value = false
  }
}
onMounted(load)

async function save() {
  if (busy.value || !displayName.value.trim()) return
  busy.value = 'profile'
  profileError.value = ''
  try {
    auth.user = await api.updateProfile(displayName.value.trim())
    alerts.show('个人信息已保存。')
  } catch (cause) {
    profileError.value = messageOf(cause)
  } finally {
    busy.value = ''
  }
}

async function signOut() {
  if (busy.value) return
  busy.value = 'logout'
  try {
    await api.logout()
    auth.clear()
    alerts.show('已退出登录。')
    await router.replace({ name: 'login' })
  } catch (cause) {
    alerts.show(messageOf(cause), true)
  } finally {
    busy.value = ''
    logoutOpen.value = false
  }
}

async function changePassword() {
  if (busy.value) return
  passwordError.value = ''
  if (newPassword.value !== repeatedPassword.value) {
    passwordError.value = '两次输入的新密码不一致。'
    return
  }
  busy.value = 'password'
  try {
    await api.changePassword(currentPassword.value, newPassword.value)
    auth.clear()
    alerts.show('密码已更新，请使用新密码登录。')
    await router.replace({ name: 'login' })
  } catch (cause) {
    passwordError.value = messageOf(cause)
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <section class="page-view narrow-page">
    <div class="page-heading">
      <div><h1>个人中心</h1><p>管理你的显示名称、密码和登录状态。</p></div>
      <button class="button secondary" @click="logoutOpen = true"><LogOut :size="17" />退出登录</button>
    </div>
    <EmptyState v-if="loading && !auth.user" loading />
    <EmptyState v-else-if="error" title="个人信息加载失败" :text="error" error><button class="button secondary" @click="load">重试</button></EmptyState>
    <template v-else-if="auth.user">
      <section class="settings-card">
        <div class="settings-title"><UserRound :size="21" /><h2>个人资料</h2></div>
        <div class="profile-avatar"><span class="avatar">{{ initials }}</span><div><strong>{{ auth.user.display_name }}</strong><p class="muted">加入于 {{ dateText(auth.user.created_at) }}</p></div></div>
        <form class="form-stack profile-form" @submit.prevent="save">
          <label class="field">邮箱<input :value="auth.user.email" readonly type="email"></label>
          <label class="field">显示名称<input v-model.trim="displayName" maxlength="80" autocomplete="nickname" required></label>
          <p v-if="profileError" class="inline-error" role="alert">{{ profileError }}</p>
          <button class="button primary" :disabled="!!busy || !displayName || displayName === auth.user.display_name"><LoaderCircle v-if="busy === 'profile'" class="spin" :size="16" />保存资料</button>
        </form>
      </section>
      <section class="settings-card">
        <div class="settings-title"><KeyRound :size="21" /><h2>修改密码</h2></div>
        <p class="muted">修改后，所有设备上的当前会话将退出。</p>
        <form class="form-stack profile-form" @submit.prevent="changePassword">
          <label class="field">当前密码<input v-model="currentPassword" type="password" autocomplete="current-password" maxlength="128" required></label>
          <label class="field">新密码<input v-model="newPassword" type="password" autocomplete="new-password" minlength="8" maxlength="128" required></label>
          <label class="field">确认新密码<input v-model="repeatedPassword" type="password" autocomplete="new-password" minlength="8" maxlength="128" required></label>
          <p v-if="passwordError" class="inline-error" role="alert">{{ passwordError }}</p>
          <button class="button primary" :disabled="!!busy"><LoaderCircle v-if="busy === 'password'" class="spin" :size="16" />更新密码</button>
        </form>
      </section>
    </template>
    <Modal v-if="logoutOpen" title="退出登录" :locked="busy === 'logout'" @close="logoutOpen = false">
      <p class="muted">确定退出当前会话？</p>
      <template #footer>
        <button class="button secondary" :disabled="!!busy" @click="logoutOpen = false">取消</button>
        <button class="button primary" :disabled="!!busy" @click="signOut"><LoaderCircle v-if="busy === 'logout'" class="spin" :size="16" />退出登录</button>
      </template>
    </Modal>
  </section>
</template>

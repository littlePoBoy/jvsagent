<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

import App from './App.vue'
import LoginGate from './components/LoginGate.vue'
import { fetchAuthStatus } from './composables/useAuth'

const isChecking = ref(true)
const authenticated = ref(false)

async function checkAuth() {
  try {
    const status = await fetchAuthStatus()
    authenticated.value = status.authenticated
  } catch {
    authenticated.value = false
  } finally {
    isChecking.value = false
  }
}

function handleAuthenticated() {
  authenticated.value = true
}

function handleUnauthorized() {
  authenticated.value = false
}

onMounted(() => {
  window.addEventListener('jvs:unauthorized', handleUnauthorized)
  void checkAuth()
})

onBeforeUnmount(() => {
  window.removeEventListener('jvs:unauthorized', handleUnauthorized)
})
</script>

<template>
  <div v-if="isChecking" class="auth-loading" aria-live="polite">
    正在验证访问权限…
  </div>
  <LoginGate v-else-if="!authenticated" @authenticated="handleAuthenticated" />
  <App v-else @logout="handleUnauthorized" />
</template>

<style scoped>
.auth-loading {
  display: grid;
  place-items: center;
  min-height: 100vh;
  color: #737373;
  font-size: 14px;
}
</style>

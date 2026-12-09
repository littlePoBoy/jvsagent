<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'

import { login } from '../composables/useAuth'

const emit = defineEmits<{ authenticated: [] }>()

const password = ref('')
const error = ref('')
const isSubmitting = ref(false)
const passwordInput = ref<HTMLInputElement | null>(null)

onMounted(() => {
  nextTick(() => passwordInput.value?.focus())
})

async function submit() {
  const value = password.value
  if (!value.trim()) {
    error.value = '请输入访问密码'
    return
  }

  isSubmitting.value = true
  error.value = ''
  try {
    await login(value)
    emit('authenticated')
  } catch (err) {
    error.value = err instanceof Error ? err.message : '登录失败'
    password.value = ''
    passwordInput.value?.focus()
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <main class="login-shell">
    <form class="login-card" @submit.prevent="submit">
      <div class="login-brand">
        <span class="brand-mark" aria-hidden="true">J</span>
        <div>
          <p class="eyebrow">DEVICE INTELLIGENCE</p>
          <h1>JVS Agent</h1>
        </div>
      </div>

      <p class="login-hint">请输入访问密码后继续</p>

      <label class="login-label" for="access-password">访问密码</label>
      <input
        id="access-password"
        ref="passwordInput"
        v-model="password"
        class="login-input"
        type="password"
        name="password"
        autocomplete="current-password"
        maxlength="256"
        :disabled="isSubmitting"
      />

      <p v-if="error" class="login-error" role="alert">{{ error }}</p>

      <button class="login-submit" type="submit" :disabled="isSubmitting || !password.trim()">
        {{ isSubmitting ? '验证中…' : '进入' }}
      </button>
    </form>
  </main>
</template>

<style scoped>
.login-shell {
  display: grid;
  place-items: center;
  min-height: 100vh;
  padding: 24px;
  background:
    radial-gradient(circle at 50% 0%, rgba(13, 13, 13, 0.06), transparent 42%),
    #fcfcfc;
}

.login-card {
  width: min(360px, 100%);
  padding: 30px 28px 26px;
  border: 1px solid #e5e5e5;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 18px 50px rgba(0, 0, 0, 0.08);
}

.login-brand {
  display: flex;
  align-items: center;
  gap: 10px;
}

.login-brand h1 {
  margin: 0;
  font-size: 18px;
  line-height: 1.2;
}

.login-brand .eyebrow {
  margin: 0 0 2px;
  color: #8c8c8c;
  font-size: 9px;
  font-weight: 600;
  letter-spacing: 0.12em;
}

.login-hint {
  margin: 22px 0 18px;
  color: #737373;
  font-size: 13px;
}

.login-label {
  display: block;
  margin-bottom: 7px;
  color: #404040;
  font-size: 12px;
  font-weight: 600;
}

.login-input {
  width: 100%;
  height: 40px;
  padding: 0 12px;
  border: 1px solid #d4d4d4;
  border-radius: 9px;
  background: #fcfcfc;
  color: #0d0d0d;
  font: inherit;
  outline: none;
}

.login-input:focus {
  border-color: #0d0d0d;
  background: #ffffff;
}

.login-error {
  margin: 10px 0 0;
  color: #c02626;
  font-size: 12px;
}

.login-submit {
  width: 100%;
  height: 40px;
  margin-top: 18px;
  border: 0;
  border-radius: 9px;
  background: #0d0d0d;
  color: #ffffff;
  font-weight: 600;
}

.login-submit:not(:disabled):hover {
  background: #262626;
}
</style>

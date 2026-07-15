<template>
  <div class="login-page">
    <div class="login-card">
      <h1>智汇电商</h1>
      <p class="subtitle">多智能体协同决策系统</p>
      <form @submit.prevent="handleLogin">
        <div class="field">
          <label>用户名</label>
          <input v-model="username" type="text" placeholder="输入用户名" required autofocus />
        </div>
        <div class="field">
          <label>密码</label>
          <input v-model="password" type="password" placeholder="输入密码" required />
        </div>
        <button type="submit" :disabled="loading">
          {{ loading ? '登录中...' : '登 录' }}
        </button>
        <p v-if="error" class="error">{{ error }}</p>
      </form>
      <div class="hint">
        <p>测试账号:</p>
        <p>admin / admin123 (运营总监)</p>
        <p>analyst / analyst123 (数据分析师)</p>
        <p>visitor / visitor123 (普通访客)</p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { login } from '../api'

const router = useRouter()
const username = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')

async function handleLogin() {
  error.value = ''
  loading.value = true
  try {
    const res = await login(username.value, password.value)
    const d = res.data.data
    localStorage.setItem('token', d.access_token)
    localStorage.setItem('username', d.username)
    localStorage.setItem('role', d.role)
    localStorage.setItem('permissions', JSON.stringify(d.permissions || []))
    router.push('/chat')
  } catch (e) {
    error.value = e.response?.data?.detail || e.response?.data?.message || '登录失败'
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f7f8fa;
}
.login-card {
  background: #fff;
  border-radius: 12px;
  padding: 40px;
  width: 400px;
  box-shadow: 0 4px 24px rgba(0,0,0,0.06);
  border: 1px solid #eef0f2;
}
.login-card h1 { text-align: center; font-size: 24px; margin-bottom: 4px; color: #2d3436; }
.subtitle { text-align: center; color: #909399; font-size: 13px; margin-bottom: 28px; }
.field { margin-bottom: 16px; }
.field label { display: block; font-size: 13px; color: #5a6268; margin-bottom: 6px; }
.field input {
  width: 100%; padding: 10px 14px; border: 1px solid #dde1e6;
  border-radius: 8px; font-size: 14px; outline: none; transition: border-color .2s, box-shadow .2s;
  background: #fafbfc;
}
.field input:focus { border-color: #4a9eff; box-shadow: 0 0 0 3px rgba(74,158,255,0.1); }
button {
  width: 100%; padding: 12px; background: #4a9eff;
  color: #fff; border: none; border-radius: 8px; font-size: 15px;
  cursor: pointer; margin-top: 8px; transition: background .2s;
}
button:hover { background: #3c86e6; }
button:disabled { opacity: 0.6; cursor: not-allowed; }
.error { color: #e85d5d; text-align: center; margin-top: 12px; font-size: 13px; }
.hint { margin-top: 24px; padding: 12px; background: #f8f9fa; border-radius: 8px; font-size: 12px; color: #868e96; line-height: 1.6; }
.hint p:first-child { color: #4a9eff; font-weight: 600; margin-bottom: 4px; }
</style>

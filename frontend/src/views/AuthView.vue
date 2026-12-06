<template>
  <div class="auth-page">
    <div class="auth-split">
      <section class="auth-stage" aria-labelledby="auth-hero-title">
        <span class="auth-orb auth-orb-a" aria-hidden="true"></span>
        <span class="auth-orb auth-orb-b" aria-hidden="true"></span>
        <div class="auth-stage-inner">
          <div class="auth-brand animate-in">
            <span class="brand-mark"><AppIcon name="bag" :size="16" /></span>
            <span class="auth-brand-name">电商产品运营助手</span>
          </div>

          <div class="auth-hero animate-in" style="--delay: 60ms">
            <p class="auth-eyebrow">AI CONTENT OPERATIONS</p>
            <h1 id="auth-hero-title">把一件商品，<br />做成可发布的爆款笔记。</h1>
            <p class="auth-hero-desc">
              商品资料库、AI 选题、文案审阅、配图重绘与跨平台数据回收，
              每一步都清晰可控。
            </p>
          </div>

          <ol class="auth-steps stagger" style="--delay: 120ms">
            <li v-for="(step, index) in steps" :key="step.title">
              <span class="auth-step-no mono">{{ String(index + 1).padStart(2, '0') }}</span>
              <div>
                <strong>{{ step.title }}</strong>
                <span>{{ step.desc }}</span>
              </div>
            </li>
          </ol>

          <p class="auth-footnote animate-in" style="--delay: 260ms">数据仅保存在你的私有工作台，支持本地 Docker 部署。</p>
        </div>
      </section>

      <section class="auth-form-pane">
        <div class="auth-form-inner animate-in" style="--delay: 120ms">
          <div class="auth-form-head">
            <h2>{{ isLoginMode ? '登录工作台' : '创建工作台账号' }}</h2>
            <p>{{ isLoginMode ? '输入账号密码进入你的电商运营工作台。' : '用户名至少 3 个字符，密码至少 6 位。' }}</p>
          </div>

          <form class="stack-md" novalidate @submit.prevent="submit">
            <div class="field">
              <label class="field-label" for="auth-username">用户名</label>
              <input
                id="auth-username"
                ref="usernameRef"
                v-model="form.username"
                name="username"
                type="text"
                class="input"
                autocomplete="username"
                placeholder="请输入用户名"
                :aria-invalid="Boolean(errors.username)"
                :aria-describedby="errors.username ? 'auth-username-error' : undefined"
                required
                minlength="3"
                @input="errors.username = ''"
              />
              <span v-if="errors.username" id="auth-username-error" class="field-error">{{ errors.username }}</span>
            </div>

            <div class="field">
              <label class="field-label" for="auth-password">密码</label>
              <div class="pwd-wrap">
                <input
                  id="auth-password"
                  v-model="form.password"
                  name="password"
                  :type="showPassword ? 'text' : 'password'"
                  class="input pwd-input"
                  :autocomplete="isLoginMode ? 'current-password' : 'new-password'"
                  placeholder="请输入密码"
                  :aria-invalid="Boolean(errors.password)"
                  :aria-describedby="errors.password ? 'auth-password-error' : undefined"
                  required
                  minlength="6"
                  @input="errors.password = ''"
                />
                <button
                  type="button"
                  class="icon-btn pwd-toggle"
                  :aria-label="showPassword ? '隐藏密码' : '显示密码'"
                  :aria-pressed="showPassword"
                  @click="showPassword = !showPassword"
                >
                  <AppIcon :name="showPassword ? 'eye-off' : 'eye'" :size="16" />
                </button>
              </div>
              <span v-if="errors.password" id="auth-password-error" class="field-error">{{ errors.password }}</span>
            </div>

            <div v-if="error" class="auth-error" role="alert">
              <AppIcon name="alert" :size="15" />
              <span>{{ error }}</span>
            </div>

            <button type="submit" class="btn btn-primary btn-lg btn-block auth-btn" :disabled="auth.loading">
              <AppIcon v-if="auth.loading" name="refresh" :size="15" class="spin" />
              {{ auth.loading ? '处理中…' : isLoginMode ? '进入工作台' : '注册并进入' }}
            </button>
          </form>

          <p class="auth-switch">
            <template v-if="isLoginMode">
              还没有账号？
              <button type="button" class="auth-link" @click="toggleMode(false)">立即注册</button>
            </template>
            <template v-else>
              已有账号？
              <button type="button" class="auth-link" @click="toggleMode(true)">返回登录</button>
            </template>
          </p>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import { auth } from '@/stores/auth'
import { apiErrorMessage } from '@/api/client'
import { toast } from '@/stores/toast'

const router = useRouter()
const route = useRoute()

const isLoginMode = ref(true)
const showPassword = ref(false)
const error = ref('')
const usernameRef = ref(null)
const form = reactive({ username: '', password: '' })
const errors = reactive({ username: '', password: '' })

const steps = [
  { title: '匹配商品资料', desc: '从资料库自动召回卖点与实拍图' },
  { title: '选定爆款标题', desc: '按小红书 / 抖音 / 公众号风格生成候选' },
  { title: '流式审阅文案与配图', desc: '支持定向修改意见重写与单图重绘' },
  { title: '发布与数据复盘', desc: '一键提交并追踪 RQIC 综合表现评分' }
]

function toggleMode(login) {
  isLoginMode.value = login
  error.value = ''
  errors.username = ''
  errors.password = ''
}

function validate() {
  const username = form.username.trim()
  if (username.length < 3) {
    errors.username = '用户名至少 3 个字符'
    return false
  }
  if (form.password.length < 6) {
    errors.password = '密码至少 6 位'
    return false
  }
  return true
}

async function submit() {
  if (auth.loading) return
  error.value = ''
  if (!validate()) return

  try {
    if (isLoginMode.value) {
      await auth.signIn(form.username.trim(), form.password)
    } else {
      await auth.signUp(form.username.trim(), form.password)
      toast.success('账号已创建，欢迎使用')
    }
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/studio'
    router.replace(redirect)
  } catch (err) {
    error.value = apiErrorMessage(err, isLoginMode.value ? '登录失败' : '注册失败')
  }
}

onMounted(() => {
  usernameRef.value?.focus()
})
</script>

<style scoped>
.auth-page {
  min-height: 100dvh;
  overflow: auto;
  background: var(--bg-canvas);
}

.auth-split {
  min-height: 100dvh;
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(420px, 520px);
}

.auth-stage {
  position: relative;
  display: flex;
  align-items: center;
  padding: 56px 64px;
  background: var(--bg-canvas);
  border-right: 1px solid var(--border);
  overflow: hidden;
}

.auth-stage::after {
  content: none;
}

.auth-orb {
  display: none;
}

.auth-orb-a {
  width: 320px;
  height: 320px;
  left: -100px;
  top: -120px;
  background: rgba(216, 56, 47, 0.16);
  animation: float-y 10s ease-in-out infinite;
}

.auth-orb-b {
  width: 260px;
  height: 260px;
  right: -60px;
  bottom: -90px;
  background: rgba(27, 95, 193, 0.12);
  animation: float-y 13s ease-in-out infinite reverse;
}

.auth-stage-inner {
  position: relative;
  z-index: 1;
  width: min(560px, 100%);
}

.auth-brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.auth-brand-name {
  font-size: var(--text-sm);
  font-weight: 700;
  letter-spacing: -0.015em;
}

.auth-eyebrow {
  margin-bottom: 10px;
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.14em;
  color: var(--accent-strong);
}

.auth-hero {
  margin-top: 44px;
  max-width: 520px;
}

.auth-hero h1 {
  font-size: clamp(30px, 3.2vw, 40px);
  line-height: 1.18;
  font-weight: 700;
  letter-spacing: -0.035em;
}

.auth-hero-desc {
  margin-top: 16px;
  font-size: var(--text-md);
  line-height: 1.7;
  color: var(--ink-2);
  max-width: 44ch;
}

.auth-steps {
  list-style: none;
  margin: 40px 0 0;
  padding-top: 26px;
  border-top: 1px solid var(--border);
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 20px 28px;
  max-width: 560px;
}

.auth-steps li {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.auth-step-no {
  font-size: var(--text-2xs);
  font-weight: 700;
  color: var(--accent);
  padding-top: 3px;
}

.auth-steps strong {
  display: block;
  font-size: var(--text-sm);
  font-weight: 650;
}

.auth-steps span {
  display: block;
  margin-top: 2px;
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--ink-3);
}

.auth-footnote {
  margin-top: 44px;
  font-size: var(--text-xs);
  color: var(--ink-4);
}

.auth-form-pane {
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 56px 52px;
  background: var(--bg-surface);
}

.auth-form-inner {
  width: min(380px, 100%);
  margin: 0 auto;
  padding: 30px 28px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--r-xl);
  background: var(--bg-surface);
  box-shadow: var(--shadow-sm);
}

.auth-form-head {
  margin-bottom: 24px;
}

.auth-form-head h2 {
  font-size: var(--text-2xl);
  font-weight: 700;
  letter-spacing: -0.03em;
}

.auth-form-head p {
  margin-top: 6px;
  font-size: var(--text-sm);
  color: var(--ink-3);
}

.pwd-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

.pwd-input {
  padding-right: 40px;
}

.pwd-toggle {
  position: absolute;
  right: 3px;
  width: 32px;
  height: 32px;
}

.auth-error {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  border-radius: var(--r-md);
  background: var(--danger-soft);
  border: 1px solid var(--danger-border);
  color: var(--danger);
  font-size: var(--text-sm);
  line-height: 1.5;
}

.auth-btn {
  margin-top: 4px;
}

.auth-switch {
  margin-top: 20px;
  text-align: center;
  font-size: var(--text-sm);
  color: var(--ink-3);
}

.auth-link {
  border: 0;
  padding: 0 2px;
  background: transparent;
  color: var(--accent-strong);
  font-weight: 650;
}

.auth-link:hover {
  text-decoration: underline;
  text-underline-offset: 3px;
}

@media (max-width: 900px) {
  .auth-split {
    grid-template-columns: 1fr;
  }

  .auth-stage {
    padding: 32px 24px 28px;
    border-right: 0;
    border-bottom: 1px solid var(--border);
  }

  .auth-hero {
    margin-top: 24px;
  }

  .auth-hero h1 {
    font-size: 26px;
  }

  .auth-hero-desc {
    font-size: var(--text-sm);
  }

  .auth-steps {
    display: none;
  }

  .auth-footnote {
    display: none;
  }

  .auth-form-pane {
    padding: 32px 24px 48px;
  }
}
</style>

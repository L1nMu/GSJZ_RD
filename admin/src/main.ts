import 'element-plus/dist/index.css'
import './styles/global.css'

import ElementPlus from 'element-plus'
import { createPinia } from 'pinia'
import { createApp } from 'vue'

import { setHttpHooks } from './api/http'
import App from './App.vue'
import { createAppRouter } from './router'
import { useAuthStore } from './stores/auth'

const app = createApp(App)
const pinia = createPinia()
app.use(pinia)
const router = createAppRouter()
app.use(router)
app.use(ElementPlus)

const auth = useAuthStore(pinia)
setHttpHooks({
  getToken: () => auth.token,
  onUnauthorized: () => {
    auth.logout()
    const current = router.currentRoute.value
    if (current.name !== 'login') {
      void router.replace({ name: 'login', query: { redirect: current.fullPath } })
    }
  },
  onPasswordChangeRequired: () => {
    void router.replace({ name: 'change-password' })
  },
})

app.mount('#app')

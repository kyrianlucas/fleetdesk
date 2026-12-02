import { createApp } from 'vue'
import { createPinia } from 'pinia'

import App from './App.vue'
import router from './router'
import './styles.css'

const app = createApp(App)
app.use(createPinia()) // shared state, e.g. "who is logged in"
app.use(router) // which page to show for which URL
app.mount('#app')

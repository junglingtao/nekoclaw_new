import { createApp } from 'vue'
import App from './App.vue'
import './assets/index.css'
import 'katex/dist/katex.min.css'
import { installCodeCopyDelegate } from './utils/clipboard'

// 全局事件代理：处理 markdown 代码块的「复制」按钮
installCodeCopyDelegate()

createApp(App).mount('#app')

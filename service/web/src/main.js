import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import '@mdi/font/css/materialdesignicons.css'
import './site.css'
import App from './App.vue'

const routes = [
  { path: '/', redirect: '/visual/settlement' },
  { path: '/visual/settlement', component: () => import('./views/visual/public/settlement/index.vue') },
  { path: '/visual/commerce', component: () => import('./views/visual/public/commerce/index.vue') },
  { path: '/visual/land-statistics', component: () => import('./views/visual/public/land-statistics/index.vue') },
  { path: '/visual/population', meta: { administrative: true }, component: () => import('./views/visual/public/population/index.vue') },
  { path: '/:other(.*)*', redirect: '/' },
]
createApp(App).use(createRouter({ history: createWebHistory(), routes })).mount('#app')

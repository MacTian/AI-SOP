import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/Login.vue'),
  },
  {
    path: '/change-password',
    name: 'ChangePassword',
    component: () => import('../views/ChangePassword.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/',
    name: 'Dashboard',
    component: () => import('../views/Dashboard.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/sop-editor',
    name: 'SopEditor',
    component: () => import('../views/SopEditor.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/history',
    name: 'History',
    component: () => import('../views/History.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/training',
    name: 'Training',
    component: () => import('../views/Training.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/labeling',
    name: 'Labeling',
    component: () => import('../views/Labeling.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/model-training',
    name: 'ModelTraining',
    component: () => import('../views/ModelTraining.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/admin',
    name: 'Admin',
    component: () => import('../views/Admin.vue'),
    meta: { requiresAuth: true },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

function isTokenExpired(token) {
  try {
    const payload = JSON.parse(atob(token.split('.')[1]))
    return payload.exp * 1000 < Date.now()
  } catch {
    return true
  }
}

router.beforeEach((to, from, next) => {
  const token = localStorage.getItem('token')
  const pendingPasswordChange =
    localStorage.getItem('password_change_required') === 'true'
  if (to.meta.requiresAuth && (!token || isTokenExpired(token))) {
    localStorage.removeItem('token')
    localStorage.removeItem('password_change_required')
    next('/login')
  } else if (
    token
    && !isTokenExpired(token)
    && pendingPasswordChange
    && to.path !== '/change-password'
  ) {
    next('/change-password')
  } else if (
    to.path === '/change-password'
    && token
    && !isTokenExpired(token)
    && !pendingPasswordChange
  ) {
    next('/')
  } else if (to.path === '/login' && token && !isTokenExpired(token)) {
    next(pendingPasswordChange ? '/change-password' : '/')
  } else {
    next()
  }
})

export default router

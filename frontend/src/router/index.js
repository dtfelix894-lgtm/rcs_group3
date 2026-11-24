import { createRouter, createWebHashHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import SearchView from '../views/SearchView.vue'
import ProductDetailView from '../views/ProductDetailView.vue'
import CartView from '../views/CartView.vue'
import WishlistView from '../views/WishlistView.vue'
import OrdersView from '../views/OrdersView.vue'
import AccountView from '../views/AccountView.vue'
import AuthView from '../views/AuthView.vue'

const routes = [
  { path: '/', name: 'home', component: HomeView },
  { path: '/search', name: 'search', component: SearchView },
  { path: '/product/:itemId', name: 'product', component: ProductDetailView },
  { path: '/cart', name: 'cart', component: CartView },
  { path: '/wishlist', name: 'wishlist', component: WishlistView },
  { path: '/orders', name: 'orders', component: OrdersView },
  { path: '/account', name: 'account', component: AccountView },
  {
    path: '/auth/login',
    name: 'login',
    component: AuthView,
    meta: { minimalChrome: true, mode: 'login' },
  },
  {
    path: '/auth/register',
    name: 'register',
    component: AuthView,
    meta: { minimalChrome: true, mode: 'register' },
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
  scrollBehavior(to, from, savedPosition) {
    if (savedPosition) return savedPosition
    return { top: 0 }
  },
})

export default router

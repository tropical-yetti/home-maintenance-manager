import { createRouter, createWebHistory } from "vue-router";
import ForecastPage from "../pages/ForecastPage.vue";
import AssetsPage from "../pages/AssetsPage.vue";
import MaintenancePlansPage from "../pages/MaintenancePlansPage.vue";
import SuppliesPage from "../pages/SuppliesPage.vue";
import ExtraordinaryMaintenancesPage from "../pages/ExtraordinaryMaintenancesPage.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "forecast", component: ForecastPage },
    { path: "/assets", name: "assets", component: AssetsPage },
    { path: "/maintenance-plans", name: "maintenance-plans", component: MaintenancePlansPage },
    { path: "/supplies", name: "supplies", component: SuppliesPage },
    {
      path: "/extraordinary-maintenances",
      name: "extraordinary-maintenances",
      component: ExtraordinaryMaintenancesPage,
    },
  ],
});

export default router;

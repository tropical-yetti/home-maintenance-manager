import { createRouter, createWebHistory } from "vue-router";
import ForecastPage from "../pages/ForecastPage.vue";
import AppliancesPage from "../pages/AppliancesPage.vue";
import MaintenanceItemsPage from "../pages/MaintenanceItemsPage.vue";
import SuppliesPage from "../pages/SuppliesPage.vue";
import ExtraordinaryMaintenancesPage from "../pages/ExtraordinaryMaintenancesPage.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "forecast", component: ForecastPage },
    { path: "/appliances", name: "appliances", component: AppliancesPage },
    { path: "/maintenance-items", name: "maintenance-items", component: MaintenanceItemsPage },
    { path: "/supplies", name: "supplies", component: SuppliesPage },
    {
      path: "/extraordinary-maintenances",
      name: "extraordinary-maintenances",
      component: ExtraordinaryMaintenancesPage,
    },
  ],
});

export default router;

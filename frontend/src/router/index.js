import { createRouter, createWebHistory } from "vue-router";
import ForecastPage from "../pages/ForecastPage.vue";
import AssetsPage from "../pages/AssetsPage.vue";
import AssetAlmanacPage from "../pages/AssetAlmanacPage.vue";
import MaintenancePlansPage from "../pages/MaintenancePlansPage.vue";
import SuppliesPage from "../pages/SuppliesPage.vue";
import WorkOrdersPage from "../pages/WorkOrdersPage.vue";
import LocationsPage from "../pages/LocationsPage.vue";
import ServiceProvidersPage from "../pages/ServiceProvidersPage.vue";
import BudgetPage from "../pages/BudgetPage.vue";
import AnnualReviewPage from "../pages/AnnualReviewPage.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "forecast", component: ForecastPage },
    { path: "/assets", name: "assets", component: AssetsPage },
    { path: "/assets/:id/almanac", name: "asset-almanac", component: AssetAlmanacPage },
    { path: "/maintenance-plans", name: "maintenance-plans", component: MaintenancePlansPage },
    { path: "/supplies", name: "supplies", component: SuppliesPage },
    { path: "/work-orders", name: "work-orders", component: WorkOrdersPage },
    { path: "/locations", name: "locations", component: LocationsPage },
    { path: "/service-providers", name: "service-providers", component: ServiceProvidersPage },
    { path: "/budget", name: "budget", component: BudgetPage },
    { path: "/annual-review", name: "annual-review", component: AnnualReviewPage },
  ],
});

export default router;

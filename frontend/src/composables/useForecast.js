import { ref } from "vue";
import { api } from "../api/client.js";

// Module-scope ref: a singleton shared by every importer (App.vue's nav badge and
// ForecastPage.vue), equivalent to lifting state up to a common ancestor in React.
const forecast = ref([]);

function loadForecast() {
  return api
    .get("/forecast")
    .then((data) => {
      forecast.value = data;
    })
    .catch(() => {});
}

export function useForecast() {
  return { forecast, loadForecast };
}

export const ROLE_NAMES = {
  admin: "Administrator",
  inventory_manager: "Inventory manager",
  purchasing_manager: "Purchasing manager",
};

// The server enforces these; this only hides buttons that would be refused.
export const can = {
  importData: (role) => role === "admin",
  trainForecast: (role) => role === "admin" || role === "inventory_manager",
  managePrices: (role) => role === "admin" || role === "purchasing_manager",
  manageNews: (role) => role === "admin" || role === "purchasing_manager",
};

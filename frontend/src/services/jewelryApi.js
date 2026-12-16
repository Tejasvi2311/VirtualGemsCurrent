import { apiGet } from "./api";

export async function fetchJewelryItems() {
  return apiGet("/api/jewelry/all");
}

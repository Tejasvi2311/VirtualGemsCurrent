import { apiGet, apiUploadForm } from "./api";

export async function createPersonalizedTryOn({ imageFile, prompt = "", userId = null }) {
  const formData = new FormData();
  formData.append("image", imageFile);
  if (prompt?.trim()) formData.append("prompt", prompt.trim());
  if (userId != null) formData.append("user_id", String(userId));
  return apiUploadForm("/api/personalized", formData);
}

export async function fetchPersonalizedHistory(userId) {
  return apiGet(`/api/personalized/history?user_id=${encodeURIComponent(String(userId))}`);
}

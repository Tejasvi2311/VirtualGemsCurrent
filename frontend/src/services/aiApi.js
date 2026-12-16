import { apiPost, apiUploadFile } from "./api";

export async function detectFaceShape(file) {
  return apiUploadFile("/api/ai/face-shape", file, "file");
}

export async function getRecommendations(faceShape, limit = 6) {
  return apiPost("/api/ai/recommendations", {
    face_shape: faceShape,
    limit,
  });
}

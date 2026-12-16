import { apiUploadFile } from "./api";

export async function uploadImageFile(file) {
  return apiUploadFile("/api/upload", file, "file");
}

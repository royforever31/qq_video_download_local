import { invoke } from "@tauri-apps/api/core";

let apiBase = "http://127.0.0.1:9080/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBase}${path}`, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "请求失败");
  }
  return data as T;
}

export async function initApiPort(): Promise<void> {
  try {
    const port = await invoke<number>("get_api_port");
    apiBase = `http://127.0.0.1:${port}/api`;
  } catch {
    // 浏览器调试模式下没有 Tauri 环境，沿用默认端口
  }
}

export function getVideoUrl(filePath: string): string {
  return `${apiBase}/downloads/video?path=${encodeURIComponent(filePath)}`;
}

export async function focusMainWindow(): Promise<void> {
  try {
    await invoke("focus_main_window");
  } catch {
    // 浏览器调试模式下忽略
  }
}

export const api = {
  getAuthStatus: () =>
    request<{ logged_in: boolean; error?: string | null }>("/auth/status"),

  login: () => request<{ opened: boolean }>("/auth/login", { method: "POST" }),

  logout: () => request<{ success: boolean }>("/auth/logout", { method: "POST" }),

  installBrowser: () =>
    request<{ success: boolean }>("/browser/install", { method: "POST" }),

  createDownloads: (text: string) =>
    request<{ task_ids: number[] }>("/downloads", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    }),

  getDownloads: () => request<Task[]>("/downloads"),

  deleteDownloads: (taskIds: number[]) =>
    request<{ success: boolean }>("/downloads", {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ task_ids: taskIds }),
    }),

  openFolder: () =>
    request<{ success: boolean }>("/downloads/open_folder", { method: "POST" }),

  revealFile: (filePath: string) =>
    request<{ success: boolean }>("/downloads/reveal", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ file_path: filePath }),
    }),

  getHistory: (offset: number, limit: number) =>
    request<{ items: Task[]; has_more: boolean }>(
      `/history?offset=${offset}&limit=${limit}`,
    ),

  getSettings: () => request<{ port: number }>("/settings"),

  updateSettings: (port: number) =>
    request<{ success: boolean }>("/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ port }),
    }),
};

export type Task = {
  id: number;
  source_url: string;
  platform: string;
  video_id: string;
  title: string;
  author: string;
  status: string;
  progress: number;
  error: string;
  file_path: string;
  width?: number;
  height?: number;
  created_at: number;
};

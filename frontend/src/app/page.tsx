"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Textarea } from "@/components/ui/textarea";
import { api, chooseDownloadDir, focusMainWindow, getVideoUrl, initApiPort, type Task } from "@/lib/api";

const ACTIVE_STATUSES = ["queued", "parsing", "downloading"];
const PAGE_SIZE = 20;
const HISTORY_FETCH_BATCH = 200;

function formatTime(timestamp: number): string {
  if (!timestamp) return "—";
  const date = new Date(timestamp * 1000);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function getPageNumbers(current: number, total: number): (number | "ellipsis")[] {
  if (total <= 7) {
    return Array.from({ length: total }, (_, index) => index + 1);
  }
  const pages = [...new Set([1, total, current - 1, current, current + 1])]
    .filter((page) => page >= 1 && page <= total)
    .sort((a, b) => a - b);
  const result: (number | "ellipsis")[] = [];
  let previous = 0;
  for (const page of pages) {
    if (page - previous > 1) result.push("ellipsis");
    result.push(page);
    previous = page;
  }
  return result;
}

function Pagination({
  page,
  totalPages,
  total,
  onChange,
}: {
  page: number;
  totalPages: number;
  total: number;
  onChange: (page: number) => void;
}) {
  const pages = getPageNumbers(page, totalPages);
  const buttonClass =
    "flex h-7 min-w-7 items-center justify-center rounded-md border px-2 text-xs transition-colors disabled:cursor-not-allowed disabled:opacity-40";

  return (
    <div className="flex shrink-0 items-center justify-between gap-3 pt-1">
      <span className="text-xs text-zinc-500">
        共 {total} 条，每页 {PAGE_SIZE} 条
      </span>
      <div className="flex items-center gap-1">
        <button
          type="button"
          className={`${buttonClass} border-zinc-200 text-zinc-700 hover:bg-zinc-50`}
          disabled={page <= 1}
          onClick={() => onChange(page - 1)}
        >
          上一页
        </button>
        {pages.map((item, index) =>
          item === "ellipsis" ? (
            <span key={`ellipsis-${index}`} className="px-1 text-xs text-zinc-400">
              …
            </span>
          ) : (
            <button
              key={item}
              type="button"
              className={`${buttonClass} ${
                item === page
                  ? "border-zinc-900 bg-zinc-900 text-white"
                  : "border-zinc-200 text-zinc-700 hover:bg-zinc-50"
              }`}
              onClick={() => onChange(item)}
            >
              {item}
            </button>
          ),
        )}
        <button
          type="button"
          className={`${buttonClass} border-zinc-200 text-zinc-700 hover:bg-zinc-50`}
          disabled={page >= totalPages}
          onClick={() => onChange(page + 1)}
        >
          下一页
        </button>
      </div>
    </div>
  );
}

const STATUS_LABEL: Record<string, string> = {
  queued: "排队中",
  parsing: "解析中",
  downloading: "下载中",
  success: "已完成",
  failed: "失败",
};

function statusVariant(status: string): "default" | "success" | "destructive" {
  if (status === "success") return "success";
  if (status === "failed") return "destructive";
  return "default";
}

function TaskRow({
  task,
  onPlay,
  onError,
}: {
  task: Task;
  onPlay: (task: Task) => void;
  onError: (message: string) => void;
}) {
  const title = task.title || task.source_url;
  const tooltip = task.error ? `${title}\n${task.error}` : title;
  const canOpen = task.status === "success" && Boolean(task.file_path);

  const handleReveal = async () => {
    try {
      await api.revealFile(task.file_path);
    } catch (e) {
      onError(e instanceof Error ? e.message : "打开目录失败");
    }
  };

  return (
    <div
      className={`flex items-center gap-3 rounded-lg border border-zinc-200 px-3 py-2 ${
        canOpen ? "cursor-pointer hover:bg-zinc-50" : ""
      }`}
      onDoubleClick={() => canOpen && onPlay(task)}
    >
      <span className="w-32 shrink-0 truncate text-xs text-zinc-500 tabular-nums">
        {formatTime(task.created_at)}
      </span>
      <p className="min-w-0 flex-1 truncate text-sm" title={tooltip}>
        {task.error ? (
          <span className="text-red-600">{task.error}</span>
        ) : (
          title
        )}
      </p>
      {task.author && (
        <span className="w-32 shrink-0 truncate text-xs text-zinc-500">
          {task.author}
        </span>
      )}
      <span className="w-24 shrink-0 truncate text-xs text-zinc-500 tabular-nums">
        {task.width && task.height ? `${task.width}×${task.height}` : "—"}
      </span>
      {task.status === "downloading" && (
        <div className="w-24 shrink-0">
          <Progress value={task.progress} />
        </div>
      )}
      <Badge variant={statusVariant(task.status)}>
        {STATUS_LABEL[task.status] ?? task.status}
      </Badge>
      {canOpen && (
        <button
          type="button"
          onClick={handleReveal}
          onDoubleClick={(e) => e.stopPropagation()}
          className="shrink-0 rounded-lg border border-zinc-200 px-2 py-1 text-xs text-zinc-700 hover:bg-zinc-50"
        >
          打开目录
        </button>
      )}
    </div>
  );
}

export default function Home() {
  const [text, setText] = useState("");
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loggedIn, setLoggedIn] = useState<boolean | null>(null);
  const [loginPending, setLoginPending] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [envError, setEnvError] = useState("");
  const [installing, setInstalling] = useState(false);
  const [playingTask, setPlayingTask] = useState<Task | null>(null);
  const [videoRatio, setVideoRatio] = useState(0);
  const [videoSize, setVideoSize] = useState<{
    width: number;
    height: number;
  } | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [portText, setPortText] = useState("");
  const [downloadDir, setDownloadDir] = useState("");
  const [downloadDirText, setDownloadDirText] = useState("");
  const [settingsError, setSettingsError] = useState("");
  const [settingsSaved, setSettingsSaved] = useState(false);
  const [logoutConfirmOpen, setLogoutConfirmOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [history, setHistory] = useState<Task[]>([]);
  const [page, setPage] = useState(1);
  const prevStatuses = useRef(new Map<number, string>());

  const loadHistory = useCallback(async () => {
    try {
      const items: Task[] = [];
      let offset = 0;
      while (true) {
        const res = await api.getHistory(offset, HISTORY_FETCH_BATCH);
        items.push(...res.items);
        if (!res.has_more) break;
        offset += res.items.length;
      }
      setHistory(items);
    } catch {
      // 后端尚未就绪时忽略
    }
  }, []);

  const loadTasks = useCallback(async () => {
    try {
      const next = await api.getDownloads();
      let hasNewSuccess = false;
      for (const task of next) {
        if (
          task.status === "success" &&
          prevStatuses.current.get(task.id) !== "success"
        ) {
          hasNewSuccess = true;
        }
        prevStatuses.current.set(task.id, task.status);
      }
      setTasks(next);
      if (hasNewSuccess) {
        await loadHistory();
      }
    } catch {
      // 后端尚未就绪时忽略
    }
  }, [loadHistory]);

  useEffect(() => {
    (async () => {
      await initApiPort();
      for (let attempt = 0; attempt < 30; attempt++) {
        try {
          const [settings, res] = await Promise.all([
            api.getSettings(),
            api.getAuthStatus(),
          ]);
          setDownloadDir(settings.download_dir);
          if (res.error) {
            setEnvError(res.error);
            setLoggedIn(false);
            return;
          }
          setLoggedIn(res.logged_in);
          break;
        } catch {
          if (attempt === 29) {
            setLoggedIn(false);
            return;
          }
          await new Promise((resolve) => setTimeout(resolve, 500));
        }
      }
      await loadTasks();
      await loadHistory();
    })();
  }, [loadTasks, loadHistory]);

  const records = useMemo(() => {
    const taskVideoIds = new Set(
      tasks.map((task) => task.video_id).filter(Boolean),
    );
    const historyOnly = history.filter(
      (item) => !item.video_id || !taskVideoIds.has(item.video_id),
    );
    return [
      ...tasks.map((task) => ({ ...task, rowKey: `task-${task.id}` })),
      ...historyOnly.map((item) => ({
        ...item,
        rowKey: `history-${item.id}-${item.created_at}`,
      })),
    ].sort((a, b) => b.created_at - a.created_at);
  }, [tasks, history]);

  const totalPages = Math.max(1, Math.ceil(records.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const pageRecords = records.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE,
  );

  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  const computeVideoSize = useCallback((ratio: number) => {
    const maxWidth = window.innerWidth * 0.9;
    const maxHeight = window.innerHeight * 0.9;
    let width = maxWidth;
    let height = maxWidth / ratio;
    if (height > maxHeight) {
      height = maxHeight;
      width = maxHeight * ratio;
    }
    return { width, height };
  }, []);

  const handleLoadedMetadata = (
    e: React.SyntheticEvent<HTMLVideoElement>,
  ) => {
    const video = e.currentTarget;
    if (!video.videoWidth || !video.videoHeight) return;
    const ratio = video.videoWidth / video.videoHeight;
    setVideoRatio(ratio);
    setVideoSize(computeVideoSize(ratio));
  };

  useEffect(() => {
    setVideoRatio(0);
    setVideoSize(null);
  }, [playingTask]);

  useEffect(() => {
    if (!videoRatio) return;
    const handleResize = () => setVideoSize(computeVideoSize(videoRatio));
    window.addEventListener("resize", handleResize);
    return () => window.removeEventListener("resize", handleResize);
  }, [videoRatio, computeVideoSize]);

  const hasActive = tasks.some((task) => ACTIVE_STATUSES.includes(task.status));
  useEffect(() => {
    if (!hasActive) return;
    const timer = setInterval(loadTasks, 800);
    return () => clearInterval(timer);
  }, [hasActive, loadTasks]);

  useEffect(() => {
    if (!loginPending) return;
    const timer = setInterval(async () => {
      try {
        const res = await api.getAuthStatus();
        if (res.logged_in) {
          setLoggedIn(true);
          setLoginPending(false);
          focusMainWindow();
        }
      } catch {
        // 轮询失败时保持等待
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [loginPending]);

  const handleLogin = async () => {
    setError("");
    try {
      const res = await api.login();
      if (!res.opened) {
        setLoggedIn(true);
        return;
      }
      setLoginPending(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "登录启动失败");
    }
  };

  const handleInstallBrowser = async () => {
    setInstalling(true);
    setError("");
    try {
      await api.installBrowser();
      const res = await api.getAuthStatus();
      if (res.error) {
        setEnvError(res.error);
        setLoggedIn(false);
        return;
      }
      setEnvError("");
      setLoggedIn(res.logged_in);
      await loadTasks();
    } catch (e) {
      setError(e instanceof Error ? e.message : "安装失败");
    } finally {
      setInstalling(false);
    }
  };

  const handleDownload = async () => {
    if (!text.trim()) return;
    setSubmitting(true);
    setError("");
    try {
      await api.createDownloads(text);
      setText("");
      setPage(1);
      await loadTasks();
    } catch (e) {
      setError(e instanceof Error ? e.message : "提交失败");
    } finally {
      setSubmitting(false);
    }
  };

  const handleOpenSettings = async () => {
    setSettingsError("");
    setSettingsSaved(false);
    setSettingsOpen(true);
    try {
      const res = await api.getSettings();
      setPortText(String(res.port));
      setDownloadDirText(res.download_dir);
    } catch (e) {
      setSettingsError(e instanceof Error ? e.message : "读取设置失败");
    }
  };

  const handleChooseDownloadDir = async () => {
    setSettingsError("");
    try {
      const selected = await chooseDownloadDir(downloadDirText || undefined);
      if (selected) setDownloadDirText(selected);
    } catch {
      setSettingsError("选择文件夹失败，请手动输入路径");
    }
  };

  const handleSaveSettings = async () => {
    const port = Number(portText);
    if (!Number.isInteger(port) || port < 1 || port > 65535) {
      setSettingsError("端口需为 1 - 65535 的整数");
      return;
    }
    const dir = downloadDirText.trim();
    if (!dir) {
      setSettingsError("请填写下载目录");
      return;
    }
    setSettingsError("");
    try {
      const res = await api.updateSettings(port, dir);
      setDownloadDir(res.download_dir);
      setDownloadDirText(res.download_dir);
      setSettingsSaved(true);
    } catch (e) {
      setSettingsError(e instanceof Error ? e.message : "保存失败");
    }
  };

  const handleContextMenu = (e: React.MouseEvent<HTMLElement>) => {
    const target = e.target as HTMLElement;
    if (target.closest("textarea, input")) return;
    e.preventDefault();
  };

  const handleLogout = async () => {
    setLoggingOut(true);
    setSettingsError("");
    try {
      await api.logout();
      setLoginPending(false);
      const res = await api.getAuthStatus();
      setLoggedIn(res.logged_in);
      setLogoutConfirmOpen(false);
      setSettingsOpen(false);
    } catch (e) {
      setLogoutConfirmOpen(false);
      setSettingsError(e instanceof Error ? e.message : "退出登录失败");
    } finally {
      setLoggingOut(false);
    }
  };

  return (
    <main
      className="flex h-screen w-full flex-col gap-4 p-6"
      onContextMenu={handleContextMenu}
    >
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold">视频下载器</h1>
        <div className="flex items-center gap-3">
          {loggedIn === null ? (
            <span className="text-xs text-zinc-500">检查登录状态…</span>
          ) : loggedIn ? (
            <Badge variant="success">已登录抖音</Badge>
          ) : (
            <Button onClick={handleLogin} disabled={loginPending}>
              {loginPending ? "请在弹出的浏览器中完成登录" : "登录抖音"}
            </Button>
          )}
          <Button variant="outline" onClick={handleOpenSettings}>
            设置
          </Button>
        </div>
      </header>

      {envError && (
        <div className="flex items-center justify-between gap-4 rounded-lg bg-red-50 px-3 py-2">
          <span className="text-sm text-red-600">{envError}</span>
          <Button onClick={handleInstallBrowser} disabled={installing}>
            {installing ? "正在下载并安装…" : "安装 Chrome"}
          </Button>
        </div>
      )}

      <section className="flex flex-col gap-3">
        <Textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="粘贴抖音分享链接或文本，支持多条"
          rows={4}
        />
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex items-center justify-between gap-4">
          <span className="truncate text-sm text-zinc-500" title={downloadDir}>
            下载目录：{downloadDir || "加载中…"}
          </span>
          <Button
            size="lg"
            onClick={handleDownload}
            disabled={submitting || !text.trim()}
          >
            {submitting ? "提交中…" : "下载"}
          </Button>
        </div>
      </section>

      <section className="flex min-h-0 flex-1 flex-col gap-2">
        {records.length === 0 ? (
          <p className="text-sm text-zinc-500">暂无任务</p>
        ) : (
          <>
            <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
              {pageRecords.map((record) => (
                <TaskRow
                  key={record.rowKey}
                  task={record}
                  onPlay={setPlayingTask}
                  onError={setError}
                />
              ))}
            </div>
            <Pagination
              page={currentPage}
              totalPages={totalPages}
              total={records.length}
              onChange={setPage}
            />
          </>
        )}
      </section>

      <Dialog
        open={settingsOpen}
        title="设置"
        onClose={() => setSettingsOpen(false)}
        className="max-w-md"
      >
        <div className="flex flex-col gap-3">
          <label className="flex flex-col gap-1.5 text-sm">
            后端服务端口
            <Input
              value={portText}
              onChange={(e) => setPortText(e.target.value)}
              inputMode="numeric"
              placeholder="9080"
            />
          </label>
          <label className="flex flex-col gap-1.5 text-sm">
            下载目录
            <div className="flex gap-2">
              <Input
                value={downloadDirText}
                onChange={(e) => setDownloadDirText(e.target.value)}
                placeholder="~/Downloads/VideoDownloader"
              />
              <Button
                variant="outline"
                onClick={handleChooseDownloadDir}
                className="shrink-0"
              >
                选择文件夹
              </Button>
            </div>
          </label>
          <div className="flex flex-col gap-1.5">
            <span className="text-sm">抖音账号</span>
            <div className="flex items-center justify-between gap-4">
              <span className="text-xs text-zinc-500">
                {loggedIn ? "当前已登录抖音" : "当前未登录"}
              </span>
              <Button
                variant="outline"
                onClick={() => setLogoutConfirmOpen(true)}
                disabled={!loggedIn}
              >
                退出抖音号
              </Button>
            </div>
          </div>
          <p className="text-xs text-zinc-500">
            端口修改后需重启应用生效；下载目录保存后立即生效。
          </p>
          {settingsError && <p className="text-xs text-red-600">{settingsError}</p>}
          {settingsSaved && (
            <p className="text-xs text-emerald-700">
              已保存（下载目录立即生效，端口重启应用后生效）。
            </p>
          )}
          <div className="flex justify-end">
            <Button onClick={handleSaveSettings}>保存</Button>
          </div>
        </div>
      </Dialog>

      <Dialog
        open={logoutConfirmOpen}
        title="退出抖音号"
        onClose={() => !loggingOut && setLogoutConfirmOpen(false)}
      >
        <div className="flex flex-col gap-4">
          <p className="text-sm text-zinc-600">
            退出后需要重新扫码登录，确定退出当前抖音号吗？
          </p>
          <div className="flex justify-end gap-2">
            <Button
              variant="outline"
              onClick={() => setLogoutConfirmOpen(false)}
              disabled={loggingOut}
            >
              取消
            </Button>
            <Button onClick={handleLogout} disabled={loggingOut}>
              {loggingOut ? "正在退出…" : "确认退出"}
            </Button>
          </div>
        </div>
      </Dialog>

      <Dialog
        open={playingTask !== null}
        onClose={() => setPlayingTask(null)}
        bare
        className="max-w-none"
      >
        {playingTask && (
          <div
            className={`relative overflow-hidden rounded-xl ${
              videoSize ? "" : "h-[90vh] w-[90vw]"
            }`}
            style={videoSize ?? undefined}
          >
            <video
              key={playingTask.file_path}
              src={getVideoUrl(playingTask.file_path)}
              controls
              autoPlay
              onLoadedMetadata={handleLoadedMetadata}
              className={`h-full w-full bg-black ${
                videoSize ? "opacity-100" : "opacity-0"
              }`}
            />
            <button
              type="button"
              onClick={() => setPlayingTask(null)}
              aria-label="关闭"
              className="absolute right-2 top-2 flex h-8 w-8 items-center justify-center rounded-full bg-black/50 text-sm text-white transition-colors hover:bg-black/75"
            >
              ✕
            </button>
          </div>
        )}
      </Dialog>
    </main>
  );
}

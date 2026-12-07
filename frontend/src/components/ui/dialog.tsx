import type { ReactNode } from "react";

type DialogProps = {
  open: boolean;
  title?: string;
  onClose: () => void;
  className?: string;
  bare?: boolean;
  children: ReactNode;
};

export function Dialog({
  open,
  title,
  onClose,
  className = "max-w-sm",
  bare = false,
  children,
}: DialogProps) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      onClick={onClose}
    >
      <div
        className={`${bare ? "" : "w-full"} ${className} ${
          bare ? "" : "rounded-xl bg-white p-5 shadow-lg"
        }`}
        onClick={(e) => e.stopPropagation()}
      >
        {!bare && (
          <div className="mb-4 flex items-center justify-between gap-4">
            <h2 className="truncate text-base font-semibold">{title}</h2>
            <button
              type="button"
              onClick={onClose}
              className="shrink-0 text-sm text-zinc-500 hover:text-zinc-900"
            >
              关闭
            </button>
          </div>
        )}
        {children}
      </div>
    </div>
  );
}

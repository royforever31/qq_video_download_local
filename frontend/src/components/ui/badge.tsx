import type { ReactNode } from "react";

const VARIANTS = {
  default: "bg-zinc-100 text-zinc-700",
  success: "bg-emerald-50 text-emerald-700",
  destructive: "bg-red-50 text-red-600",
} as const;

type BadgeProps = {
  variant?: keyof typeof VARIANTS;
  children: ReactNode;
};

export function Badge({ variant = "default", children }: BadgeProps) {
  return (
    <span
      className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${VARIANTS[variant]}`}
    >
      {children}
    </span>
  );
}

import type { ButtonHTMLAttributes } from "react";

const VARIANTS = {
  default: "bg-zinc-900 text-white hover:bg-zinc-800",
  outline: "border border-zinc-200 bg-white text-zinc-900 hover:bg-zinc-50",
} as const;

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: keyof typeof VARIANTS;
};

export function Button({ variant = "default", className = "", ...props }: ButtonProps) {
  return (
    <button
      className={`inline-flex h-9 items-center justify-center rounded-lg px-4 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  );
}

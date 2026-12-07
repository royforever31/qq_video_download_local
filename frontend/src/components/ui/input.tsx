import type { InputHTMLAttributes } from "react";

export function Input({ className = "", ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={`h-9 w-full rounded-lg border border-zinc-200 px-3 text-sm outline-none transition-colors focus:border-zinc-400 ${className}`}
      {...props}
    />
  );
}

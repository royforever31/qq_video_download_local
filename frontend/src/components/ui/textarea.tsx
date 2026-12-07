import type { TextareaHTMLAttributes } from "react";

export function Textarea({
  className = "",
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={`w-full resize-none rounded-lg border border-zinc-200 p-3 text-sm outline-none transition-colors focus:border-zinc-400 ${className}`}
      {...props}
    />
  );
}

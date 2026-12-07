export function Progress({ value }: { value: number }) {
  const width = Math.min(100, Math.max(0, value));
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-100">
      <div
        className="h-full bg-zinc-900 transition-all"
        style={{ width: `${width}%` }}
      />
    </div>
  );
}

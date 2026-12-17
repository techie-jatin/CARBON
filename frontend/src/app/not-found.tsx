import Link from "next/link";

export default function NotFound() {
  return (
    <div className="min-h-dvh bg-black text-white flex flex-col items-center justify-center px-4 text-center space-y-4">
      <div className="font-mono text-xs tracking-widest uppercase text-[#666666]">
        404 · Not Found
      </div>
      <h1 className="text-xl font-medium text-white">Page not found</h1>
      <Link
        href="/"
        className="rounded-lg bg-white px-4 py-2 text-xs font-medium text-black hover:bg-[#E5E5E5] transition-colors"
      >
        Back to CARBON
      </Link>
    </div>
  );
}

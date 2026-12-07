import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "视频下载器",
  description: "粘贴分享链接，下载视频到本地",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}

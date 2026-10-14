import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {title:"独立短剧观察台 · DramaPulse",description:"官方直接采集，自己的Top20、真实观测历史和官方作品入口。",icons:{icon:"/favicon.svg"}};
export default function RootLayout({children}:Readonly<{children:React.ReactNode}>){return <html lang="zh-CN"><body>{children}</body></html>;}

import { useEffect, useState, type ReactNode } from "react";
import type { AppPage } from "@/navigation";
import { Header } from "./Header";
import { Sidebar } from "./Sidebar";

interface MainLayoutProps {
  children: ReactNode;
  activePage: AppPage;
  onNavigate: (page: AppPage) => void;
}

export function MainLayout({
  children,
  activePage,
  onNavigate,
}: MainLayoutProps) {
  const [sidebarOpen, setSidebarOpen] = useState(true);

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 1023px)");
    const handler = (e: MediaQueryListEvent) => setSidebarOpen(!e.matches);
    if (mq.matches) setSidebarOpen(false);
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, []);

  return (
    <div className="h-screen w-screen overflow-hidden">
      <aside
        className="fixed inset-y-0 left-0 z-30 flex flex-col border-r border-gray-200/60 bg-white/80 backdrop-blur-xl transition-all duration-300 ease-in-out"
        style={{ width: sidebarOpen ? 280 : 72 }}
      >
        <Sidebar
          isOpen={sidebarOpen}
          onToggle={() => setSidebarOpen((prev) => !prev)}
          activePage={activePage}
          onNavigate={onNavigate}
        />
      </aside>

      <div
        className="flex h-screen flex-col transition-all duration-300 ease-in-out"
        style={{ marginLeft: sidebarOpen ? 280 : 72 }}
      >
        <Header sidebarOpen={sidebarOpen} />

        <main className="flex min-h-0 flex-1 flex-col overflow-hidden">
          {children}
        </main>
      </div>
    </div>
  );
}

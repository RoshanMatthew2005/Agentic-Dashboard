import { useEffect, useState } from "react";
import { MainLayout } from "@/components/layout/MainLayout";
import type { AppPage } from "@/navigation";
import { DashboardPage } from "@/pages/DashboardPage";
import { HistoryPage } from "@/pages/HistoryPage";
import { LoginPage } from "@/pages/LoginPage";
import { useAuthStore } from "@/store/authStore";

function App() {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const hydrate = useAuthStore((s) => s.hydrate);
  const [page, setPage] = useState<AppPage>("chat");

  useEffect(() => {
    hydrate();
  }, [hydrate]);

  if (!isAuthenticated) {
    return <LoginPage />;
  }

  return (
    <MainLayout activePage={page} onNavigate={setPage}>
      {page === "chat" ? (
        <DashboardPage />
      ) : (
        <HistoryPage onOpenSession={() => setPage("chat")} />
      )}
    </MainLayout>
  );
}

export default App;

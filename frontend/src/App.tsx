import { useCallback, useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { api, ApiError } from "./api";
import { Shell } from "./components/Shell";
import { ActivityPage } from "./pages/ActivityPage";
import { CasePage } from "./pages/CasePage";
import { CasesPage } from "./pages/CasesPage";
import { DocumentsPage } from "./pages/DocumentsPage";
import { FreezesPage } from "./pages/FreezesPage";
import { MessagesPage } from "./pages/MessagesPage";
import { NoticesPage } from "./pages/NoticesPage";
import { OverviewPage } from "./pages/OverviewPage";
import { SignInPage } from "./pages/SignInPage";
import { SignUpPage } from "./pages/SignUpPage";
import type { User } from "./types";

export function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [blocked, setBlocked] = useState("");

  const check = useCallback(async () => {
    try {
      setUser(await api<User>("/me"));
      setBlocked("");
    } catch (problem) {
      setUser(null);
      setBlocked(problem instanceof ApiError && problem.status === 403 ? problem.message : "");
    }
  }, []);

  useEffect(() => {
    check();
  }, [check]);

  if (user === undefined) return <p className="p-8 text-soft">Loading…</p>;
  if (user === null) {
    return (
      <Routes>
        <Route path="/signup" element={<SignUpPage />} />
        <Route path="*" element={<SignInPage blocked={blocked} onSignedIn={check} />} />
      </Routes>
    );
  }
  return (
    <Shell user={user} onAccessChange={check}>
      <Routes>
        <Route path="/cases" element={<CasesPage user={user} />} />
        <Route path="/cases/:id" element={<CasePage user={user} />} />
        {user.role === "ADMIN" ? (
          <>
            <Route path="/overview" element={<OverviewPage />} />
            <Route path="/activity" element={<ActivityPage />} />
            <Route path="/messages" element={<MessagesPage />} />
          </>
        ) : (
          <>
            <Route path="/freezes" element={<FreezesPage />} />
            <Route path="/documents" element={<DocumentsPage />} />
            <Route path="/notices" element={<NoticesPage />} />
          </>
        )}
        <Route path="*" element={<Navigate to={user.role === "ADMIN" ? "/overview" : "/cases"} replace />} />
      </Routes>
    </Shell>
  );
}

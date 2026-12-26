import { useMemo, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { DataContext } from "./DataContext";
import { UploadDialog } from "./components/UploadDialog";
import { AgentDetail } from "./pages/AgentDetail";
import { Dashboard } from "./pages/Dashboard";
import { DataQuality } from "./pages/DataQuality";
import { Register } from "./pages/Register";
import { ReviewQueue } from "./pages/ReviewQueue";

export default function App() {
  const [version, setVersion] = useState(0);
  const [uploading, setUploading] = useState(false);
  const ctx = useMemo(() => ({ version, openUpload: () => setUploading(true) }), [version]);

  return (
    <DataContext.Provider value={ctx}>
      <header className="topbar">
        <h1>Fleetwatch</h1>
        <nav>
          <NavLink to="/" end>Dashboard</NavLink>
          <NavLink to="/register">Register</NavLink>
          <NavLink to="/queue">Review queue</NavLink>
          <NavLink to="/data-quality">Data quality</NavLink>
        </nav>
        <span className="spacer" />
        <button onClick={() => setUploading(true)}>Upload data</button>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/register" element={<Register />} />
          <Route path="/agents/:id" element={<AgentDetail />} />
          <Route path="/queue" element={<ReviewQueue />} />
          <Route path="/data-quality" element={<DataQuality />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      {uploading && (
        <UploadDialog
          onClose={() => setUploading(false)}
          onImported={() => setVersion((v) => v + 1)}
        />
      )}
    </DataContext.Provider>
  );
}

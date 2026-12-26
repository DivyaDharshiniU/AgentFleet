import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { ImportResult } from "../api/types";

const KINDS = ["agents", "employees", "connectors", "exemptions"] as const;
type Kind = (typeof KINDS)[number];

interface Props {
  onClose: () => void;
  onImported: (result: ImportResult) => void;
}

export function UploadDialog({ onClose, onImported }: Props) {
  const [files, setFiles] = useState<Partial<Record<Kind, File>>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog || dialog.open) return;
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", ""); // very old browsers and jsdom
  }, []);

  const ready = KINDS.every((k) => files[k]);

  async function submit() {
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.importFiles(files as Record<Kind, File>);
      setResult(res);
      onImported(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog ref={ref} className="dialog" aria-labelledby="upload-title" onCancel={onClose}>
      <h2 id="upload-title">Upload data</h2>
      {result ? (
        <div role="status">
          <p>Import complete. Existing reviewer decisions were kept.</p>
          <ul>
            <li>{result.rows_in_file} agent rows read, {result.duplicate_rows_removed} duplicates removed</li>
            <li>{result.agents_in_register} agents in the register</li>
            <li>{result.employees_loaded} employees, {result.connectors_loaded} connectors, {result.exemption_rows} exemptions</li>
          </ul>
          <button onClick={onClose}>Close</button>
        </div>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); void submit(); }}>
          <p>Choose the four CSV files. A new import replaces the register and keeps decisions.</p>
          {KINDS.map((kind) => (
            <label key={kind} className="file-row">
              {kind}.csv
              <input type="file" accept=".csv,text/csv" disabled={busy}
                     onChange={(e) => setFiles((f) => ({ ...f, [kind]: e.target.files?.[0] }))} />
            </label>
          ))}
          {error && <p role="alert" className="error">{error}</p>}
          <div className="actions">
            <button type="button" onClick={onClose} disabled={busy}>Cancel</button>
            <button type="submit" className="primary" disabled={!ready || busy}>
              {busy ? "Uploading…" : "Upload"}
            </button>
          </div>
        </form>
      )}
    </dialog>
  );
}

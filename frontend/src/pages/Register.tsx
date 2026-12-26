import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { AgentPage } from "../api/types";
import { useData } from "../DataContext";
import { AgentTable } from "../components/AgentTable";
import { Filters, NO_FILTERS, type FilterValues } from "../components/Filters";
import { Pagination } from "../components/Pagination";
import { EmptyState, ErrorMessage, Loading } from "../components/StateMessage";

const PAGE_SIZE = 25;

export function Register() {
  const { version, openUpload } = useData();
  const [filters, setFilters] = useState<FilterValues>(NO_FILTERS);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("agent_id");
  const [order, setOrder] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<AgentPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [everLoaded, setEverLoaded] = useState(false);

  // Wait for the user to stop typing before searching.
  useEffect(() => {
    const t = setTimeout(() => { setSearch(filters.q); setPage(1); }, 300);
    return () => clearTimeout(t);
  }, [filters.q]);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api.getAgents({
      stage: filters.stage, band: filters.band, owner_status: filters.owner_status,
      environment: filters.environment, q: search, sort, order, page, page_size: PAGE_SIZE,
    })
      .then((d) => { setData(d); setEverLoaded(true); })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [filters.stage, filters.band, filters.owner_status, filters.environment, search, sort, order, page]);
  useEffect(load, [load, version]);

  const onFilters = (next: FilterValues) => {
    if (next.stage !== filters.stage || next.band !== filters.band ||
        next.owner_status !== filters.owner_status || next.environment !== filters.environment) {
      setPage(1);
    }
    setFilters(next);
  };
  const onSort = (key: string) => {
    if (key === sort) setOrder(order === "asc" ? "desc" : "asc");
    else { setSort(key); setOrder("asc"); }
    setPage(1);
  };

  const noFilter = Object.values(filters).every((v) => v === "");
  if (error) return <ErrorMessage error={error} onRetry={load} />;
  if (!everLoaded && loading) return <Loading what="register" />;
  if (data && data.total === 0 && noFilter) {
    return (
      <EmptyState>
        <h2>The register is empty</h2>
        <p>Upload the four CSV files to fill it.</p>
        <button className="primary" onClick={openUpload}>Upload data</button>
      </EmptyState>
    );
  }

  return (
    <div>
      <div className="toolbar">
        <h2>Register</h2>
        <span className="spacer" />
        <a className="button" href={api.exportUrl} download>Download CSV</a>
      </div>
      <Filters values={filters} onChange={onFilters} />
      {loading && <Loading what="agents" />}
      {data && data.total === 0 ? (
        <p className="state empty">No agents match these filters.</p>
      ) : data && (
        <>
          <AgentTable items={data.items} sort={sort} order={order} onSort={onSort} />
          <Pagination page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
        </>
      )}
    </div>
  );
}

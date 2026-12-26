import { BANDS, ENVIRONMENTS, OWNER_STATUSES, STAGES } from "../api/types";

export interface FilterValues {
  q: string;
  stage: string;
  band: string;
  owner_status: string;
  environment: string;
}

export const NO_FILTERS: FilterValues = { q: "", stage: "", band: "", owner_status: "", environment: "" };

interface Props {
  values: FilterValues;
  onChange: (next: FilterValues) => void;
}

function Select({ label, value, options, onChange }: {
  label: string; value: string; options: readonly string[]; onChange: (v: string) => void;
}) {
  return (
    <label>
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">All</option>
        {options.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  );
}

export function Filters({ values, onChange }: Props) {
  const set = (patch: Partial<FilterValues>) => onChange({ ...values, ...patch });
  const active = Object.values(values).some((v) => v !== "");
  return (
    <div className="filters">
      <label>
        Search
        <input type="search" placeholder="ID, name, owner, description" value={values.q}
               onChange={(e) => set({ q: e.target.value })} />
      </label>
      <Select label="Stage" value={values.stage} options={STAGES} onChange={(stage) => set({ stage })} />
      <Select label="Risk band" value={values.band} options={BANDS} onChange={(band) => set({ band })} />
      <Select label="Owner status" value={values.owner_status} options={OWNER_STATUSES}
              onChange={(owner_status) => set({ owner_status })} />
      <Select label="Environment" value={values.environment} options={ENVIRONMENTS}
              onChange={(environment) => set({ environment })} />
      {active && <button onClick={() => onChange(NO_FILTERS)}>Clear filters</button>}
    </div>
  );
}

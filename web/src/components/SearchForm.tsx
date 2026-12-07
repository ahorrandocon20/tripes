import { useState, type ChangeEvent, type FormEvent, type ReactNode } from "react";
import type { Place, Query } from "../types";
import { PlaceInput } from "./PlaceInput";

type Props = { places: Place[]; initial: Query; onSearch: (q: Query) => void };

const Field = ({ label, children }: { label: string; children: ReactNode }) => (
  <label className="field">
    <span className="field-label">{label}</span>
    <span className="field-arrow">▸</span>
    {children}
  </label>
);

export const SearchForm = ({ places, initial, onSearch }: Props) => {
  const [query, setQuery] = useState(initial);
  const set = (key: keyof Query) => (e: ChangeEvent<HTMLInputElement>) => setQuery({ ...query, [key]: e.target.value });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (query.origin.trim() && query.destination.trim() && query.date) onSearch({ ...query, origin: query.origin.trim(), destination: query.destination.trim() });
  };
  const swap = () => setQuery({ ...query, origin: query.destination, destination: query.origin });
  return (
    <form className="form" onSubmit={submit}>
      <div className="form-route">
        <div className="form-places">
          <Field label="DE">
            <PlaceInput places={places} value={query.origin} onChange={(origin) => setQuery({ ...query, origin })} placeholder="TENERIFE" />
          </Field>
          <Field label="A">
            <PlaceInput places={places} value={query.destination} onChange={(destination) => setQuery({ ...query, destination })} placeholder="ANTEQUERA" />
          </Field>
        </div>
        <button type="button" className="swap" onClick={swap} aria-label="Intercambiar origen y destino">⇅</button>
      </div>
      <div className="form-dates">
        <Field label="IDA">
          <input type="date" value={query.date} onChange={set("date")} required />
        </Field>
        <Field label="VUELTA">
          <input type="date" value={query.return_date} min={query.date} onChange={set("return_date")} />
        </Field>
      </div>
      <button type="submit" className="go">▶ BUSCAR</button>
      <p className="form-hint">VUELTA ES OPCIONAL · CIUDAD O CÓDIGO IATA</p>
    </form>
  );
};

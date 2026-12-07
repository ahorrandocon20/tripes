import { useState, type KeyboardEvent } from "react";
import { normalize } from "../places";
import type { Place } from "../types";

const MAX = 6;

type Props = { places: Place[]; value: string; onChange: (value: string) => void; placeholder: string };

// primero las que empiezan por lo escrito (nombre o IATA), luego las que lo contienen
const matches = (places: Place[], text: string) => {
  const q = normalize(text);
  if (!q) return [];
  const starts = places.filter((p) => normalize(p.name).startsWith(q) || p.iata?.toLowerCase().startsWith(q));
  const contains = places.filter((p) => !starts.includes(p) && normalize(p.name).includes(q));
  return [...starts, ...contains].slice(0, MAX);
};

export const PlaceInput = ({ places, value, onChange, placeholder }: Props) => {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const found = matches(places, value);
  const exact = found.length === 1 && normalize(found[0].name) === normalize(value);
  const shown = open && found.length > 0 && !exact;

  const pick = (place: Place) => {
    onChange(place.name);
    setOpen(false);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (!shown) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const step = e.key === "ArrowDown" ? 1 : -1;
      setActive((active + step + found.length) % found.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      pick(found[active]);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <span className="place">
      <input
        value={value}
        placeholder={placeholder}
        autoComplete="off"
        spellCheck={false}
        required
        role="combobox"
        aria-expanded={shown}
        aria-autocomplete="list"
        onChange={(e) => {
          onChange(e.target.value);
          setActive(0);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      {shown && (
        <ul className="place-list" role="listbox">
          {found.map((p, i) => (
            <li
              key={p.name}
              role="option"
              aria-selected={i === active}
              className={i === active ? "place-on" : undefined}
              onMouseEnter={() => setActive(i)}
              // mousedown en vez de click: el input pierde el foco antes del click y cerraría la lista
              onMouseDown={(e) => {
                e.preventDefault();
                pick(p);
              }}
            >
              <span>{p.name.toUpperCase()}</span>
              <span className="place-code">{p.iata ?? "TREN"}</span>
            </li>
          ))}
        </ul>
      )}
    </span>
  );
};

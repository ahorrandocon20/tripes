import { C, glow } from "../theme";

type Props = { page: string; route: string; date: string; onHome?: () => void };

export const Header = ({ page, route, date, onHome }: Props) => (
  <header className="header">
    <span style={glow(C.cream)} className="header-page">{page}</span>
    <button type="button" className="header-logo" onClick={onHome} disabled={!onHome}>tripES</button>
    <span style={glow(C.cyan)} className="header-route">{route}</span>
    <span style={glow(C.cream)} className="header-date">{date}</span>
  </header>
);

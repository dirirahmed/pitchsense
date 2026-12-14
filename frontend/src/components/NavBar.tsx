import { NavLink } from 'react-router-dom';

export function NavBar() {
  return (
    <nav className="navbar">
      <NavLink to="/" end className="navbar__brand">
        PitchSense
      </NavLink>
      <div className="navbar__links">
        <NavLink to="/" end className="navbar__link">
          Matches
        </NavLink>
        <NavLink to="/season" className="navbar__link">
          Season sim
        </NavLink>
        <NavLink to="/lab" className="navbar__link">
          Evaluation lab
        </NavLink>
      </div>
    </nav>
  );
}

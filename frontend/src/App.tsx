import { Route, Routes } from 'react-router-dom';

import './App.css';
import { NavBar } from './components/NavBar';
import { EvaluationLabPage } from './pages/EvaluationLabPage';
import { MatchListPage } from './pages/MatchListPage';
import { MatchPage } from './pages/MatchPage';
import { SeasonSimulationPage } from './pages/SeasonSimulationPage';
import { TeamAnalyticsPage } from './pages/TeamAnalyticsPage';

export default function App() {
  return (
    <div className="app-shell">
      <NavBar />
      <Routes>
        <Route path="/" element={<MatchListPage />} />
        <Route path="/match/:id" element={<MatchPage />} />
        <Route path="/season" element={<SeasonSimulationPage />} />
        <Route path="/lab" element={<EvaluationLabPage />} />
        <Route path="/team/:id" element={<TeamAnalyticsPage />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </div>
  );
}

function NotFound() {
  return (
    <main className="match-page">
      <p className="placeholder">Not found.</p>
    </main>
  );
}

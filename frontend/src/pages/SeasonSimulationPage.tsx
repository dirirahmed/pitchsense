import { useEffect, useState } from 'react';

import {
  runSeasonSimulation,
  type SeasonSimulationResponse,
  type TeamOutcome,
} from '../api/analytics';

// Big Five leagues — the ones we have predictions for in 2015/16.
const LEAGUES: { id: number; label: string }[] = [
  { id: 1729, label: 'England Premier League' },
  { id: 21518, label: 'Spain LIGA BBVA' },
  { id: 7809, label: 'Germany 1. Bundesliga' },
  { id: 10257, label: 'Italy Serie A' },
  { id: 4769, label: 'France Ligue 1' },
];

const DEFAULT_SIMULATIONS = 10000;

type Status =
  | { kind: 'idle' }
  | { kind: 'running' }
  | { kind: 'ready'; data: SeasonSimulationResponse }
  | { kind: 'error'; message: string };

export function SeasonSimulationPage() {
  const [leagueId, setLeagueId] = useState<number>(LEAGUES[0]!.id);
  const [nSimulations, setNSimulations] = useState(DEFAULT_SIMULATIONS);
  const [status, setStatus] = useState<Status>({ kind: 'idle' });

  useEffect(() => {
    const controller = new AbortController();
    setStatus({ kind: 'running' });
    runSeasonSimulation({ leagueId, nSimulations, signal: controller.signal })
      .then((data) => setStatus({ kind: 'ready', data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const message = error instanceof Error ? error.message : 'Simulation failed';
        setStatus({ kind: 'error', message });
      });
    return () => controller.abort();
  }, [leagueId, nSimulations]);

  return (
    <main className="season-page">
      <header className="page-header">
        <h1>Season simulator</h1>
        <p className="page-subtitle">
          Monte Carlo rollouts over every match's pre-match probability. Each run samples a
          full season's results and records whether each team finished first, top 4, top 6
          or relegated.
        </p>
      </header>

      <div className="season-controls">
        <label className="field">
          <span>League</span>
          <select value={leagueId} onChange={(e) => setLeagueId(Number(e.target.value))}>
            {LEAGUES.map((league) => (
              <option key={league.id} value={league.id}>
                {league.label}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Simulations</span>
          <select
            value={nSimulations}
            onChange={(e) => setNSimulations(Number(e.target.value))}
          >
            <option value={1000}>1,000</option>
            <option value={10000}>10,000</option>
            <option value={50000}>50,000</option>
          </select>
        </label>
      </div>

      {status.kind === 'running' ? (
        <p className="placeholder">Simulating {nSimulations.toLocaleString()} seasons…</p>
      ) : null}
      {status.kind === 'error' ? (
        <p className="placeholder placeholder--error">{status.message}</p>
      ) : null}
      {status.kind === 'ready' ? <OutcomeTable data={status.data} /> : null}
    </main>
  );
}

function OutcomeTable({ data }: { data: SeasonSimulationResponse }) {
  return (
    <>
      <p className="season-meta">
        <strong>{data.league_name}</strong> · {data.season} · {data.n_simulations.toLocaleString()}{' '}
        simulations across {data.n_matches} matches
      </p>
      <div className="season-table-wrap">
        <table className="season-table">
          <thead>
            <tr>
              <th>Pos</th>
              <th>Team</th>
              <th>Exp. pts</th>
              <th>Title</th>
              <th>Top 4</th>
              <th>Top 6</th>
              <th>Relegation</th>
            </tr>
          </thead>
          <tbody>
            {data.teams.map((team, index) => (
              <TeamRow key={team.team_api_id} team={team} position={index + 1} />
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function TeamRow({ team, position }: { team: TeamOutcome; position: number }) {
  return (
    <tr>
      <td>{position}</td>
      <td className="season-table__team">{team.team_name}</td>
      <td className="season-table__num">{team.expected_points.toFixed(1)}</td>
      <td>
        <ProbabilityBar value={team.title_probability} color="#f59e0b" />
      </td>
      <td>
        <ProbabilityBar value={team.top_4_probability} color="#2563eb" />
      </td>
      <td>
        <ProbabilityBar value={team.top_6_probability} color="#64748b" />
      </td>
      <td>
        <ProbabilityBar value={team.relegation_probability} color="#dc2626" />
      </td>
    </tr>
  );
}

function ProbabilityBar({ value, color }: { value: number; color: string }) {
  const percent = Math.max(0, Math.min(100, value * 100));
  return (
    <div className="prob-bar">
      <div className="prob-bar__fill" style={{ width: `${percent}%`, background: color }} />
      <span className="prob-bar__label">{percent.toFixed(1)}%</span>
    </div>
  );
}

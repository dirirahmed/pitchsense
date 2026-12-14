import { useEffect, useState } from 'react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useParams } from 'react-router-dom';

import { getEloHistory, type TeamEloHistory } from '../api/analytics';

type State =
  | { kind: 'loading' }
  | { kind: 'ready'; data: TeamEloHistory }
  | { kind: 'error'; message: string };

export function TeamAnalyticsPage() {
  const params = useParams<{ id: string }>();
  const teamId = params.id ? Number(params.id) : null;
  const [state, setState] = useState<State>({ kind: 'loading' });

  useEffect(() => {
    if (teamId === null || Number.isNaN(teamId)) {
      setState({ kind: 'error', message: 'Invalid team id' });
      return;
    }
    const controller = new AbortController();
    getEloHistory(teamId, 200, controller.signal)
      .then((data) => setState({ kind: 'ready', data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const message = error instanceof Error ? error.message : 'Could not load Elo history';
        setState({ kind: 'error', message });
      });
    return () => controller.abort();
  }, [teamId]);

  return (
    <main className="team-page">
      {state.kind === 'loading' ? <p className="placeholder">Loading…</p> : null}
      {state.kind === 'error' ? (
        <p className="placeholder placeholder--error">{state.message}</p>
      ) : null}
      {state.kind === 'ready' ? <TeamContent data={state.data} /> : null}
    </main>
  );
}

function TeamContent({ data }: { data: TeamEloHistory }) {
  const chartData = data.history.map((snap) => ({
    date: snap.match_date,
    Elo: Number(snap.rating.toFixed(1)),
  }));
  const trend = data.current_rating - data.starting_rating;

  return (
    <>
      <header className="page-header">
        <h1>{data.team_name}</h1>
        <p className="page-subtitle">
          Elo rating movement across every historical match played by {data.team_name}.
        </p>
      </header>

      <div className="stat-row">
        <Stat label="Current" value={data.current_rating.toFixed(0)} />
        <Stat label="Peak" value={data.peak_rating.toFixed(0)} />
        <Stat
          label="Trend"
          value={`${trend >= 0 ? '+' : ''}${trend.toFixed(0)}`}
          tone={trend >= 0 ? 'positive' : 'negative'}
        />
        <Stat label="Matches" value={String(data.history.length)} />
      </div>

      <section className="section">
        <div className="chart-wrap">
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={chartData} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis domain={['dataMin - 20', 'dataMax + 20']} />
              <Tooltip />
              <Line type="monotone" dataKey="Elo" stroke="#2563eb" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>
    </>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: 'positive' | 'negative' }) {
  return (
    <div className={`stat ${tone ? `stat--${tone}` : ''}`}>
      <div className="stat__label">{label}</div>
      <div className="stat__value">{value}</div>
    </div>
  );
}

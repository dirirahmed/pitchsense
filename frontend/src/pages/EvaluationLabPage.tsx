import { useEffect, useState } from 'react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { getWalkForwardResults, type EvaluationResponse, type EvaluationRow } from '../api/analytics';

type State =
  | { kind: 'loading' }
  | { kind: 'ready'; data: EvaluationResponse }
  | { kind: 'error'; message: string };

export function EvaluationLabPage() {
  const [state, setState] = useState<State>({ kind: 'loading' });

  useEffect(() => {
    const controller = new AbortController();
    getWalkForwardResults(controller.signal)
      .then((data) => setState({ kind: 'ready', data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const message = error instanceof Error ? error.message : 'Could not load results';
        setState({ kind: 'error', message });
      });
    return () => controller.abort();
  }, []);

  return (
    <main className="lab-page">
      <header className="page-header">
        <h1>Evaluation lab</h1>
        <p className="page-subtitle">
          Walk-forward validation across every season. Each pass trains on all earlier
          seasons and tests on the next, so these are honest out-of-sample numbers rather
          than a single lucky split.
        </p>
      </header>

      {state.kind === 'loading' ? <p className="placeholder">Loading…</p> : null}
      {state.kind === 'error' ? (
        <p className="placeholder placeholder--error">{state.message}</p>
      ) : null}
      {state.kind === 'ready' ? <LabContent rows={state.data.rows} /> : null}
    </main>
  );
}

function LabContent({ rows }: { rows: EvaluationRow[] }) {
  const seasons = [...new Set(rows.map((r) => r.season))].sort();
  const chartData = seasons.map((season) => {
    const lr = rows.find((r) => r.season === season && r.model_name === 'logistic_regression');
    const gb = rows.find((r) => r.season === season && r.model_name === 'gradient_boosting');
    return {
      season,
      'Logistic Regression': lr ? Number((lr.accuracy * 100).toFixed(2)) : 0,
      'Gradient Boosting': gb ? Number((gb.accuracy * 100).toFixed(2)) : 0,
    };
  });

  return (
    <>
      <section className="section">
        <h2>Accuracy per season</h2>
        <div className="chart-wrap">
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={chartData} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
              <XAxis dataKey="season" />
              <YAxis domain={[40, 60]} unit="%" />
              <Tooltip formatter={(value: number) => `${value.toFixed(1)}%`} />
              <Legend />
              <Line type="monotone" dataKey="Logistic Regression" stroke="#2563eb" strokeWidth={2} />
              <Line type="monotone" dataKey="Gradient Boosting" stroke="#f59e0b" strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="section">
        <h2>Full metrics</h2>
        <div className="season-table-wrap">
          <table className="season-table">
            <thead>
              <tr>
                <th>Season</th>
                <th>Model</th>
                <th>Train / Test</th>
                <th>Accuracy</th>
                <th>Log loss</th>
                <th>Brier</th>
                <th>F1 (macro)</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={`${row.season}-${row.model_name}`}>
                  <td>{row.season}</td>
                  <td>{row.model_name === 'logistic_regression' ? 'LR' : 'GB'}</td>
                  <td className="season-table__num">
                    {row.n_train.toLocaleString()} / {row.n_test.toLocaleString()}
                  </td>
                  <td className="season-table__num">{(row.accuracy * 100).toFixed(2)}%</td>
                  <td className="season-table__num">{row.log_loss.toFixed(3)}</td>
                  <td className="season-table__num">{row.brier.toFixed(3)}</td>
                  <td className="season-table__num">{row.f1_macro.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

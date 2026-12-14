import { API_URL } from '../config';

export interface EloSnapshot {
  match_api_id: number;
  match_date: string;
  season: string;
  rating: number;
  side: 'home' | 'away';
  opponent_name: string;
  opponent_rating: number;
}

export interface TeamEloHistory {
  team_api_id: number;
  team_name: string;
  starting_rating: number;
  current_rating: number;
  peak_rating: number;
  history: EloSnapshot[];
}

export interface EvaluationRow {
  model_name: string;
  season: string;
  n_train: number;
  n_test: number;
  accuracy: number;
  log_loss: number;
  brier: number;
  precision_macro: number;
  recall_macro: number;
  f1_macro: number;
}

export interface EvaluationResponse {
  strategy: string;
  rows: EvaluationRow[];
}

export interface TeamOutcome {
  team_api_id: number;
  team_name: string;
  title_probability: number;
  top_4_probability: number;
  top_6_probability: number;
  relegation_probability: number;
  expected_points: number;
  median_points: number;
  expected_position: number;
}

export interface SeasonSimulationResponse {
  league_id: number;
  league_name: string;
  season: string;
  n_simulations: number;
  n_matches: number;
  teams: TeamOutcome[];
}

async function requestJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { signal });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status} on ${path}`);
  }
  return (await response.json()) as T;
}

export function getEloHistory(teamId: number, limit = 200, signal?: AbortSignal): Promise<TeamEloHistory> {
  return requestJson<TeamEloHistory>(`/teams/${teamId}/elo-history?limit=${limit}`, signal);
}

export function getWalkForwardResults(signal?: AbortSignal): Promise<EvaluationResponse> {
  return requestJson<EvaluationResponse>('/evaluation/walk_forward', signal);
}

export function runSeasonSimulation(
  options: { leagueId: number; season?: string; nSimulations?: number; signal?: AbortSignal },
): Promise<SeasonSimulationResponse> {
  const params = new URLSearchParams({
    league_id: String(options.leagueId),
    season: options.season ?? '2015/2016',
    n_simulations: String(options.nSimulations ?? 10000),
  });
  return requestJson<SeasonSimulationResponse>(`/season-simulation?${params.toString()}`, options.signal);
}

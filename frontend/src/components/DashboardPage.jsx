import { useEffect, useState } from 'react';

import Findings from './Findings';
import TeamFindings from './TeamFindings';
import MetricsPanel from './MetricsPanel';
import PlaybackControls from './PlaybackControls';
import ResultsTable from './ResultsTable';
import TrainingCurves from './TrainingCurves';
import RewardPanel from './RewardPanel';
import WarehouseCanvas from './WarehouseCanvas';
import {
  backendConfigured,
  loadEpisode,
  loadIndex,
  loadResult,
  loadScenarios,
  runLiveEpisode,
} from '../lib/api';
import { byComplexity, scenarioLabel, scenarioTier } from '../lib/complexity';
import { controllerLabel, controllerShort } from '../lib/format';
import { useEpisodePlayer } from '../lib/useEpisodePlayer';

/**
 * Which episode to open on: the learned policy on the baseline scenario, then
 * any learned-policy episode, then whatever exists. Every episode - including
 * the ones where a controller fails - stays available in the picker.
 */
function pickDefaultEpisode(episodes) {
  return (
    episodes.find((e) => e.controller === 'ppo' && e.scenario === 'default') ??
    episodes.find((e) => e.controller === 'ppo') ??
    episodes[0] ??
    null
  );
}

/** Classical first, then the learned policy, so the row reads as a comparison. */
const CONTROLLER_ORDER = ['astar', 'bfs', 'ppo'];

export default function DashboardPage({ health }) {
  const [index, setIndex] = useState({ episodes: [], results: [] });
  const [results, setResults] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [episode, setEpisode] = useState(null);
  const [error, setError] = useState(null);
  const [scenarios, setScenarios] = useState([]);
  const [liveForm, setLiveForm] = useState({ scenario: 'default', controller: 'astar', seed: 0 });
  const [running, setRunning] = useState(false);

  const player = useEpisodePlayer(episode);

  const episodes = index.episodes ?? [];
  const selected = episodes.find((e) => e.id === selectedId) ?? null;

  /** Scenarios that actually have a recording, in complexity order. */
  const scenarioOrder = [...new Set([...episodes].sort(byComplexity).map((e) => e.scenario))];

  /** Jump to the recording for a (scenario, controller) pair.
   *  Falls back to any recording of that scenario, because not every scenario
   *  has every controller - the two static floors were never given a PPO run
   *  until recently, and a missing combination should move the selection
   *  somewhere sensible rather than blanking the stage. */
  const pickEpisode = (scenario, controller) => {
    const exact = episodes.find(
      (e) => e.scenario === scenario && e.controller === controller
    );
    const fallback = episodes.find((e) => e.scenario === scenario);
    const next = exact ?? fallback;
    if (next) setSelectedId(next.id);
  };

  useEffect(() => {
    let cancelled = false;
    loadIndex()
      .then(async (data) => {
        if (cancelled) return;
        setIndex(data);
        const first = pickDefaultEpisode(data.episodes ?? []);
        if (first) setSelectedId(first.id);
        const loaded = await Promise.all(
          (data.results ?? []).map(async (entry) => {
            const full = await loadResult(entry.id).catch(() => null);
            return full ? { ...entry, summaries: full.summaries ?? [] } : entry;
          })
        );
        if (!cancelled) setResults(loaded);
      })
      .catch((err) => !cancelled && setError(`Could not load bundled data: ${err.message}`));
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!health) return;
    let cancelled = false;
    loadScenarios()
      .then((available) => !cancelled && setScenarios(available))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [health]);

  useEffect(() => {
    if (!selectedId) return undefined;
    let cancelled = false;
    loadEpisode(selectedId)
      .then((data) => {
        if (cancelled) return;
        setEpisode(data);
        setError(null);
      })
      .catch((err) => !cancelled && setError(`Could not load episode: ${err.message}`));
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const runLive = async (event) => {
    event.preventDefault();
    setRunning(true);
    setError(null);
    try {
      const recording = await runLiveEpisode(liveForm);
      setEpisode(recording);
      setSelectedId(null);
    } catch (err) {
      setError(`Live run failed: ${err.message}`);
    } finally {
      setRunning(false);
    }
  };

  const meta = {
    controller: episode?.controller ?? 'unknown',
    scenario: episode?.scenario ?? 'unknown',
    seed: episode?.seed ?? 0,
  };
  const availableControllers = (health?.controllers ?? []).filter((c) => c.available);

  return (
    <>
      {error && <p className="error">{error}</p>}

      <Findings results={results} />

      <TeamFindings />

      <h2 className="section-title">Watch each driving method on the same run</h2>

      <div className="layout">
        <main className="stage">
          <div className="stage-header">
            {/* An eighteen-item dropdown of near-identical entries hid the
                experiment's shape. Scenario and controller are separate
                choices - six plus three, not eighteen - so picking a recording
                is picking a coordinate on the comparison grid, and switching
                controller on one scenario is one click instead of a hunt. */}
            <label>
              Warehouse setup
              <select
                value={selected?.scenario ?? ''}
                onChange={(event) => pickEpisode(event.target.value, selected?.controller)}
              >
                {scenarioOrder.map((name) => (
                  <option key={name} value={name}>
                    {scenarioTier(name) ? `${scenarioTier(name)}. ` : ''}
                    {scenarioLabel(name)}
                  </option>
                ))}
              </select>
            </label>
            <div className="controller-pick">
              <span className="pick-label">Driving method</span>
              {CONTROLLER_ORDER.map((name) => {
                const available = (index.episodes ?? []).some(
                  (e) => e.scenario === selected?.scenario && e.controller === name
                );
                return (
                  <button
                    key={name}
                    type="button"
                    className={`pick${selected?.controller === name ? ' active' : ''}`}
                    disabled={!available}
                    onClick={() => pickEpisode(selected?.scenario, name)}
                  >
                    {controllerShort(name)}
                  </button>
                );
              })}
            </div>
            {episode?.summary && (
              <span className="muted small">
                {episode.summary.steps} steps · {episode.summary.moves} moves ·{' '}
                {episode.summary.collisions} collisions
              </span>
            )}
          </div>

          {episode ? (
            <>
              <WarehouseCanvas layout={episode.layout} frame={player.frame} trail={player.trail} />
              <PlaybackControls
                playing={player.playing}
                onTogglePlay={player.togglePlay}
                frameIndex={player.frameIndex}
                totalFrames={player.totalFrames}
                onSeek={player.seek}
                speed={player.speed}
                onSpeedChange={player.setSpeed}
              />
            </>
          ) : (
            <p className="muted">Loading the run…</p>
          )}

          {health ? (
            <form className="live-run" onSubmit={runLive}>
              <h2>Run it yourself</h2>
              <div className="live-controls">
                <label>
                  Warehouse setup
                  <select
                    value={liveForm.scenario}
                    onChange={(e) => setLiveForm({ ...liveForm, scenario: e.target.value })}
                  >
                    {(scenarios.length ? scenarios.map((s) => s.name) : ['default']).map((name) => (
                      <option key={name} value={name}>
                        {scenarioLabel(name)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Driving method
                  <select
                    value={liveForm.controller}
                    onChange={(e) => setLiveForm({ ...liveForm, controller: e.target.value })}
                  >
                    {availableControllers.map((controller) => (
                      <option key={controller.name} value={controller.name}>
                        {controllerLabel(controller.name)}
                      </option>
                    ))}
                  </select>
                </label>
                <button type="submit" className="primary" disabled={running}>
                  {running ? 'Running…' : 'Run it'}
                </button>
              </div>
              <details className="advanced">
                <summary>Advanced</summary>
                <label>
                  Random seed
                  <input
                    type="number"
                    min="0"
                    value={liveForm.seed}
                    onChange={(e) => setLiveForm({ ...liveForm, seed: Number(e.target.value) })}
                  />
                </label>
              </details>
            </form>
          ) : (
            backendConfigured && (
              <p className="muted small">
                The simulator is not reachable, so this page shows recorded runs only.
              </p>
            )
          )}
        </main>

        <MetricsPanel
          meta={meta}
          frame={player.frame}
          summary={episode?.summary}
          frameIndex={player.frameIndex}
          totalFrames={player.totalFrames}
        />
      </div>

      <ResultsTable results={results} />

      <details className="panel reveal-panel">
        <summary>How the trained AI was scored on this run</summary>
        <RewardPanel
          rewardConfig={episode?.reward_config}
          components={player.frame?.reward_components}
          reward={player.frame?.reward}
          cumulative={player.cumulativeReward}
          stepIndex={player.frameIndex}
        />
      </details>

      <details className="panel reveal-panel">
        <summary>How the trained AI improved during training</summary>
        <TrainingCurves training={index.training} />
      </details>

      <footer className="app-footer">
        <p>
          Every animation and number on this page is read from files written by a real
          simulation run (<code>data/episodes</code>, <code>data/results</code>). Nothing here is
          mocked or typed in by hand.
        </p>
      </footer>
    </>
  );
}

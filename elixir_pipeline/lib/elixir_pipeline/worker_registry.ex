defmodule ElixirPipeline.WorkerRegistry do
  @moduledoc """
  분산 워커 등록소 GenServer.
  Python 워커들이 시작할 때 자신을 등록하고, 오케스트레이터가 팀별로 워커를 조회한다.
  30초 주기로 헬스체크하여 죽은 워커를 자동 제거한다.
  """
  use GenServer
  require Logger

  @health_check_interval_ms 30_000
  @worker_ttl_seconds 90

  # ── Client API ────────────────────────────────────────────────────────────

  def start_link(_opts \\ []) do
    GenServer.start_link(__MODULE__, :ok, name: __MODULE__)
  end

  @doc "워커 등록. worker_info는 string-keyed map (JSON에서 옴)"
  def register_worker(worker_info) do
    GenServer.cast(__MODULE__, {:register, worker_info})
  end

  @doc "팀 이름으로 워커 1개 반환 (라운드로빈). {:ok, worker} | {:error, :no_workers}"
  def get_worker(team) do
    GenServer.call(__MODULE__, {:get_worker, team})
  end

  @doc "전체 워커 현황 반환. %{team => [worker_map, ...]}"
  def list_workers do
    GenServer.call(__MODULE__, :list_workers)
  end

  @doc "워커를 unhealthy 처리"
  def mark_unhealthy(worker_id) do
    GenServer.cast(__MODULE__, {:mark_unhealthy, worker_id})
  end

  @doc "워커 하트비트 갱신"
  def heartbeat(worker_id) do
    GenServer.cast(__MODULE__, {:heartbeat, worker_id})
  end

  # ── Server Callbacks ──────────────────────────────────────────────────────

  @impl true
  def init(:ok) do
    schedule_health_check()
    state = %{
      workers: %{},       # %{team => [%{worker_id, url, device_name, last_seen, healthy}, ...]}
      round_robin: %{}    # %{team => current_index}
    }
    Logger.info("[WorkerRegistry] Started")
    {:ok, state}
  end

  @impl true
  def handle_cast({:register, info}, state) do
    worker_id   = info["worker_id"]
    team        = info["team"]
    host        = info["host"]
    port        = info["port"]
    device_name = info["device_name"] || "unknown"
    url         = "http://#{host}:#{port}"

    worker = %{
      worker_id:   worker_id,
      team:        team,
      url:         url,
      device_name: device_name,
      healthy:     true,
      last_seen:   DateTime.utc_now()
    }

    team_workers = Map.get(state.workers, team, [])
    # 같은 worker_id 이면 갱신, 아니면 추가
    updated = case Enum.find_index(team_workers, &(&1.worker_id == worker_id)) do
      nil   -> team_workers ++ [worker]
      index -> List.replace_at(team_workers, index, worker)
    end

    new_state = put_in(state, [:workers, team], updated)
    Logger.info("[WorkerRegistry] Registered #{device_name}/#{team} @ #{url}")
    {:noreply, new_state}
  end

  @impl true
  def handle_cast({:mark_unhealthy, worker_id}, state) do
    new_workers = Map.new(state.workers, fn {team, list} ->
      updated = Enum.map(list, fn w ->
        if w.worker_id == worker_id, do: %{w | healthy: false}, else: w
      end)
      {team, updated}
    end)
    {:noreply, %{state | workers: new_workers}}
  end

  @impl true
  def handle_cast({:heartbeat, worker_id}, state) do
    new_workers = Map.new(state.workers, fn {team, list} ->
      updated = Enum.map(list, fn w ->
        if w.worker_id == worker_id,
          do: %{w | healthy: true, last_seen: DateTime.utc_now()},
          else: w
      end)
      {team, updated}
    end)
    {:noreply, %{state | workers: new_workers}}
  end

  @impl true
  def handle_call({:get_worker, team}, _from, state) do
    healthy = state.workers
              |> Map.get(team, [])
              |> Enum.filter(& &1.healthy)

    case healthy do
      [] ->
        {:reply, {:error, :no_workers}, state}

      workers ->
        rr_index = Map.get(state.round_robin, team, 0)
        worker   = Enum.at(workers, rem(rr_index, length(workers)))
        new_rr   = Map.put(state.round_robin, team, rr_index + 1)
        {:reply, {:ok, worker}, %{state | round_robin: new_rr}}
    end
  end

  @impl true
  def handle_call(:list_workers, _from, state) do
    {:reply, state.workers, state}
  end

  @impl true
  def handle_info(:health_check, state) do
    new_workers = health_check_all(state.workers)
    schedule_health_check()
    {:noreply, %{state | workers: new_workers}}
  end

  # ── Private ──────────────────────────────────────────────────────────────

  defp schedule_health_check do
    Process.send_after(self(), :health_check, @health_check_interval_ms)
  end

  defp health_check_all(workers_map) do
    Map.new(workers_map, fn {team, list} ->
      updated = Enum.map(list, fn worker ->
        age_seconds = DateTime.diff(DateTime.utc_now(), worker.last_seen)
        if age_seconds > @worker_ttl_seconds do
          Logger.warning("[WorkerRegistry] #{worker.device_name}/#{team} TTL 초과 — unhealthy 처리")
          %{worker | healthy: false}
        else
          worker
        end
      end)
      {team, updated}
    end)
  end
end

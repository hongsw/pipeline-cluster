defmodule ElixirPipeline.TaskRouter do
  @moduledoc """
  팀 이름을 받아 WorkerRegistry에서 워커를 조회하고 HTTP 요청을 위임.
  워커가 없으면 fallback으로 PYTHON_SERVER_URL(단일 서버)을 사용.
  """
  alias ElixirPipeline.WorkerRegistry
  alias ElixirPipeline.PythonClient
  require Logger

  @doc "팀에 해당하는 워커에 POST 요청 라우팅"
  def route(team, path, payload) do
    case WorkerRegistry.get_worker(team) do
      {:ok, worker} ->
        Logger.debug("[TaskRouter] #{team} → #{worker.url}#{path} (#{worker.device_name})")
        PythonClient.post_to(worker.url, path, payload)

      {:error, :no_workers} ->
        # 폴백: 단일 서버 모드
        Logger.debug("[TaskRouter] #{team} 워커 없음 — 단일 서버 폴백")
        PythonClient.post(path, payload)
    end
  end

  @doc "모든 팀에 워커가 있는지 확인"
  def all_teams_ready?(teams \\ ~w[planner implementer validator demo analyzer]) do
    workers = WorkerRegistry.list_workers()
    missing = Enum.reject(teams, fn team ->
      workers
      |> Map.get(team, [])
      |> Enum.any?(& &1.healthy)
    end)
    if missing == [], do: :ok, else: {:missing, missing}
  end

  @doc "현재 워커 현황 출력"
  def print_status do
    workers = WorkerRegistry.list_workers()
    IO.puts("\n📡 연결된 워커 현황:")
    if map_size(workers) == 0 do
      IO.puts("   (등록된 워커 없음 — 단일 서버 모드)")
    else
      Enum.each(workers, fn {team, list} ->
        healthy = Enum.filter(list, & &1.healthy)
        IO.puts("   #{String.pad_trailing(team, 12)} #{length(healthy)}/#{length(list)}개 활성")
        Enum.each(healthy, fn w ->
          IO.puts("     └ #{w.device_name} @ #{w.url}")
        end)
      end)
    end
    IO.puts("")
  end
end

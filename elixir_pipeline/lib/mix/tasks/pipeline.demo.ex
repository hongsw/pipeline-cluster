defmodule Mix.Tasks.Pipeline.Demo do
  use Mix.Task
  @shortdoc "분산 파이프라인 데모 실행 (워커 자동 시작 포함)"

  @project_root Path.expand("../../../..", __DIR__)

  @worker_ports %{
    "planner"     => "5001",
    "implementer" => "5002",
    "validator"   => "5003",
    "demo"        => "5004",
    "analyzer"    => "5005"
  }

  def run(args) do
    goal = case args do
      [g | _] -> g
      []      -> "분산 에이전트 협업 시스템 아키텍처"
    end

    Application.ensure_all_started(:elixir_pipeline)

    IO.puts("""

    ╔══════════════════════════════════════════╗
    ║  분산 멀티에이전트 파이프라인 데모       ║
    ╚══════════════════════════════════════════╝
    목표: #{goal}
    """)

    IO.puts("🔧 Python 워커 5개 시작 중...")
    pids = start_workers()
    wait_for_workers(5, 10)

    ElixirPipeline.TaskRouter.print_status()
    result = ElixirPipeline.PipelineRunner.run(goal)

    IO.puts("\n🛑 워커 종료 중...")
    Enum.each(pids, &kill_port/1)

    result
  end

  defp start_workers do
    orchestrator_url = "http://localhost:#{ElixirPipeline.RegistrationServer.port()}"

    Enum.map(@worker_ports, fn {team, port} ->
      env = [
        {"ORCHESTRATOR_URL", orchestrator_url},
        {"WORKER_PORT", port},
        {"DEVICE_NAME", "#{team}-local"}
      ]
      port_ref = Port.open({:spawn_executable, find_python()}, [
        :binary,
        :exit_status,
        args: ["-m", "pipeline.workers.#{team}_worker"],
        cd: @project_root,
        env: Enum.map(env, fn {k, v} -> {String.to_charlist(k), String.to_charlist(v)} end)
      ])
      IO.puts("   [#{team}] 시작 @ port #{port}")
      {team, port_ref}
    end)
    |> Enum.map(fn {_team, port_ref} -> port_ref end)
  end

  defp wait_for_workers(expected, timeout_seconds) do
    IO.puts("\n⏳ 워커 등록 대기 중 (최대 #{timeout_seconds}초)...")
    deadline = System.monotonic_time(:second) + timeout_seconds
    loop_wait(expected, deadline)
  end

  defp loop_wait(expected, deadline) do
    workers = ElixirPipeline.WorkerRegistry.list_workers()
    healthy = Enum.count(workers, fn {_team, list} -> Enum.any?(list, & &1.healthy) end)

    if healthy >= expected do
      IO.puts("   ✅ #{healthy}개 팀 등록 완료!\n")
    else
      if System.monotonic_time(:second) < deadline do
        :timer.sleep(500)
        loop_wait(expected, deadline)
      else
        IO.puts("   ⚠️  타임아웃. #{healthy}/#{expected}개 팀만 등록됨.")
      end
    end
  end

  defp kill_port(port_ref) do
    try do
      Port.close(port_ref)
    rescue
      _ -> :ok
    end
  end

  defp find_python do
    case System.find_executable("python3") do
      nil -> System.find_executable("python") || "python"
      p   -> p
    end
  end
end

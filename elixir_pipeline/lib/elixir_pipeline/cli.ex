defmodule ElixirPipeline.CLI do
  @moduledoc "대화형 파이프라인 CLI"

  alias ElixirPipeline.TaskRouter
  alias ElixirPipeline.PipelineRunner

  def start do
    IO.puts("""

    ╔══════════════════════════════════════╗
    ║   분산 멀티에이전트 파이프라인 CLI   ║
    ╚══════════════════════════════════════╝

    명령어:
      run <목표>   — 파이프라인 실행
      workers      — 연결된 워커 현황
      help         — 도움말
      quit         — 종료
    """)
    loop()
  end

  defp loop do
    input = IO.gets("▶ ") |> String.trim()

    cond do
      input == "quit" or input == "exit" ->
        IO.puts("종료합니다.")

      input == "workers" or input == "w" ->
        TaskRouter.print_status()
        loop()

      input == "help" or input == "h" ->
        print_help()
        loop()

      String.starts_with?(input, "run ") ->
        goal = String.slice(input, 4..-1//1) |> String.trim()
        if goal == "" do
          IO.puts("사용법: run <목표 텍스트>")
        else
          case PipelineRunner.run(goal) do
            {:ok, _result} -> :ok
            {:error, reason} -> IO.puts("❌ 오류: #{reason}")
          end
        end
        loop()

      input == "" ->
        loop()

      true ->
        IO.puts("알 수 없는 명령어. 'help' 입력하세요.")
        loop()
    end
  end

  defp print_help do
    IO.puts("""

    === 도움말 ===
    run <목표>   파이프라인 실행. 예: run Python asyncio 정리
    workers      현재 연결된 에이전트팀 워커 목록 출력
    quit         CLI 종료

    === 워커 추가 방법 ===
    다른 디바이스에서:
      ORCHESTRATOR_URL=http://<이 머신 IP>:4001 \\
      WORKER_PORT=5001 \\
      python -m pipeline.workers.planner_worker
    """)
  end
end

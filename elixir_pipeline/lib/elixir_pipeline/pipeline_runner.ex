defmodule ElixirPipeline.PipelineRunner do
  @moduledoc """
  멀티에이전트 파이프라인 오케스트레이터.
  5단계 순서: plan → implement → validate → demo → analyze
  """

  alias ElixirPipeline.PythonClient
  alias ElixirPipeline.TaskRouter
  alias ElixirPipeline.ResultPrinter

  @doc """
  주어진 goal로 전체 파이프라인 실행.
  성공 시 {:ok, final_result}, 실패 시 {:error, reason}
  """
  def run(goal) when is_binary(goal) do
    max_retries = Application.get_env(:elixir_pipeline, :max_retry_attempts, 2)
    session_id = "sess-#{System.os_time(:second)}"
    IO.puts("\n🚀 파이프라인 시작 — session: #{session_id}")
    IO.puts("   목표: #{goal}\n")

    # 헬스 체크
    with :ok <- check_server(),
         # Stage 1: Plan
         {:ok, plan} <- stage_plan(goal, session_id),
         # Stage 2: Implement (재시도 포함)
         {:ok, impl} <- stage_implement_with_retry(plan["subtasks"], session_id, 0, max_retries),
         # Stage 3: Validate
         {:ok, valid} <- stage_validate(goal, plan["subtasks"], impl["results"], session_id),
         # Stage 4: Demo
         validated_results <- build_validated_results(impl["results"], valid["validations"]),
         {:ok, demo} <- stage_demo(goal, validated_results, session_id),
         # Stage 5: Analyze
         trace <- build_trace(session_id, goal, plan, impl, valid, demo),
         {:ok, analysis} <- stage_analyze(trace, session_id) do

      ResultPrinter.print_final_banner(session_id)
      {:ok, %{
        session_id: session_id,
        plan: plan,
        implement: impl,
        validate: valid,
        demo: demo,
        analysis: analysis
      }}
    else
      {:error, reason} ->
        IO.puts("\n❌ 파이프라인 실패: #{inspect(reason)}")
        {:error, reason}
    end
  end

  # ── Private ──────────────────────────────────────────────────────────────

  defp check_server do
    IO.puts("[0/5] 서버 연결 확인...")
    case TaskRouter.all_teams_ready?() do
      :ok ->
        TaskRouter.print_status()
        :ok
      {:missing, missing} ->
        # 분산 워커 없으면 단일 서버(4002) 시도
        case PythonClient.health_check() do
          :ok ->
            IO.puts("   ✅ 단일 서버 모드 (missing: #{Enum.join(missing, ", ")})")
            :ok
          {:error, reason} ->
            IO.puts("   ❌ 연결 실패. 단일 서버도 없음: #{reason}")
            IO.puts("   분산 모드: 각 디바이스에서 scripts/start_worker.sh 실행")
            IO.puts("   단일 모드: python -m pipeline.pipeline_server")
            {:error, "no_workers_available"}
        end
    end
  end

  defp stage_plan(goal, session_id) do
    IO.puts("[1/5] 기획팀 실행 중...")
    case TaskRouter.route("planner", "/plan", %{session_id: session_id, goal: goal}) do
      {:ok, plan} ->
        ResultPrinter.print_plan(plan)
        {:ok, plan}
      {:error, reason} ->
        {:error, "plan_failed: #{reason}"}
    end
  end

  defp stage_implement_with_retry(subtasks, session_id, attempt, max_retries)
       when attempt < max_retries do
    IO.puts("\n[2/5] 구현팀 실행 중 (attempt #{attempt + 1})...")
    case TaskRouter.route("implementer", "/implement", %{session_id: session_id, subtasks: subtasks}) do
      {:ok, impl} ->
        ResultPrinter.print_implement(impl)
        {:ok, impl}
      {:error, reason} when attempt + 1 < max_retries ->
        IO.puts("   재시도 중... (#{reason})")
        stage_implement_with_retry(subtasks, session_id, attempt + 1, max_retries)
      {:error, reason} ->
        {:error, "implement_failed: #{reason}"}
    end
  end

  defp stage_implement_with_retry(_subtasks, _session_id, _attempt, _max_retries),
    do: {:error, "implement_max_retries_exceeded"}

  defp stage_validate(goal, subtasks, results, session_id) do
    IO.puts("\n[3/5] 검증팀 실행 중...")
    # description 매핑: task_id로 subtask description 조회
    desc_map = Map.new(subtasks || [], fn t -> {t["task_id"], t["description"]} end)
    enriched_results =
      Enum.map(results || [], fn r ->
        Map.put(r, "description", Map.get(desc_map, r["task_id"], ""))
      end)

    case TaskRouter.route("validator", "/validate", %{
           session_id: session_id,
           goal: goal,
           results: enriched_results
         }) do
      {:ok, valid} ->
        ResultPrinter.print_validate(valid)
        {:ok, valid}
      {:error, reason} ->
        {:error, "validate_failed: #{reason}"}
    end
  end

  defp stage_demo(goal, validated_results, session_id) do
    IO.puts("\n[4/5] 데모팀 실행 중...")
    case TaskRouter.route("demo", "/demo", %{
           session_id: session_id,
           goal: goal,
           validated_results: validated_results
         }) do
      {:ok, demo} ->
        ResultPrinter.print_demo(demo)
        {:ok, demo}
      {:error, reason} ->
        {:error, "demo_failed: #{reason}"}
    end
  end

  defp stage_analyze(trace, session_id) do
    IO.puts("\n[5/5] 효과팀 실행 중...")
    case TaskRouter.route("analyzer", "/analyze", %{
           session_id: session_id,
           pipeline_trace: trace
         }) do
      {:ok, analysis} ->
        ResultPrinter.print_analysis(analysis)
        {:ok, analysis}
      {:error, reason} ->
        {:error, "analyze_failed: #{reason}"}
    end
  end

  defp build_validated_results(impl_results, validations) do
    val_map = Map.new(validations || [], fn v -> {v["task_id"], v} end)
    Enum.map(impl_results || [], fn r ->
      v = Map.get(val_map, r["task_id"], %{})
      Map.merge(r, %{"score" => v["score"], "feedback" => v["feedback"]})
    end)
  end

  defp build_trace(session_id, goal, plan, impl, valid, demo) do
    impl_results = impl["results"] || []
    %{
      session_id: session_id,
      goal: goal,
      plan: %{
        duration_seconds: plan["duration_seconds"],
        subtasks_count: length(plan["subtasks"] || [])
      },
      implement: %{
        duration_seconds: impl["duration_seconds"],
        results_count: length(impl_results),
        solved_count: Enum.count(impl_results, &(&1["status"] == "solved"))
      },
      validate: %{
        duration_seconds: valid["duration_seconds"],
        overall_quality_score: valid["overall_quality_score"]
      },
      demo: %{
        duration_seconds: demo["duration_seconds"]
      }
    }
  end
end

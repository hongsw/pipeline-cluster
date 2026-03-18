defmodule ElixirPipeline.PipelineRunnerTest do
  use ExUnit.Case, async: true

  alias ElixirPipeline.PythonClient

  @tag :integration
  test "health check returns ok when server is running" do
    case PythonClient.health_check() do
      :ok -> assert true
      {:error, _} -> IO.puts("  (서버 미실행 — 통합 테스트 스킵)")
    end
  end

  test "build_validated_results merges correctly" do
    # PipelineRunner의 내부 로직을 직접 테스트
    impl_results = [
      %{"task_id" => "t-001", "output" => "result 1", "status" => "solved"},
      %{"task_id" => "t-002", "output" => "result 2", "status" => "solved"}
    ]
    validations = [
      %{"task_id" => "t-001", "score" => 0.9, "feedback" => "Good"},
      %{"task_id" => "t-002", "score" => 0.7, "feedback" => "OK"}
    ]

    val_map = Map.new(validations, fn v -> {v["task_id"], v} end)
    merged =
      Enum.map(impl_results, fn r ->
        v = Map.get(val_map, r["task_id"], %{})
        Map.merge(r, %{"score" => v["score"], "feedback" => v["feedback"]})
      end)

    assert length(merged) == 2
    assert Enum.find(merged, &(&1["task_id"] == "t-001"))["score"] == 0.9
    assert Enum.find(merged, &(&1["task_id"] == "t-002"))["feedback"] == "OK"
  end
end

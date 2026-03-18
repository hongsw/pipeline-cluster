defmodule ElixirPipeline.ResultPrinter do
  @moduledoc "최종 파이프라인 결과 콘솔 출력 포맷터"

  def print_plan(plan) do
    IO.puts("\n📋 [기획팀] 서브태스크 분해 완료 (#{plan["duration_seconds"]}s)")
    Enum.each(plan["subtasks"] || [], fn t ->
      IO.puts("   [#{t["task_id"]}] #{t["description"]}")
    end)
  end

  def print_implement(impl) do
    IO.puts("\n⚙️  [구현팀] 병렬 실행 완료 (#{impl["duration_seconds"]}s)")
    Enum.each(impl["results"] || [], fn r ->
      status_icon = if r["status"] == "solved", do: "✅", else: "❌"
      IO.puts("   #{status_icon} [#{r["task_id"]}] #{String.slice(r["output"] || "", 0, 60)}...")
    end)
  end

  def print_validate(valid) do
    score = valid["overall_quality_score"]
    IO.puts("\n🔍 [검증팀] 품질 평가 완료 (#{valid["duration_seconds"]}s) — 종합 점수: #{score}")
    Enum.each(valid["validations"] || [], fn v ->
      icon = if v["passed"], do: "✅", else: "⚠️ "
      IO.puts("   #{icon} [#{v["task_id"]}] score: #{v["score"]} — #{v["feedback"]}")
    end)
    if length(valid["retry_tasks"] || []) > 0 do
      IO.puts("   🔄 재시도 필요: #{Enum.join(valid["retry_tasks"], ", ")}")
    end
  end

  def print_demo(demo) do
    IO.puts("\n🎯 [데모팀] 결과 요약 (#{demo["duration_seconds"]}s)")
    IO.puts("   #{demo["summary"]}")
    IO.puts("\n   주요 인사이트:")
    Enum.each(demo["highlights"] || [], fn h ->
      IO.puts("   • #{h}")
    end)
    IO.puts("\n" <> String.duplicate("─", 60))
    IO.puts(demo["demo_output"] || "")
    IO.puts(String.duplicate("─", 60))
  end

  def print_analysis(analysis) do
    m = analysis["pipeline_metrics"] || %{}
    IO.puts("\n📊 [효과팀] 파이프라인 성과 분석")
    IO.puts("   총 소요시간: #{m["total_duration_seconds"]}s")
    IO.puts("   총 태스크: #{m["total_tasks"]}개")
    IO.puts("   성공률: #{Float.round((m["success_rate"] || 0) * 100, 1)}%")
    IO.puts("   평균 품질: #{m["average_quality_score"]}")

    bottlenecks = analysis["bottlenecks"] || []
    if length(bottlenecks) > 0 do
      IO.puts("\n   ⚠️  병목 지점:")
      Enum.each(bottlenecks, fn b -> IO.puts("   - #{b}") end)
    end

    recs = analysis["recommendations"] || []
    IO.puts("\n   💡 권고사항:")
    Enum.each(recs, fn r -> IO.puts("   - #{r}") end)
  end

  def print_final_banner(session_id) do
    IO.puts("\n" <> String.duplicate("═", 60))
    IO.puts("✅ 파이프라인 완료 — session: #{session_id}")
    IO.puts(String.duplicate("═", 60) <> "\n")
  end
end

defmodule ElixirPipeline do
  @moduledoc """
  ElixirPipeline — Python 멀티에이전트 파이프라인 오케스트레이터

  ## 사용법

      # iex에서
      ElixirPipeline.run("Python 비동기 프로그래밍의 핵심 개념 정리")

      # CLI에서
      mix run -e 'ElixirPipeline.run("목표 입력")'
  """

  defdelegate run(goal), to: ElixirPipeline.PipelineRunner
end

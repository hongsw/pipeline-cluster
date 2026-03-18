defmodule Mix.Tasks.Pipeline.Cli do
  use Mix.Task
  @shortdoc "분산 파이프라인 대화형 CLI 실행"

  def run(_args) do
    Application.ensure_all_started(:elixir_pipeline)
    ElixirPipeline.CLI.start()
  end
end

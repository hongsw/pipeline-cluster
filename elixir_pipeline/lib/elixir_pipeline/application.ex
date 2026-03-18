defmodule ElixirPipeline.Application do
  use Application

  @impl true
  def start(_type, _args) do
    children = [
      ElixirPipeline.WorkerRegistry,
      ElixirPipeline.RegistrationServer
    ]
    opts = [strategy: :one_for_one, name: ElixirPipeline.Supervisor]
    Supervisor.start_link(children, opts)
  end
end

import Config

config :elixir_pipeline,
  python_server_url: System.get_env("PYTHON_SERVER_URL", "http://localhost:4002"),
  request_timeout_ms: 30_000,
  max_retry_attempts: 2

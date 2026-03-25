# H3 검증: Elixir ↔ Python HTTP 통신
#
# 사전 조건:
#   1. validate_h2_worker_server.py 가 실행 중이어야 함 (port 4001)
#   2. Elixir + Mix 설치 필요
#   3. HTTPoison, Jason 의존성 필요
#
# 실행 방법 (단독 스크립트로 실행):
#   mix run validate_h3_elixir_http.exs
#
# 또는 Mix 프로젝트 없이 인라인으로 실행:
#   elixir -e '...'  (아래 참고)
#
# 성공 기준: Python 서버로부터 {"pong": true} 수신

# ── 의존성이 없는 경우 순수 Erlang :httpc 를 사용 ──────────────────────────────
# Mix 없이도 검증 가능하도록 :httpc (OTP 내장)로 구현.

defmodule H3Validator do
  @python_server "http://localhost:4001"

  def run do
    IO.puts("[H3] Starting Elixir → Python HTTP validation")

    # OTP 내장 :httpc 초기화
    :inets.start()
    :ssl.start()

    # 1. Ping 테스트
    IO.puts("[H3] Step 1: Sending GET /ping to Python server...")
    case ping() do
      {:ok, body} ->
        IO.puts("[H3] Ping response: #{body}")
        if String.contains?(body, "pong") do
          IO.puts("[H3] ✅ Ping OK")
        else
          IO.puts("[H3] ❌ Unexpected ping response")
          System.halt(1)
        end

      {:error, reason} ->
        IO.puts("[H3] ❌ Ping failed: #{inspect(reason)}")
        IO.puts("[H3] Make sure validate_h2_worker_server.py is running on port 4001")
        System.halt(1)
    end

    # 2. /run-task POST 테스트
    IO.puts("\n[H3] Step 2: Sending POST /run-task to Python server...")
    payload = ~s({"task_id":"h3-test","query":"Elixir test query","session_id":"sess-h3","assigned_agent_id":"elixir-agent"})

    case post_task(payload) do
      {:ok, body} ->
        IO.puts("[H3] Task response: #{body}")
        if String.contains?(body, "is_solved") do
          IO.puts("[H3] ✅ POST /run-task OK")
          IO.puts("\n✅ H3 PASSED: Elixir ↔ Python HTTP 통신 성공")
        else
          IO.puts("[H3] ❌ Unexpected task response")
          System.halt(1)
        end

      {:error, reason} ->
        IO.puts("[H3] ❌ POST /run-task failed: #{inspect(reason)}")
        System.halt(1)
    end
  end

  defp ping do
    url = ~c"#{@python_server}/ping"
    case :httpc.request(:get, {url, []}, [], []) do
      {:ok, {{_, 200, _}, _headers, body}} ->
        {:ok, List.to_string(body)}
      {:ok, {{_, status, _}, _, body}} ->
        {:error, "HTTP #{status}: #{List.to_string(body)}"}
      {:error, reason} ->
        {:error, reason}
    end
  end

  defp post_task(json_body) do
    url = ~c"#{@python_server}/run-task"
    body = String.to_charlist(json_body)
    content_type = ~c"application/json"

    case :httpc.request(:post, {url, [], content_type, body}, [], []) do
      {:ok, {{_, 200, _}, _headers, resp_body}} ->
        {:ok, List.to_string(resp_body)}
      {:ok, {{_, status, _}, _, resp_body}} ->
        {:error, "HTTP #{status}: #{List.to_string(resp_body)}"}
      {:error, reason} ->
        {:error, reason}
    end
  end
end

H3Validator.run()

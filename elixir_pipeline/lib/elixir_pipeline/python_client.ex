defmodule ElixirPipeline.PythonClient do
  @moduledoc """
  Python 파이프라인 서버 HTTP 클라이언트.
  OTP 내장 :httpc + Jason 사용 (외부 HTTP 라이브러리 불필요)
  """

  def base_url do
    Application.get_env(:elixir_pipeline, :python_server_url, "http://localhost:4002")
  end

  def timeout_ms do
    Application.get_env(:elixir_pipeline, :request_timeout_ms, 30_000)
  end

  @doc "GET 요청 - JSON 응답 반환"
  def get(path) do
    url = String.to_charlist("#{base_url()}#{path}")
    case :httpc.request(:get, {url, []}, [{:timeout, timeout_ms()}], []) do
      {:ok, {{_, 200, _}, _headers, body}} ->
        Jason.decode(IO.iodata_to_binary(body))
      {:ok, {{_, status, _}, _, body}} ->
        {:error, "HTTP #{status}: #{IO.iodata_to_binary(body)}"}
      {:error, reason} ->
        {:error, inspect(reason)}
    end
  end

  @doc "POST 요청 - map을 JSON으로 인코딩하여 전송, JSON 응답 반환"
  def post(path, payload) do
    url = String.to_charlist("#{base_url()}#{path}")
    body = Jason.encode!(payload)
    content_type = ~c"application/json"

    case :httpc.request(
           :post,
           {url, [], content_type, body},
           [{:timeout, timeout_ms()}],
           []
         ) do
      {:ok, {{_, 200, _}, _headers, resp_body}} ->
        Jason.decode(List.to_string(resp_body))
      {:ok, {{_, status, _}, _, resp_body}} ->
        {:error, "HTTP #{status}: #{List.to_string(resp_body)}"}
      {:error, reason} ->
        {:error, inspect(reason)}
    end
  end

  @doc "특정 URL에 POST 요청 (분산 워커용)"
  def post_to(base, path, payload) do
    url = String.to_charlist("#{base}#{path}")
    body = Jason.encode!(payload)
    content_type = ~c"application/json"

    case :httpc.request(
           :post,
           {url, [], content_type, body},
           [{:timeout, timeout_ms()}],
           []
         ) do
      {:ok, {{_, 200, _}, _headers, resp_body}} ->
        Jason.decode(IO.iodata_to_binary(resp_body))
      {:ok, {{_, status, _}, _, resp_body}} ->
        {:error, "HTTP #{status}: #{IO.iodata_to_binary(resp_body)}"}
      {:error, reason} ->
        {:error, inspect(reason)}
    end
  end

  @doc "서버 헬스 체크"
  def health_check do
    case get("/health") do
      {:ok, %{"status" => "ok"}} -> :ok
      {:ok, body} -> {:error, "Unexpected health response: #{inspect(body)}"}
      {:error, reason} -> {:error, reason}
    end
  end
end

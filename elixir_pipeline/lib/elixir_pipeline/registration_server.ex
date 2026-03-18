defmodule ElixirPipeline.RegistrationServer do
  @moduledoc """
  :gen_tcp 기반 최소 HTTP 서버 (외부 라이브러리 없음).
  Python 워커의 등록(/register), 하트비트(/heartbeat), 워커 목록(/workers) 처리.
  포트: REGISTRATION_PORT 환경변수 (기본 4001)

  클러스터 참여 스크립트 배포:
    GET /join     — 새 머신에서 curl http://오케스트레이터:4001/join | bash 로 즉시 합류
    GET /join.sh  — 동일 (파일명 명시)
  """
  use GenServer
  require Logger

  def start_link(opts \\ []) do
    GenServer.start_link(__MODULE__, opts, name: __MODULE__)
  end

  def port do
    System.get_env("REGISTRATION_PORT", "4001") |> String.to_integer()
  end

  @impl true
  def init(_opts) do
    p = port()
    {:ok, listen_socket} = :gen_tcp.listen(p, [
      :binary,
      packet: :raw,
      active: false,
      reuseaddr: true
    ])
    Logger.info("[RegistrationServer] Listening on port #{p}")
    send(self(), :accept)
    {:ok, %{listen_socket: listen_socket}}
  end

  @impl true
  def handle_info(:accept, %{listen_socket: ls} = state) do
    case :gen_tcp.accept(ls, 1000) do
      {:ok, client} ->
        spawn(fn -> handle_client(client) end)
      {:error, :timeout} ->
        :ok
      {:error, reason} ->
        Logger.warning("[RegistrationServer] accept error: #{inspect(reason)}")
    end
    send(self(), :accept)
    {:noreply, state}
  end

  # ── Private ──────────────────────────────────────────────────────────────

  defp handle_client(socket) do
    case :gen_tcp.recv(socket, 0, 5000) do
      {:ok, data} ->
        {method, path, body, host} = parse_http(data)
        response = dispatch(method, path, body, host)
        :gen_tcp.send(socket, response)
      {:error, _} ->
        :ok
    end
    :gen_tcp.close(socket)
  end

  defp parse_http(data) do
    lines = String.split(data, "\r\n")
    [request_line | rest] = lines
    [method, path | _] = String.split(request_line, " ")

    # 헤더와 바디 분리 (빈 줄 기준)
    body_index = Enum.find_index(rest, &(&1 == "")) || length(rest)
    headers = Enum.take(rest, body_index)
    body = rest |> Enum.drop(body_index + 1) |> Enum.join("\r\n") |> String.trim()

    # Host 헤더 추출 (join 스크립트 URL 생성에 사용)
    host = headers
           |> Enum.find_value("", fn h ->
             case String.split(h, ": ", parts: 2) do
               ["Host", v] -> v
               _ -> nil
             end
           end)

    {method, path, body, host}
  end

  defp dispatch("POST", "/register", body, _host) do
    case Jason.decode(body) do
      {:ok, info} ->
        ElixirPipeline.WorkerRegistry.register_worker(info)
        json_200(%{"status" => "registered", "worker_id" => info["worker_id"]})
      {:error, _} ->
        json_400("Invalid JSON")
    end
  end

  defp dispatch("POST", "/heartbeat", body, _host) do
    case Jason.decode(body) do
      {:ok, %{"worker_id" => wid}} ->
        ElixirPipeline.WorkerRegistry.heartbeat(wid)
        json_200(%{"status" => "ok"})
      _ ->
        json_400("worker_id required")
    end
  end

  defp dispatch("GET", "/workers", _body, _host) do
    workers = ElixirPipeline.WorkerRegistry.list_workers()
    summary = Map.new(workers, fn {team, list} ->
      healthy = Enum.count(list, & &1.healthy)
      {team, %{"total" => length(list), "healthy" => healthy}}
    end)
    json_200(summary)
  end

  defp dispatch("POST", "/run", body, _host) do
    case Jason.decode(body) do
      {:ok, %{"goal" => goal}} ->
        Logger.info("[RegistrationServer] Pipeline triggered: #{goal}")
        case ElixirPipeline.PipelineRunner.run(goal) do
          {:ok, _result} ->
            json_200(%{"status" => "completed", "goal" => goal})
          {:error, reason} ->
            err_body = Jason.encode!(%{"error" => inspect(reason)})
            "HTTP/1.1 500 Internal Server Error\r\nContent-Type: application/json\r\nContent-Length: #{byte_size(err_body)}\r\n\r\n#{err_body}"
        end
      _ ->
        json_400("'goal' is required")
    end
  end

  # ── 클러스터 참여 스크립트 배포 ──────────────────────────────────────────────
  # 새 머신에서:  curl http://오케스트레이터:4001/join | bash
  defp dispatch("GET", path, _body, host) when path in ["/join", "/join.sh"] do
    orchestrator_url = System.get_env("ORCHESTRATOR_HOST") ||
      (if host != "", do: "http://#{host}", else: "http://localhost:#{port()}")

    script = join_script(orchestrator_url)
    "HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Disposition: inline; filename=\"join.sh\"\r\nContent-Length: #{byte_size(script)}\r\n\r\n#{script}"
  end

  defp dispatch(method, path, _body, _host) do
    Logger.debug("[RegistrationServer] 404: #{method} #{path}")
    "HTTP/1.1 404 Not Found\r\nContent-Length: 9\r\n\r\nNot Found"
  end

  # ── join.sh 스크립트 동적 생성 ────────────────────────────────────────────────
  defp join_script(orchestrator_url) do
    join_sh_path = Path.join([
      :code.priv_dir(:elixir_pipeline) |> to_string(),
      "..", "..", "..", "..", "scripts", "join.sh"
    ]) |> Path.expand()

    if File.exists?(join_sh_path) do
      # scripts/join.sh 파일을 읽어서 ORCHESTRATOR_URL 기본값 주입
      File.read!(join_sh_path)
      |> String.replace(
        ~s(ORCHESTRATOR_URL="${ORCHESTRATOR_URL:-${1:-}}"),
        ~s(ORCHESTRATOR_URL="${ORCHESTRATOR_URL:-${1:-#{orchestrator_url}}}")
      )
    else
      # 파일이 없으면 최소 안내 스크립트 반환
      """
      #!/usr/bin/env bash
      echo "오케스트레이터: #{orchestrator_url}"
      echo "프로젝트를 클론한 후 실행하세요:"
      echo "  bash scripts/join.sh #{orchestrator_url}"
      """
    end
  end

  defp json_200(data) do
    body = Jason.encode!(data)
    "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: #{byte_size(body)}\r\n\r\n#{body}"
  end

  defp json_400(msg) do
    body = Jason.encode!(%{"error" => msg})
    "HTTP/1.1 400 Bad Request\r\nContent-Type: application/json\r\nContent-Length: #{byte_size(body)}\r\n\r\n#{body}"
  end
end

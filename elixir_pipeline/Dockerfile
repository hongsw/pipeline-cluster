FROM elixir:1.18-alpine
WORKDIR /app
RUN apk add --no-cache build-base
COPY mix.exs mix.lock ./
RUN mix local.hex --force && mix local.rebar --force
RUN mix deps.get && mix deps.compile
COPY . .
RUN MIX_ENV=prod mix compile
ENV MIX_ENV=prod
CMD ["mix", "run", "--no-halt"]

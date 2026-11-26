FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential file \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . .

# Recompila o wrapper DENTRO do container Linux — garante que autocaflood
# e o caflood (ELF já incluso) rodem no mesmo ambiente binário.
RUN rm -f *.o autocaflood && make

ENTRYPOINT ["./autocaflood"]
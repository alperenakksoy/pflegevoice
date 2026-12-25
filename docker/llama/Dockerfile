# llama.cpp from its official release, pinned by checksum. Runs on the CPU.
# For a GPU, use another OpenAI-compatible server and set PV_LLM_BASE_URL.
FROM ubuntu:24.04
ARG TARGETARCH
ARG VERSION=b13706
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl libgomp1 libssl3t64 libstdc++6 \
    && rm -rf /var/lib/apt/lists/*
RUN case "$TARGETARCH" in \
        amd64) arch=x64;   sha=08e18ed1329cfde9c86605ca414719e9de5079872a85f7dcfbd0e56ab769385d ;; \
        arm64) arch=arm64; sha=3023fed766c23ce40f8741ed1a221a1aa31a4469f6d42973618daa962c6f0f60 ;; \
        *) echo "no llama.cpp release for $TARGETARCH" >&2; exit 1 ;; \
    esac \
    && curl -fsSL --retry 3 -o /tmp/llama.tar.gz \
        "https://github.com/ggml-org/llama.cpp/releases/download/$VERSION/llama-$VERSION-bin-ubuntu-$arch.tar.gz" \
    && echo "$sha  /tmp/llama.tar.gz" | sha256sum -c - \
    && mkdir /opt/llama && tar -xzf /tmp/llama.tar.gz -C /opt/llama --strip-components=1 \
    && rm /tmp/llama.tar.gz
RUN useradd --system --no-create-home llama
USER llama
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=5s --start-period=180s --retries=6 \
    CMD ["curl", "-fsS", "http://127.0.0.1:8080/health"]
ENTRYPOINT ["/opt/llama/llama-server", "--host", "0.0.0.0", "--port", "8080"]

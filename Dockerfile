# syntax=docker/dockerfile:1.7
# One image, two roles: the lab API (default) and the runner that executes
# learners' terraform and oc commands. See compose.yaml.
ARG TERRAFORM_VERSION=1.17.3
ARG OC_CHANNEL=stable-4.20
# Docker Hub rate-limited? --build-arg REGISTRY=mirror.gcr.io/
ARG REGISTRY=docker.io/

FROM ${REGISTRY}oven/bun:1.4.4 AS web
WORKDIR /web
COPY web/package.json web/bun.lock ./
# Behind a TLS-intercepting proxy? Pass its CA: --secret id=ca_bundle,src=/path/ca.pem
RUN --mount=type=secret,id=ca_bundle,required=false \
    if [ -f /run/secrets/ca_bundle ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca_bundle; fi; \
    bun install --frozen-lockfile
COPY web/ ./
RUN bun run build

FROM ${REGISTRY}library/debian:trixie-slim AS tools
ARG TERRAFORM_VERSION OC_CHANNEL TARGETARCH
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl unzip && rm -rf /var/lib/apt/lists/*
WORKDIR /out
RUN --mount=type=secret,id=ca_bundle,required=false \
    if [ -f /run/secrets/ca_bundle ]; then export CURL_CA_BUNDLE=/run/secrets/ca_bundle SSL_CERT_FILE=/run/secrets/ca_bundle; fi; \
    arch=${TARGETARCH:-amd64}; \
    curl -fsSLo tf.zip "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/terraform_${TERRAFORM_VERSION}_linux_${arch}.zip" \
 && unzip -q tf.zip terraform && rm tf.zip \
 && ocarch=$([ "$arch" = arm64 ] && echo arm64 || echo x86_64) \
 && curl -fsSL "https://mirror.openshift.com/pub/openshift-v4/${ocarch}/clients/ocp/${OC_CHANNEL}/openshift-client-linux.tar.gz" | tar -xz oc \
 && ln -s oc kubectl
COPY deploy/terraform/providers.tf /mirror-src/providers.tf
COPY deploy/terraform/extra/providers.tf /mirror-src/extra/providers.tf
COPY deploy/terraform/unpack-mirror.sh /mirror-src/unpack-mirror.sh
RUN --mount=type=secret,id=ca_bundle,required=false \
    if [ -f /run/secrets/ca_bundle ]; then export SSL_CERT_FILE=/run/secrets/ca_bundle; fi; \
    for d in /mirror-src /mirror-src/extra; do \
      (cd $d && /out/terraform providers mirror -platform=linux_${TARGETARCH:-amd64} /opt/tf-mirror) || exit 1; \
    done; \
    sh /mirror-src/unpack-mirror.sh /opt/tf-mirror

FROM ${REGISTRY}library/python:3.13-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git jq less && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY server/requirements.txt server/requirements.txt
RUN --mount=type=secret,id=ca_bundle,required=false \
    if [ -f /run/secrets/ca_bundle ]; then export PIP_CERT=/run/secrets/ca_bundle; fi; \
    pip install -r server/requirements.txt
COPY --from=tools /out/terraform /out/oc /usr/local/bin/
RUN ln -s oc /usr/local/bin/kubectl
COPY --from=tools /opt/tf-mirror /opt/tf-mirror
COPY deploy/terraform/terraformrc /etc/tf-lab/terraformrc
COPY server/ server/
COPY plugins/ plugins/
COPY deploy/ deploy/
COPY scripts/ scripts/
COPY --from=web /web/dist web/dist
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin lab \
 && mkdir -p /workspaces /var/lib/tf-lab-scenario && chown 10001 /workspaces /var/lib/tf-lab-scenario
USER 10001
ENV PYTHONPATH=/app/server \
    TF_LAB_PLUGINS_DIR=/app/plugins \
    TF_LAB_STATIC_DIR=/app/web/dist
EXPOSE 8000
ENTRYPOINT ["python", "-m", "tf_lab"]
CMD ["api"]

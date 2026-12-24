# One image: Hermes, the setup and the templates. No keys and no data: those live in the /data volume.
FROM python:3.12-slim-bookworm
ARG HERMES_VERSION=0.19.0
ARG IMAGE=ghcr.io/alfredobrade/yaca-agent

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates tini \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 1000 hermes \
 && mkdir /data && chown hermes:hermes /data
RUN pip install --no-cache-dir "hermes-agent[messaging,cron]==${HERMES_VERSION}"

COPY factory /opt/yaca/factory
COPY templates /opt/yaca/templates
COPY LICENSE THIRD_PARTY_NOTICES.md /opt/yaca/
RUN python /opt/yaca/factory/factory.py check

ENV PYTHONUNBUFFERED=1 HERMES_HOME=/data/hermes YACA_IMAGE=${IMAGE}
USER hermes
WORKDIR /data
VOLUME /data
ENTRYPOINT ["tini", "--", "python", "/opt/yaca/factory/factory.py"]
CMD ["start"]

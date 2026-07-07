# Chaincode-as-a-Service image for the reputation ChainCode.
#
# Stage 1 compiles the Go chaincode server. Stage 2 packages the binary together
# with the analysis tooling that SubmitMetrics shells out to during endorsement:
# git (repository fetch), python3 and the CBO traversal script, and Radon. Radon
# is pinned to 6.0.1 so on-chain metric values match the reference results in
# Chapter 6.
#
# Built and run by test-network's deployCCAAS:
#   docker build -f chaincode/Dockerfile -t reputation_ccaas_image:latest \
#     --build-arg CC_SERVER_PORT=9999 chaincode/

ARG CC_SERVER_PORT=9999

FROM golang:1.23 AS build
WORKDIR /src
COPY . .
RUN go mod download
RUN CGO_ENABLED=0 GOOS=linux go build -o /chaincode-server .

FROM python:3.11-slim
ARG CC_SERVER_PORT
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && pip install --no-cache-dir radon==6.0.1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=build /chaincode-server /chaincode-server
COPY cbo.py /opt/reputation/cbo.py
ENV CBO_SCRIPT=/opt/reputation/cbo.py
# analyze.py is the reference analysis script whose SHA-256 SubmitMetrics
# verifies against the client-submitted analyzerHash (Sections 4.3.4, 5.2.4).
# It is a byte-identical copy of src/analyze.py; keep the two in sync.
COPY analyze.py /opt/reputation/analyze.py
ENV ANALYZER_SCRIPT=/opt/reputation/analyze.py
EXPOSE ${CC_SERVER_PORT}
CMD ["/chaincode-server"]

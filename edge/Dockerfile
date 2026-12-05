# Edge inference container (OT Level 2). Phase 0 stub: proves the image builds and runs.
FROM python:3.12.13-slim-bookworm
RUN useradd --create-home --uid 10001 edge
USER edge
WORKDIR /home/edge
CMD ["python", "-c", "print('edge inference stub: ok')"]

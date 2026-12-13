# Trace a missing event

1. Check named logger levels and propagation. Core sets `noisy_loggers` to WARNING.
   Root uses the minimum of the default and explicit file/Loki thresholds even when
   stdout is disabled. A queue uses its lowest sink threshold; sinks filter again.
2. For DEBUG in a file but INFO on stdout, use the default level with
   `file=RotatingFileConfig("logs/app.jsonl", level="DEBUG")`. Mode changes only
   presentation: stdout uses Rich in DEV, indented JSON in DEBUG, one line in PROD.
   File and Loki always emit single-line JSON, preserving Unicode with `str` fallback.
   File creates parents and rotates UTF-8 output by byte size. Zero backups disables rollover.
3. For remote warnings use `loki=LokiConfig(url=push_url, level="WARNING")` with the
   `loki` extra and caller-provided push endpoint. Version `1` tags are `application`
   and `environment` (mode value); custom labels override both. A configured handler
   does not verify connectivity. HTTP connect/read timeout is 3 s, not a total deadline.
4. Check shutdown stderr for drops and uncaught sink errors. Console/file share a worker;
   Loki has its own. Each queue holds `queue_size` records. Overflow drops the incoming
   record for that group. `local_queue_timeout=0.05` trades up to 50 ms per enqueue
   for fewer local drops; default zero. Loki never waits for space.
5. Join producers, then call `shutdown_logging()`. Pending records are discarded after
   up to five seconds per worker; in-flight I/O may finish later. Do not promise lossless delivery.

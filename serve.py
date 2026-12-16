"""
The production entry point: runs Rasid on a real WSGI server (never app.run).

    python serve.py            (or "rasid.exe serve" — what the Windows service runs)

How it listens comes from the access mode chosen in the setup wizard (see access.py):
  local / tailscale   waitress on 127.0.0.1:<port>  (5000 by default)
  certificate         cheroot with TLS on 0.0.0.0:<https_port>  (443 by default)

Optional environment variables (for running by hand):
    HOST, PORT        override the address
    THREADS           worker threads (default 8)
    FLASK_HTTPS, RASID_TRUST_PROXY   override what the mode decides
"""
import logging
import os
import ssl

import access

logger = logging.getLogger("serve")


def _choose_plan() -> dict:
    p = access.plan()
    if p["tls"]:
        problem = access.check_tls_files(p["cert"], p["key"])
        if problem:
            # A broken certificate must not lock the admin out: fall back to this computer only.
            logger.error("certificate access can't start (%s) — serving on this computer only "
                         "until the admin fixes it", problem)
            p = access.local_plan()
    return p


def _serve_tls(app, host, port, cert, key, threads):
    from cheroot import wsgi
    from cheroot.ssl.builtin import BuiltinSSLAdapter
    server = wsgi.Server((host, port), app, numthreads=threads, server_name="Rasid")
    adapter = BuiltinSSLAdapter(cert, key)
    adapter.context.minimum_version = ssl.TLSVersion.TLSv1_2
    server.ssl_adapter = adapter
    try:
        server.start()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    p = _choose_plan()
    host = os.environ.get("HOST") or p["host"]
    port = int(os.environ.get("PORT") or p["port"])
    threads = int(os.environ.get("THREADS", "8"))
    # These are read when the app is imported, so they are set first.
    os.environ.setdefault("FLASK_HTTPS", "1" if p["https"] else "0")
    os.environ.setdefault("RASID_TRUST_PROXY", "1" if p["trust_proxy"] else "0")
    os.environ["PORT"] = str(port)
    os.environ["RASID_ACCESS_RUNNING"] = access.signature(dict(p, host=host, port=port))
    access.publish_url(dict(p, port=port))

    from app import app, start_background_jobs
    logger.info("Rasid is starting (access=%s) on %s://%s:%s with %s threads",
                p["mode"], "https" if p["tls"] else "http", host, port, threads)
    start_background_jobs()
    if p["tls"]:
        _serve_tls(app, host, port, p["cert"], p["key"], threads)
    else:
        from waitress import serve
        # ident replaces "waitress" in the Server header
        serve(app, host=host, port=port, threads=threads, ident="Rasid")


if __name__ == "__main__":
    main()

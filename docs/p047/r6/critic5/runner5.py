"""(round 6 copy of the critic's round-5 runner5.py: ports 19496-19498 instead of 19280-19282,
reference trees and the server under test from env R6_CLI046 / R6_SRVPROD / R6_SERVER, runs in
R6_RUNS; servers get their own JOBS_DB / ANALYTICS_DB / DAILY_COUNTERS_FILE.)
runner3.py <scenario.py> : starts stub3 + uvicorn new (59be40da) and prod (94114a89), runs
scenario.main(ctx), stops every child by PID. CLIs: new = cli worktree e782690, 046 = d5535f0."""
import importlib.util, json, os, shutil, subprocess, sys, time, urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if os.environ.get("TEE"):
    class _Tee:
        def __init__(self, a, b): self.a, self.b = a, b
        def write(self, x): self.a.write(x); self.b.write(x); self.b.flush(); return len(x)
        def flush(self): self.a.flush(); self.b.flush()
    sys.stdout = _Tee(sys.stdout, open(os.environ["TEE"], "w", encoding="utf-8"))
HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.environ.get("R6_RUNS") or os.path.join(HERE, "runs")
VENV_PY = r"C:\Users\Inzagi\projects\kaeris\i18n_tool\.venv\Scripts\python.exe"
RUN_CLI = r"C:\Users\Inzagi\projects\kaeris\cli\.claude\worktrees\plural-translate-1121\docs\p047\harness\run_cli.py"
CLI = {"new": r"C:\Users\Inzagi\projects\kaeris\cli\.claude\worktrees\plural-translate-1121",
       "046": os.environ["R6_CLI046"]}
SRV = {"new": os.environ.get("R6_SERVER") or r"C:\Users\Inzagi\projects\kaeris\i18n_tool\.claude\worktrees\plural-translate-1121",
       "prod": os.environ["R6_SRVPROD"]}
PORTS = {"stub": 19496, "new": 19497, "prod": 19498}
MODE_FILE = os.path.join(RUNS, "_mode.txt")
STUB_LOG = os.path.join(RUNS, "_stub.jsonl")


class Ctx:
    runs = RUNS

    def mode(self, m):
        open(MODE_FILE, "w", encoding="utf-8").write(m)
        print(f"## stub mode = {m}", flush=True)

    def fresh(self, name):
        d = os.path.join(RUNS, name)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        return d

    def write(self, d, name, body):
        p = os.path.join(d, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(body if isinstance(body, str) else json.dumps(body, ensure_ascii=False, indent=2))

    def read(self, d, name):
        p = os.path.join(d, name)
        return open(p, encoding="utf-8").read() if os.path.isfile(p) else None

    def log_mark(self):
        return sum(1 for _ in open(STUB_LOG, encoding="utf-8")) if os.path.isfile(STUB_LOG) else 0

    def log_since(self, n0):
        lines = open(STUB_LOG, encoding="utf-8").read().splitlines() if os.path.isfile(STUB_LOG) else []
        return [json.loads(l) for l in lines[n0:]]

    def run(self, cli, server, args, cwd, tool="py", show=True, quiet_ok=False):
        cmd = ([sys.executable, RUN_CLI, CLI[cli]] if tool == "py"
               else ["node", os.path.join(CLI[cli], "npm", "bin", "kaeris.js")]) + args
        env = dict(os.environ, PYTHONUTF8="1", CI="1", NO_COLOR="1", PYTHONDONTWRITEBYTECODE="1",
                   KAERIS_API_URL=f"http://127.0.0.1:{PORTS[server]}")
        env.pop("KAERIS_API_KEY", None)
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=300)
        out = (p.stdout + ("\n[stderr] " + p.stderr if p.stderr.strip() else "")).strip()
        if show:
            print(f"$ [{tool} {cli} -> {server}] kaeris {' '.join(args)}  -> exit {p.returncode}", flush=True)
            for l in out.splitlines():
                print("  | " + l, flush=True)
        return p.returncode, out


def wait_up(url, secs=120):
    end = time.time() + secs
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=2).read()
            return True
        except Exception as e:
            if hasattr(e, "code"):
                return True
            time.sleep(0.5)
    return False


def main():
    os.makedirs(RUNS, exist_ok=True)
    spec = importlib.util.spec_from_file_location("scen", sys.argv[1])
    scen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scen)
    procs = []
    if os.path.isfile(STUB_LOG):
        os.remove(STUB_LOG)
    open(MODE_FILE, "w").write("normal")
    servers = getattr(scen, "SERVERS", ("new", "prod"))
    try:
        env = dict(os.environ, MODE_FILE=MODE_FILE, STUB_LOG=STUB_LOG)
        procs.append(subprocess.Popen([VENV_PY, os.path.join(HERE, "stub5.py"), str(PORTS["stub"])], env=env))
        for name in servers:
            env = dict(os.environ, PYTHONUTF8="1", OPENROUTER_API_KEY="ci-not-a-real-key",
                       OPENROUTER_URL=f"http://127.0.0.1:{PORTS['stub']}/api/v1/chat/completions",
                       AUTO_TERMS="0", MAX_RETRIES=os.environ.get("R5_MAX_RETRIES", "1"), PYTHONDONTWRITEBYTECODE="1",
                       ANON_DAILY_CHAR_CAP="1000000000", ANON_DAILY_CHAR_CAP_PER_IP="1000000000",
                       JOBS_DB=os.path.join(RUNS, f"_jobs-{name}.db"),
                       ANALYTICS_DB=os.path.join(RUNS, f"_analytics-{name}.db"),
                       DAILY_COUNTERS_FILE=os.path.join(RUNS, f"_daily-{name}.json"))
            procs.append(subprocess.Popen(
                [VENV_PY, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(PORTS[name]),
                 "--log-level", "warning"], cwd=os.path.join(SRV[name], "backend"), env=env,
                stdout=open(os.path.join(RUNS, f"_server-{name}.log"), "w"), stderr=subprocess.STDOUT))
        print(f"# pids {' '.join(str(p.pid) for p in procs)}", flush=True)
        for name in servers:
            if not wait_up(f"http://127.0.0.1:{PORTS[name]}/api/languages"):
                print(f"server {name} did not come up")
                return 2
            cfg = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORTS[name]}/api/config").read())
            print(f"# server {name} up, plural_forms={cfg.get('plural_forms')!r}", flush=True)
        scen.main(Ctx())
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(10)
            except Exception:
                p.kill()
        print(f"# stopped pids {' '.join(str(p.pid) for p in procs)}: rc {[p.poll() for p in procs]}", flush=True)


if __name__ == "__main__":
    sys.exit(main() or 0)

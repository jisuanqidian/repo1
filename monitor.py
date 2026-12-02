import sys, time, subprocess, re, threading, tty, termios, argparse, shutil

# ==================== CONFIGURATION AREA ====================
TASKS = [
    ("Simulation_Task_A", "sleep 10"),
    ("Simulation_Task_B", "sleep 10"),
    ("Simulation_Task_C", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
    ("Simulation_Task_D", "sleep 10"),
]
# ============================================================

job_ids          = []
job_names        = {}
all_submitted_ids= []

# mode: "summary" | "detail" | "running" | "paused"
mode        = "summary"
prev_mode   = "detail"   # what 'p' returns to
exit_flag   = False
state_lock  = threading.Lock()
start_time  = 0.0
start_label = ""          # "Started: 2026-06-01 15:30"
last_printed_lines = 0

# ========================= COLORS ===========================
def _c(code): return "\033[{}m".format(code)
R = _c(0)
def red(t):        return _c('38;5;167') + t + R
def green(t):      return _c('38;5;48')  + t + R
def bold_green(t): return _c('1;38;5;48')+ t + R
def yellow(t):     return _c('38;5;222') + t + R
def cyan(t):       return _c('38;5;81')  + t + R
def grey(t):       return _c('38;5;244') + t + R
def bold(t):       return _c('1')        + t + R
def strip(t):      return re.sub(r'\033\[[0-9;]*m', '', t)
# ============================================================

def term_height():
    try:    return shutil.get_terminal_size().lines
    except: return 24

def elapsed_str():
    e = int(time.time() - start_time)
    h, r = divmod(e, 3600); m, s = divmod(r, 60)
    return "{:02d}:{:02d}:{:02d}".format(h, m, s)

def footer_line():
    """One-line footer shown at the bottom of every display mode."""
    return grey("  {}   elapsed {}".format(start_label, elapsed_str()))

# ─── box drawing ─────────────────────────────────────────────
def box_print(lines, title=None):
    """Print a cyan-bordered box that auto-sizes to the widest line."""
    all_text = [strip(l) for l in lines]
    if title:
        all_text.append(strip(title))
    inner = max(len(t) for t in all_text) + 2   # +2 for one-space padding each side
    inner = max(inner, 30)

    def row(content):
        pad = inner - len(strip(content))
        return cyan("│") + " " + content + " " * pad + " " + cyan("│")

    print(cyan("┌" + "─" * (inner + 2) + "┐"))
    if title:
        centered = strip(title).center(inner)
        print(cyan("│") + " " + bold(centered) + " " + cyan("│"))
        print(cyan("├" + "─" * (inner + 2) + "┤"))
    for l in lines:
        print(row(l))
    print(cyan("└" + "─" * (inner + 2) + "┘"))

# ─── keyboard ────────────────────────────────────────────────
def get_key():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        return sys.stdin.read(1)
    except Exception:
        return ''
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)

def keyboard_listener():
    global mode, prev_mode, exit_flag, last_printed_lines
    while not exit_flag:
        try:   key = get_key()
        except: break
        if exit_flag: break

        with state_lock:
            if key in ('e', 'E'):
                clear_lines()
                last_printed_lines = 0
                if mode == "summary":
                    # summary -> detail
                    mode = "detail"
                    prev_mode = "detail"
                else:
                    # any other mode -> back to summary
                    mode = "summary"
                    prev_mode = "detail"

            elif key in ('r', 'R'):
                if mode == "detail":
                    # detail -> running
                    clear_lines()
                    last_printed_lines = 0
                    mode = "running"
                elif mode == "running":
                    # running -> detail
                    clear_lines()
                    last_printed_lines = 0
                    mode = "detail"

            elif key in ('p', 'P'):
                if mode == "paused":
                    # resume to whatever was paused
                    mode = prev_mode
                elif mode in ("detail", "running"):
                    prev_mode = mode
                    mode = "paused"

            elif key == '\x03':
                exit_flag = True
                break

        trigger_refresh()

# ─── screen management ───────────────────────────────────────
def clear_lines():
    global last_printed_lines
    if last_printed_lines > 0:
        n = min(last_printed_lines, term_height() - 1)
        sys.stdout.write(("\033[F\033[2K" * n) + "\r")
        sys.stdout.flush()

# ─── display payloads ────────────────────────────────────────
def hint_for_mode():
    if mode == "summary":
        return grey("[e] all jobs  [r] ─  [p] ─")
    elif mode == "detail":
        return grey("[e] summary  [r] active only  [p] pause")
    elif mode == "running":
        return grey("[e] summary  [r] all jobs  [p] pause")
    elif mode == "paused":
        return grey("[e] summary  [p] resume")
    return ""

def summary_line(run, pend, done):
    parts = []
    if run  > 0: parts.append(bold_green("{} running".format(run)))
    if pend > 0: parts.append(yellow("{} pending".format(pend)))
    if done > 0: parts.append(green("{} done".format(done)))
    body = "  " + ",  ".join(parts) if parts else grey("  all idle")
    return "\r\033[2K{}    {}   {}".format(body, grey(elapsed_str()), hint_for_mode())

def build_detail_lines(details, active_only=False):
    """Build the inner lines for detail/running/paused view."""
    LIVE = {"RUN", "PEND", "USUSP", "PSUSP", "SSUSP", "WAIT", "UNKWN"}
    display = details or [(jid, job_names[jid], "PEND") for jid in all_submitted_ids]
    if active_only:
        display = [(jid, n, st) for jid, n, st in display if st in LIVE]

    lines = []
    for jid, name, status in display:
        if   status == "RUN":  tag = bold_green("RUN ")
        elif status == "PEND": tag = yellow("PEND")
        elif status == "EXIT": tag = red("EXIT")
        elif status == "DONE": tag = green("DONE")
        else:                  tag = grey(status[:4].ljust(4))
        lines.append("  [{}]  {}  {}".format(tag, grey(jid), name))
    return lines

def detail_payload(details, active_only=False):
    if mode == "paused":
        title = "PAUSED  ─  {}".format("active jobs" if prev_mode == "running" else "all jobs")
    elif active_only:
        title = "ACTIVE JOBS  (RUN / PEND)"
    else:
        title = "ALL JOBS"

    job_lines = build_detail_lines(details, active_only=active_only)
    if not job_lines:
        job_lines = [grey("  (no jobs to display)")]

    sep_line  = cyan("─" * max(len(strip(l)) for l in job_lines))
    out = []
    out.append("\r" + sep_line)
    out.append("\r  " + bold(title) + "    " + grey(elapsed_str()))
    out.append("\r" + grey(start_label))
    out.append("\r" + sep_line)
    for l in job_lines:
        out.append("\r" + l)
    out.append("\r" + sep_line)
    out.append("\r" + hint_for_mode())
    out.append("\r" + footer_line())
    return out

# ─── main refresh ────────────────────────────────────────────
def trigger_refresh():
    global last_printed_lines
    run, pend, done, details = query_jobs()

    with state_lock:
        if mode == "summary":
            clear_lines()
            last_printed_lines = 0
            sys.stdout.write(summary_line(run, pend, done))

        elif mode == "detail":
            lines = detail_payload(details, active_only=False)
            fits  = len(lines) < term_height()
            clear_lines()
            last_printed_lines = len(lines) if fits else 0
            sys.stdout.write("\n".join(lines) + "\n")

        elif mode == "running":
            lines = detail_payload(details, active_only=True)
            fits  = len(lines) < term_height()
            clear_lines()
            last_printed_lines = len(lines) if fits else 0
            sys.stdout.write("\n".join(lines) + "\n")

        elif mode == "paused":
            # paused: show but don't auto-clear (user must press p)
            lines = detail_payload(details, active_only=(prev_mode == "running"))
            fits  = len(lines) < term_height()
            clear_lines()
            last_printed_lines = len(lines) if fits else 0
            sys.stdout.write("\n".join(lines) + "\n")

        sys.stdout.flush()

job_seen = set()
def _parse_bjobs(output):
    """Parse `bjobs -a -w` output into {jid: STAT}, matching only real job rows.

    A valid job row starts with the numeric JOBID as the first column and has
    STAT as the 3rd column:  JOBID USER STAT QUEUE ...
    Using a per-line, first-column match avoids the substring/column
    mis-matches that the old re.search(jid) had.
    """
    status_map = {}
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0].isdigit():
            status_map[parts[0]] = parts[2]
    return status_map

def query_jobs():
    if not all_submitted_ids:
        return 0, 0, 0, []

    ids_str = " ".join(all_submitted_ids)
    # `-a` keeps finished jobs visible for a while; `2>&1` folds the
    # "Job <id> is not found" notices into stdout instead of raising.
    # We ONLY ever query our own submitted ids, never a bare `bjobs`,
    # so unrelated cluster jobs can never be counted.
    # Use subprocess.run (not check_output) so a non-zero exit code from
    # bjobs (e.g. all ids already aged out) does not raise; we parse
    # whatever text is available and fall back to job_seen below.
    proc = subprocess.run(
        "bjobs -a -w {} 2>&1".format(ids_str), shell=True,
        stdout=subprocess.PIPE, encoding='utf-8')
    output = proc.stdout or ""

    status_map = _parse_bjobs(output)

    details = []
    run, pend, done = 0, 0, 0
    for jid in list(all_submitted_ids):
        if jid in status_map:
            status = status_map[jid]
            job_seen.add(jid)
        else:
            # Not in bjobs output. If we saw it running/pending before, it
            # has finished and aged out; otherwise it's still queued.
            status = "DONE" if jid in job_seen else "PEND"

        details.append((jid, job_names[jid], status))

        if status == "RUN":
            run += 1
        elif status == "PEND":
            pend += 1
        elif status in ("DONE", "EXIT"):
            done += 1
            if jid in job_ids:
                job_ids.remove(jid)

    return run, pend, done, details
## ─── bjobs query ─────────────────────────────────────────────
#def query_jobs():
#    global job_ids
#    if not all_submitted_ids: return 0, 0, 0, []
#
#    ids_str = " ".join(all_submitted_ids)
#    try:
#        output = subprocess.check_output(
#            "bjobs -w {} 2>&1".format(ids_str), shell=True, encoding='utf-8')
#
#        if all("is not found" in ln for ln in output.splitlines() if ln.strip()):
#            return 0, len(job_ids), 0, [(jid, job_names[jid], "PEND") for jid in all_submitted_ids]
#
#        details = []
#        for jid in list(all_submitted_ids):
#            m = re.search(r"{}\s+\S+\s+(\S+)".format(jid), output)
#            status = m.group(1) if m else "DONE"
#            details.append((jid, job_names[jid], status))
#            if status in ("DONE", "EXIT") and jid in job_ids:
#                job_ids.remove(jid)
#
#        run  = len(re.findall(r"\bRUN\b",  output))
#        pend = len(re.findall(r"\bPEND\b", output))
#        done = sum(1 for _, _, st in details if st in ("DONE", "EXIT"))
#        return run, pend, done, details
#
#    except subprocess.CalledProcessError:
#        try:
#            fb   = subprocess.check_output("bjobs 2>&1", shell=True, encoding='utf-8')
#            run  = len(re.findall(r"\bRUN\b",  fb))
#            pend = len(re.findall(r"\bPEND\b", fb))
#            return run, pend, 0, [(jid, job_names[jid], "RUN" if run > 0 else "PEND") for jid in all_submitted_ids]
#        except:
#            return 0, len(job_ids), 0, [(jid, job_names[jid], "PEND") for jid in all_submitted_ids]

# ─── kill + confirmed wait ───────────────────────────────────
def kill_and_wait():
    if not job_ids:
        print(grey("  (no active jobs to kill)"))
        return
    ids_str = " ".join(job_ids)
    print(red("  Sending bkill ..."))
    subprocess.call("bkill {}".format(ids_str), shell=True,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(yellow("  Waiting for LSF to confirm all jobs exited:"))
    while True:
        try:
            out  = subprocess.check_output(
                "bjobs -w {} 2>&1".format(ids_str), shell=True, encoding='utf-8')
            live = re.findall(r"\b(RUN|PEND|UNKWN|PROV|USUSP|PSUSP|SSUSP)\b", out)
            still = len(live)
        except subprocess.CalledProcessError:
            still = 0
        sys.stdout.write("\r\033[2K    [{}]  {} job(s) still active ...".format(
            time.strftime("%H:%M:%S"), still))
        sys.stdout.flush()
        if still == 0:
            break
        time.sleep(1)
    sys.stdout.write("\r\033[2K")
    print(bold_green("  All jobs confirmed exited."))

# ─── final log ───────────────────────────────────────────────
def save_log():
    try:
        _, _, _, details = query_jobs()
        raw = detail_payload(details, active_only=False)
        clean = [re.sub(r'\033\[[0-9;]*m', '', l.lstrip("\r")) for l in raw]
        with open("status.log", "w", encoding="utf-8") as f:
            f.write("\n".join(clean) + "\n")
    except: pass

# ─── dry-run ─────────────────────────────────────────────────
def dry_run_preview():
    nw = max(len(n) for n, _ in TASKS)
    lines  = [bold("Name".ljust(nw)) + "  Command"]
    lines += ["{} {}".format(n.ljust(nw), grey("─  ") + c) for n, c in TASKS]
    lines += [""]
    lines += [grey("Total: {} job(s) would be submitted".format(len(TASKS)))]
    box_print(lines, title="DRY-RUN  ─  no jobs will be submitted")

# ─── main ────────────────────────────────────────────────────
def main(TASKS):
    global exit_flag, job_ids, all_submitted_ids, start_time, start_label

    parser = argparse.ArgumentParser()
    parser.add_argument('-d', '--dry-run', action='store_true')
    if parser.parse_args().dry_run:
        dry_run_preview()
        return

    # ── submission ──
    results = []
    for name, cmd in TASKS:
        try:
            out = subprocess.check_output(
                "bsub -J '{}' {}".format(name, cmd), shell=True, encoding='utf-8')
            jid = re.search(r"Job <(\d+)>", out).group(1)
            job_ids.append(jid); all_submitted_ids.append(jid); job_names[jid] = name
            results.append((True, jid, name, ""))
        except Exception as e:
            results.append((False, "", name, str(e)))

    jw = max((len(r[1]) for r in results if r[0]), default=6)
    lines = []
    for ok, jid, name, err in results:
        if ok:
            lines.append("{}  {}  {}".format(green("✔"), grey(jid.ljust(jw)), name))
        else:
            lines.append("{}  {}  {}".format(red("✘"), name, grey(err)))
    box_print(lines, title="Submitting tasks to LSF")
    print()

    if not job_ids: return

    start_time  = time.time()
    start_label = "Started: " + time.strftime("%Y-%m-%d %H:%M")

    sys.stdout.write("\033[?25l"); sys.stdout.flush()
    threading.Thread(target=keyboard_listener, daemon=True).start()

    try:
        while job_ids and not exit_flag:
            if mode != "paused":
                trigger_refresh()
            time.sleep(1)
    except KeyboardInterrupt:
        exit_flag = True
    finally:
        save_log()
        sys.stdout.write("\033[?25h\n"); sys.stdout.flush()

        if exit_flag:
            print(cyan("─" * 50))
            print(red("  Interrupted") + grey("  ─  cleaning up ..."))
            kill_and_wait()
            print(grey("  Status log → status.log"))
            print(cyan("─" * 50))
        else:
            print('\r',cyan("═" * 50))
            print('\r',bold_green("  ✔  All jobs completed successfully"))
            print('\r',grey("  {}   total {}".format(start_label, elapsed_str())))
            print('\r',grey("  Status log → status.log"))
            print('\r',cyan("═" * 50))
            print('\r')

if __name__ == "__main__":
    main(TASKS)

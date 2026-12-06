"""#76: the data-moat backup failed silently for two months.

check_backup_age.py is tested behaviourally everywhere. The .ps1 files are run
for real under Windows PowerShell when it is present (skipped in Linux CI), with
the scheduler / WMI cmdlets replaced by caller-defined functions (a function
shadows a cmdlet of the same name). Where a script needs a seam for the test
(admin check, disk lookup) the test patches a copy, never the original.
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import check_backup_age as cba  # noqa: E402

DAY = 86400
PS = shutil.which("powershell.exe") if sys.platform == "win32" else None
needs_ps = pytest.mark.skipif(not PS, reason="Windows PowerShell not available")


def _zip(d, name, age_days, now, members=None):
    p = d / name
    with zipfile.ZipFile(p, "w") as z:
        for m in (cba.REQUIRED_FILES + ("knowledge/a.md",)) if members is None else members:
            z.writestr(m, "x")
    os.utime(p, (now - age_days * DAY, now - age_days * DAY))
    return p


# --- check_backup_age.py --------------------------------------------------

def test_missing_dir_and_empty_dir_fail(tmp_path):
    assert cba.check(tmp_path / "nope", 8)[0] is False
    assert cba.check(tmp_path, 8)[0] is False


def test_fresh_passes_stale_fails(tmp_path):
    now = time.time()
    _zip(tmp_path, "data-moat-2026-09-27.zip", 70, now)
    ok, msg = cba.check(tmp_path, 8, now)
    assert not ok and "data-moat-2026-09-27.zip" in msg
    _zip(tmp_path, "data-moat-2026-12-01.zip", 5, now)
    assert cba.check(tmp_path, 8, now)[0] is True


def test_newest_by_mtime_and_ignores_other_files(tmp_path):
    now = time.time()
    _zip(tmp_path, "data-moat-2026-12-01.zip", 20, now)
    _zip(tmp_path, "data-moat-2026-11-01.zip", 1, now)  # name older, file newer
    _zip(tmp_path, "unrelated.zip", 0, now)
    _zip(tmp_path, ".partial-abc.zip", 0, now, members=[])  # writer's staging file
    ok, msg = cba.check(tmp_path, 8, now)
    assert ok and "2026-11-01" in msg


def test_directory_named_like_an_archive_is_not_a_backup(tmp_path):
    (tmp_path / "data-moat-placeholder.zip").mkdir()
    assert cba.check(tmp_path, 8)[0] is False


def test_invalid_or_incomplete_newest_archive_fails(tmp_path):
    now = time.time()
    _zip(tmp_path, "data-moat-2026-11-30.zip", 6, now)
    bad = tmp_path / "data-moat-2026-12-05.zip"
    bad.write_bytes(b"not a zip")
    ok, msg = cba.check(tmp_path, 8, now)
    assert not ok and "not a readable zip" in msg
    bad.unlink()
    _zip(tmp_path, "data-moat-2026-12-05.zip", 1, now,
         members=[m for m in cba.REQUIRED_FILES if m != "MEMORY.md"] + ["knowledge/a.md"])
    ok, msg = cba.check(tmp_path, 8, now)
    assert not ok and "MEMORY.md" in msg
    _zip(tmp_path, "data-moat-2026-12-06.zip", 0, now, members=list(cba.REQUIRED_FILES))
    ok, msg = cba.check(tmp_path, 8, now)
    assert not ok and "knowledge/" in msg


def test_backslash_member_names_are_accepted(tmp_path):
    # Windows PowerShell 5.1 Compress-Archive writes knowledge\a.md
    p = _zip(tmp_path, "data-moat-x.zip", 0, time.time(),
             members=list(cba.REQUIRED_FILES) + ["knowledge\\a.md"])
    assert cba.verify_archive(p)[0] is True


def test_verify_expect_requires_every_source_file(tmp_path):
    src = tmp_path / "knowledge"
    (src / "sub").mkdir(parents=True)
    (src / "a.md").write_text("a")
    (src / "sub" / "private.md").write_text("p")
    p = _zip(tmp_path, "data-moat-x.zip", 0, time.time())  # holds knowledge/a.md only
    ok, msg = cba.verify_archive(p, [("knowledge", src)])
    assert not ok and "knowledge/sub/private.md" in msg
    assert cba.main(["--verify", str(p), "--expect", f"knowledge={src}"]) == 1
    with zipfile.ZipFile(p, "a") as z:
        z.writestr("knowledge\\sub\\private.md", "p")
    assert cba.verify_archive(p, [("knowledge", src)])[0] is True


def test_verify_expect_fails_closed_on_bad_source(tmp_path, monkeypatch):
    p = _zip(tmp_path, "data-moat-x.zip", 0, time.time())  # baseline-complete
    a_file = tmp_path / "raw"
    a_file.write_text("not a dir")
    for src in (tmp_path / "missing", a_file):
        ok, msg = cba.verify_archive(p, [("mtg-data-raw", src)])
        assert not ok and "not a directory" in msg
        assert cba.main(["--verify", str(p), "--expect", f"mtg-data-raw={src}"]) == 1

    # an enumeration error in a nested dir must fail, not shrink the file list
    src = tmp_path / "knowledge"
    (src / "sub").mkdir(parents=True)
    (src / "a.md").write_text("a")
    real = os.scandir

    def scandir(path="."):
        if os.fspath(path).endswith("sub"):
            raise PermissionError(13, "denied", os.fspath(path))
        return real(path)
    monkeypatch.setattr(os, "scandir", scandir)
    ok, msg = cba.verify_archive(p, [("knowledge", src)])
    assert not ok and "cannot enumerate" in msg


def test_main_exit_codes_verify_and_empty_env(tmp_path, capsys, monkeypatch):
    assert cba.main(["--dest", str(tmp_path), "--json"]) == 1
    assert '"ok": false' in capsys.readouterr().out
    p = _zip(tmp_path, "data-moat-x.zip", 0, time.time())
    assert cba.main(["--dest", str(tmp_path)]) == 0
    assert cba.main(["--verify", str(p)]) == 0
    assert cba.main(["--verify", str(tmp_path / "missing.zip")]) == 1
    monkeypatch.setenv("ZUXAS_BACKUP_DEST", "")
    cba.main(["--json"])
    assert cba.DEFAULT_DEST.replace("\\", "\\\\") in capsys.readouterr().out


# --- PowerShell helpers ---------------------------------------------------

def _ps(command, env, cwd):
    full = {**os.environ, **env}
    r = subprocess.run([PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-Command", command], capture_output=True, text=True,
                       env=full, cwd=cwd, timeout=180)
    return r.returncode, r.stdout + r.stderr


def _copy_scripts(tmp, name, patch=None):
    d = tmp / "scripts"
    d.mkdir(exist_ok=True)
    for f in ("_roots.ps1", "check_backup_age.py"):
        shutil.copy(SCRIPTS / f, d / f)
    text = (SCRIPTS / name).read_text(encoding="utf-8")
    if patch:
        old, new = patch
        assert old in text, f"seam {old!r} moved in {name}"
        text = text.replace(old, new)
    (d / name).write_text(text, encoding="utf-8")
    return d / name


# --- backup-data-moat.ps1 -------------------------------------------------

# Everything in a scratch test lives on one drive; pretend the dest is elsewhere.
DISK_SEAM = ("function Test-SameDisk([string]$A, [string]$B) {",
             "function Test-SameDisk([string]$A, [string]$B) { return $false")


def _moat_inputs(tmp):
    # '#' in the data dir: a naive 'file:'+path URI treats it as a fragment and
    # opens the truncated path tmp/"data" instead -- that decoy holds 999.
    data, harness, project = tmp / "data#primary", tmp / "harness", tmp / "project"
    for d in (data / "raw", harness / "knowledge", project / "Team Resolve", tmp / "temp"):
        d.mkdir(parents=True)
    for path, x in ((data / "mtg_meta.db", 1), (data / "mtg_archive.db", 2), (tmp / "data", 999)):
        c = sqlite3.connect(path)
        c.execute("create table t(x)")
        c.execute("insert into t values (?)", (x,))
        c.commit()
        c.close()
    (data / "raw" / "mtgo.log").write_text("log")
    (harness / "MEMORY.md").write_text("memory")
    (harness / "IMPERFECTIONS.md").write_text("imperfections")
    (harness / "knowledge" / "k.md").write_text("knowledge v1")
    hidden = harness / "knowledge" / "private.md"
    hidden.write_text("private")
    subprocess.run(["attrib", "+H", str(hidden)], check=True)  # Compress-Archive dropped these
    (data / "raw" / ".hidden-capture.log").write_text("cap")
    subprocess.run(["attrib", "+H", str(data / "raw" / ".hidden-capture.log")], check=True)
    team = project / "Team Resolve"
    git = ["git", "-C", str(team), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run(git[:3] + ["init", "-q"], check=True)
    (team / "f.txt").write_text("f")
    subprocess.run(git + ["add", "f.txt"], check=True)
    subprocess.run(git + ["commit", "-qm", "init"], check=True)
    env = {"HARNESS_ROOT": str(harness), "ZUXAS_PROJECT_ROOT": str(project),
           "TEMP": str(tmp / "temp"), "TMP": str(tmp / "temp"),
           "GIT_CEILING_DIRECTORIES": str(tmp), "ZUXAS_BACKUP_DEST": ""}
    return data, harness, team, env


@needs_ps
def test_backup_publishes_verified_archive_and_failed_retries_keep_it(tmp_path):
    data, harness, team, env = _moat_inputs(tmp_path)
    script = _copy_scripts(tmp_path, "backup-data-moat.ps1", DISK_SEAM)
    dest = tmp_path / "dest"
    run = f"& '{script}' -Dest '{dest}' -DataDir '{data}'"

    code, out = _ps(run, env, tmp_path)
    assert code == 0, out
    (today,) = dest.glob("data-moat-*.zip")
    assert cba.verify_archive(today)[0], out
    good = today.read_bytes()
    with zipfile.ZipFile(today) as z:  # restorable: the bundle is a real clone
        names = {n.replace("\\", "/"): n for n in z.namelist()}
        assert z.read(names["knowledge/private.md"]) == b"private", "hidden file dropped"
        assert z.read(names["mtg-data-raw/.hidden-capture.log"]) == b"cap"
        z.extract("team-resolve.bundle", tmp_path / "restore")
        for db, want in (("mtg_meta.db", 1), ("mtg_archive.db", 2)):
            z.extract(names[db], tmp_path / "restore")
            c = sqlite3.connect(tmp_path / "restore" / names[db])
            assert c.execute("select x from t").fetchall() == [(want,)], f"{db} restored wrong source"
            c.close()
    subprocess.run(["git", "clone", "-q", str(tmp_path / "restore" / "team-resolve.bundle"),
                    str(tmp_path / "restore" / "clone")], check=True)
    assert (tmp_path / "restore" / "clone" / "f.txt").read_text() == "f"

    for i in range(1, 5):  # older archives: a failed run must not rotate them out
        (dest / f"data-moat-2026-01-0{i}.zip").write_bytes(b"old")

    def assert_untouched():
        assert today.read_bytes() == good
        assert len(list(dest.glob("data-moat-*.zip"))) == 5
        assert not list(dest.glob(".partial-*")), "staging archive left behind"
        assert not list((tmp_path / "temp").iterdir()), "staging dir left behind"

    # same-day retry, required input missing: refused before writing
    (harness / "MEMORY.md").rename(harness / "MEMORY.bak")
    code, out = _ps(run, env, tmp_path)
    assert code != 0 and "MEMORY.md" in out
    assert_untouched()
    (harness / "MEMORY.bak").rename(harness / "MEMORY.md")

    # same-day retry failing mid-run (git bundle), after staging was written
    for p in (team / ".git").rglob("*"):
        os.chmod(p, 0o700)  # git marks objects read-only on Windows
    shutil.rmtree(team / ".git")
    code, out = _ps(run, env, tmp_path)
    assert code != 0 and "git bundle" in out
    assert_untouched()

    # same-day retry with raw/ replaced by a regular file: invalid, not "optional"
    (data / "raw").rename(data / "raw.bak")
    (data / "raw").write_text("not a dir")
    code, out = _ps(run, env, tmp_path)
    assert code != 0 and "not a directory" in out
    assert_untouched()
    (data / "raw").unlink()
    (data / "raw.bak").rename(data / "raw")

    # a good same-day retry replaces today's archive, then rotation keeps 4
    git = ["git", "-C", str(team), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run(git[:3] + ["init", "-q"], check=True)
    subprocess.run(git + ["add", "f.txt"], check=True)
    subprocess.run(git + ["commit", "-qm", "again"], check=True)
    (harness / "knowledge" / "k.md").write_text("knowledge v2")
    code, out = _ps(run, env, tmp_path)
    assert code == 0, out
    kept = sorted(p.name for p in dest.glob("data-moat-*.zip"))
    assert len(kept) == 4 and today.name in kept and "data-moat-2026-01-01.zip" not in kept
    with zipfile.ZipFile(today) as z:
        names = {n.replace("\\", "/"): n for n in z.namelist()}
        assert z.read(names["knowledge/k.md"]) == b"knowledge v2"


WMI_SAME = ("function Get-CimInstance { [CmdletBinding()] param($Query, $OperationTimeoutSec) "
            "[pscustomobject]@{ DiskIndex = 1 } }; ")
WMI_SPLIT = ("function Get-CimInstance { [CmdletBinding()] param($Query, $OperationTimeoutSec) "
             "if ($Query -match \"DeviceID='([A-Z]):'\") { [pscustomobject]@{ DiskIndex = [int][char]$Matches[1] } } }; ")
WMI_DOWN = ("function Get-CimInstance { [CmdletBinding()] param($Query, $OperationTimeoutSec) "
            "throw 'WMI down' }; ")


def _other_drive(tmp):
    here = str(tmp)[0].upper()
    for letter in "DEFGHIJKLMNOPQRSTUVWXYZC":
        if letter != here and os.path.isdir(f"{letter}:\\"):
            return letter
    pytest.skip("needs a second drive letter")


@needs_ps
@pytest.mark.parametrize("mock,expect", [(WMI_SAME, "same disk"),
                                         (WMI_DOWN, "cannot establish the physical disk")])
def test_backup_refuses_same_physical_disk_or_unknown_disk(tmp_path, mock, expect):
    # Dest on another drive letter; the mocked WMI decides whether it shares a disk.
    # Both cases throw before anything is created.
    dest = f"{_other_drive(tmp_path)}:\\zuxas-moat-test-{os.getpid()}"
    env = {"HARNESS_ROOT": str(tmp_path), "ZUXAS_PROJECT_ROOT": str(tmp_path), "ZUXAS_BACKUP_DEST": ""}
    code, out = _ps(mock + f"& '{SCRIPTS / 'backup-data-moat.ps1'}' -Dest '{dest}' -DataDir '{tmp_path}'",
                    env, tmp_path)
    assert code != 0 and expect in out, out
    assert not os.path.exists(dest)


@needs_ps
def test_backup_refuses_overlapping_disk_sets(tmp_path):
    # Dest volume spans disks 1 and 2; the sources sit on disk 2. Shared disk = refuse.
    letter = _other_drive(tmp_path)
    dest = f"{letter}:\\zuxas-moat-test-{os.getpid()}"
    mock = ("function Get-CimInstance { [CmdletBinding()] param($Query, $OperationTimeoutSec) "
            f"if ($Query -match \"DeviceID='{letter}:'\") {{ [pscustomobject]@{{ DiskIndex = 1 }}; "
            "[pscustomobject]@{ DiskIndex = 2 } } else { [pscustomobject]@{ DiskIndex = 2 } } }; ")
    env = {"HARNESS_ROOT": str(tmp_path), "ZUXAS_PROJECT_ROOT": str(tmp_path), "ZUXAS_BACKUP_DEST": ""}
    code, out = _ps(mock + f"& '{SCRIPTS / 'backup-data-moat.ps1'}' -Dest '{dest}' -DataDir '{tmp_path}'",
                    env, tmp_path)
    assert code != 0 and "same disk" in out and "missing" not in out, out
    assert not os.path.exists(dest)


@needs_ps
def test_backup_refuses_same_drive_without_asking_wmi(tmp_path):
    code, out = _ps(WMI_DOWN + f"& '{SCRIPTS / 'backup-data-moat.ps1'}' -Dest '{tmp_path / 'moat'}' "
                    f"-DataDir '{tmp_path / 'data'}'", {"HARNESS_ROOT": str(tmp_path)}, tmp_path)
    assert code != 0 and "same disk" in out, out
    assert not (tmp_path / "moat").exists()


@needs_ps
def test_backup_guard_passes_a_different_physical_disk(tmp_path):
    # Guard passes, so the next check (required inputs, all absent here) is what throws.
    dest = f"{_other_drive(tmp_path)}:\\zuxas-moat-test-{os.getpid()}"
    env = {"HARNESS_ROOT": str(tmp_path), "ZUXAS_PROJECT_ROOT": str(tmp_path), "ZUXAS_BACKUP_DEST": ""}
    code, out = _ps(WMI_SPLIT + f"& '{SCRIPTS / 'backup-data-moat.ps1'}' -Dest '{dest}' -DataDir '{tmp_path}'",
                    env, tmp_path)
    assert code != 0 and "missing" in out and "same disk" not in out, out
    assert not os.path.exists(dest)


# --- always-run source guards (CI has no PowerShell) -----------------------

def _code(name):
    raw = (SCRIPTS / name).read_text(encoding="utf-8")
    return "\n".join(l.split("#", 1)[0] for l in raw.splitlines())


def test_backup_script_guards_present():
    code = _code("backup-data-moat.ps1")
    assert "E:\\backups" not in code, "default Dest must not be the data disk"
    assert "Test-SameDisk" in code and "Get-CimInstance" in code
    assert 'check_backup_age.py" --verify' in code, "archive verified before publish"
    assert code.index("--verify") < code.index("Move-Item $partial $zip")
    body = code.split("try {", 1)[1].split("} finally", 1)[0]
    assert "SilentlyContinue" not in body, "no input may be skipped silently"


def test_backup_task_registered_with_quoted_path_and_fails_loudly():
    code = _code("register-harness-tasks.ps1")
    assert '"Zuxas-DataMoat-Backup"' in code
    # the path is wrapped in escaped quotes with no stray space/backslash (#76)
    assert '-File `"$HarnessRoot\\scripts\\backup-data-moat.ps1`"' in code
    loop = code[code.index("$okCount = 0"):]
    assert "Unregister-ScheduledTask" not in loop, "no pre-delete before re-register"
    assert "-Force -ErrorAction Stop" in loop and "exit 1" in loop


# --- register-harness-tasks.ps1 -------------------------------------------

ADMIN_SEAM = ("$isAdmin = ([Security.Principal.WindowsPrincipal]", "$isAdmin = $true; $null = ([Security.Principal.WindowsPrincipal]")


def _sched_mocks(log, register_body, get_body="[pscustomobject]@{ TaskName = $TaskName }"):
    return (
        f"function Get-ScheduledTask {{ [CmdletBinding()] param($TaskName) {get_body} }}; "
        f"function Unregister-ScheduledTask {{ [CmdletBinding()] param($TaskName, $Confirm) Add-Content '{log}' \"unregister $TaskName\" }}; "
        "function New-ScheduledTaskAction { [CmdletBinding()] param($Execute, $Argument, $WorkingDirectory) [pscustomobject]@{ Arg = $Argument } }; "
        "function New-ScheduledTaskTrigger { [CmdletBinding()] param([switch]$Daily, [switch]$Weekly, $DaysOfWeek, $At, [switch]$AtLogOn, $User) 'trigger' }; "
        "function New-ScheduledTaskSettingsSet { [CmdletBinding()] param([switch]$AllowStartIfOnBatteries, [switch]$DontStopIfGoingOnBatteries, [switch]$StartWhenAvailable, [switch]$WakeToRun) 'settings' }; "
        "function Register-ScheduledTask { [CmdletBinding()] param($TaskName, $Action, $Trigger, $Settings, $Description, [switch]$Force) "
        f"Add-Content '{log}' \"register $TaskName $($Action.Arg)\"; {register_body} }}; "
    )


@needs_ps
def test_failed_registration_exits_nonzero_and_keeps_old_task(tmp_path):
    script = _copy_scripts(tmp_path, "register-harness-tasks.ps1", ADMIN_SEAM)
    log = tmp_path / "calls.log"
    # Write-Error is non-terminating unless the caller passes -ErrorAction Stop.
    code, out = _ps(_sched_mocks(log, "Write-Error 'scheduler said no'") +
                    f"& '{script}' -Only Zuxas-DataMoat-Backup", {}, tmp_path)
    assert code == 1, out
    assert "[FAIL] Zuxas-DataMoat-Backup" in out and "[OK]" not in out and "LIVE" not in out
    assert "unregister" not in log.read_text(), "old task must not be deleted before replacement"


@needs_ps
def test_only_registers_selected_task_and_reports_scope(tmp_path):
    script = _copy_scripts(tmp_path, "register-harness-tasks.ps1", ADMIN_SEAM)
    log = tmp_path / "calls.log"
    code, out = _ps(_sched_mocks(log, "") + f"& '{script}' -Only Zuxas-DataMoat-Backup", {}, tmp_path)
    assert code == 0, out
    assert "Zuxas-DataMoat-Backup" in out and "LIVE" not in out
    calls = log.read_text().splitlines()
    assert len(calls) == 1 and calls[0].startswith("register Zuxas-DataMoat-Backup")
    assert f'-File "{tmp_path}\\scripts\\backup-data-moat.ps1"' in calls[0]


@needs_ps
@pytest.mark.parametrize("get_body,code_want,line", [
    ("Write-Error -Category ObjectNotFound 'No MSFT_ScheduledTask objects found'", 0, "[SKIP]"),
    ("Write-Error -Category PermissionDenied 'Access is denied'", 1, "[FAIL]"),
])
def test_remove_absent_is_idempotent_but_lookup_failure_fails(tmp_path, get_body, code_want, line):
    script = _copy_scripts(tmp_path, "register-harness-tasks.ps1", ADMIN_SEAM)
    log = tmp_path / "calls.log"
    code, out = _ps(_sched_mocks(log, "", get_body) +
                    f"& '{script}' -Remove -Only Zuxas-DataMoat-Backup", {}, tmp_path)
    assert code == code_want, out
    assert f"{line} Zuxas-DataMoat-Backup" in out
    assert ("Removed selected" in out) == (code_want == 0)
    assert not log.exists(), "nothing unregistered"


@needs_ps
def test_unknown_only_name_exits_before_admin_check(tmp_path):
    code, out = _ps(f"& '{SCRIPTS / 'register-harness-tasks.ps1'}' -Only Nope", {}, tmp_path)
    assert code == 1 and "unknown task" in out


def test_drift_detect_runs_backup_check():
    code = (SCRIPTS / "drift-detect.ps1").read_text(encoding="utf-8")
    assert "check_backup_age.py" in code and "Check-BackupAge" in code

"""Running a shop on this computer: scripts/start.sh <shop> uses its own folder and port and never Prego's."""
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sandbox(tmp_path, *shops):
    """A copy of the helper scripts plus a shops/<name>.json for each shop given (and Prego)."""
    (tmp_path / "scripts").mkdir()
    (tmp_path / "shops").mkdir()
    shutil.copy(os.path.join(ROOT, "scripts", "shop-local.sh"), tmp_path / "scripts")
    for name in ("pregocafe",) + shops:
        (tmp_path / "shops" / f"{name}.json").write_text("{}")
    return tmp_path


def local(root, shop="", env=None):
    script = f'cd "{root}"; . scripts/shop-local.sh; local_shop "{shop}" || exit 1; echo "$SHOP|$SHOP_DATA|$PORT|$PIDFILE|$LOG"'
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=env)
    return r, (r.stdout.strip().split("|") if r.returncode == 0 else None)


def test_no_shop_name_means_prego_exactly_as_before(tmp_path):
    r, v = local(sandbox(tmp_path))
    assert v == ["pregocafe", "data", "8006", "data/app.pid", "data/app.log"]


def test_another_shop_gets_its_own_folder_and_port(tmp_path):
    r, v = local(sandbox(tmp_path, "coffeeco"), "coffeeco")
    assert v[0:2] == ["coffeeco", "data/coffeeco"] and v[3:] == ["data/coffeeco/app.pid", "data/coffeeco/app.log"]
    assert 8100 <= int(v[2]) <= 8199
    assert local(tmp_path, "coffeeco")[1] == v                  # the same every time


def test_a_port_in_the_shell_still_wins(tmp_path):
    r, v = local(sandbox(tmp_path, "coffeeco"), "coffeeco", env=dict(os.environ, PORT="9000"))
    assert v[2] == "9000"


def test_two_shops_do_not_share_a_folder_or_pid_file(tmp_path):
    sandbox(tmp_path, "coffeeco", "beanbar")
    a, b = local(tmp_path, "coffeeco")[1], local(tmp_path, "beanbar")[1]
    prego = local(tmp_path)[1]
    assert len({a[1], b[1], prego[1]}) == 3 and len({a[3], b[3], prego[3]}) == 3


def test_a_bad_or_unknown_shop_is_refused(tmp_path):
    sandbox(tmp_path, "coffeeco")
    for bad in ("../etc", "Coffee Co", "nosuchshop", "-x"):
        r, v = local(tmp_path, bad)
        assert r.returncode != 0, bad


def test_start_and_stop_refuse_an_unknown_shop_without_starting_anything():
    for script in ("start.sh", "stop.sh"):
        r = subprocess.run(["bash", os.path.join(ROOT, "scripts", script), "nosuchshop"], capture_output=True, text=True)
        assert r.returncode != 0 and "not a shop" in r.stderr, script


def test_the_local_scripts_are_valid_bash():
    for name in ("start.sh", "stop.sh", "create-admin.sh", "make_admin.sh", "shop-local.sh"):
        assert subprocess.run(["bash", "-n", os.path.join(ROOT, "scripts", name)]).returncode == 0, name


def test_the_data_folder_warning_accepts_a_shops_own_folder():
    text = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    assert 'os.path.join(BASE_DIR, "data", SHOP)' in text

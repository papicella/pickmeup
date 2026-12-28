"""The deploy scripts never run without a shop, take every Google Cloud name from shops/<shop>.deploy.env,
ignore stray settings in your shell, and refuse a shop whose names clash with another shop in the same project."""
import glob
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = ["deploy.sh", "backup-db.sh", "trim-generations.sh", "check-db.sh", "reminder-job.sh"]
KEYS = "PROJECT_ID REGION SCHED_REGION SERVICE BUCKET SA_NAME KEY_SECRET ADMIN_SECRET REMINDER_SECRET".split()


def run(cmd, cwd=ROOT, env=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)


def load(shop, root=ROOT, env=None):
    """Source shop-env.sh from `root` and print every setting it ends up with."""
    script = f'. "{root}/deploy/shop-env.sh"; load_shop_env "{shop}" || exit 1; ' + \
             "".join(f'echo "{k}=${k}"; ' for k in KEYS) + 'echo "SHOP=$SHOP"'
    r = run(["bash", "-c", script], env=env)
    return r, dict(l.split("=", 1) for l in r.stdout.splitlines() if "=" in l)


def sandbox(tmp_path, extra_env=None, drop=None):
    """A copy of just the loader and Prego's files, so a test can add or break shop files freely."""
    (tmp_path / "deploy").mkdir()
    (tmp_path / "shops").mkdir()
    shutil.copy(os.path.join(ROOT, "deploy", "shop-env.sh"), tmp_path / "deploy")
    shutil.copy(os.path.join(ROOT, "shops", "pregocafe.json"), tmp_path / "shops")
    shutil.copy(os.path.join(ROOT, "shops", "pregocafe.deploy.env"), tmp_path / "shops")
    return tmp_path


def new_shop(tmp_path, name="coffeeco", **over):
    """Write shops/<name>.json and a valid .deploy.env for it, with any key overridden by `over`."""
    vals = {"PROJECT_ID": "my-project-for-pas", "REGION": "australia-southeast2", "SCHED_REGION": "australia-southeast1",
            "SERVICE": f"{name}-cafe", "BUCKET": f"my-project-for-pas-{name}-data", "SA_NAME": f"{name}-cafe-run",
            "KEY_SECRET": f"{name}-secret-key", "ADMIN_SECRET": f"{name}-admin-password",
            "REMINDER_SECRET": f"{name}-reminder-token"}
    vals.update(over)
    (tmp_path / "shops" / f"{name}.json").write_text("{}")
    (tmp_path / "shops" / f"{name}.deploy.env").write_text("".join(f"{k}={v}\n" for k, v in vals.items() if v is not None))
    return name


def test_pregocafe_keeps_the_exact_names_the_live_site_uses():
    r, v = load("pregocafe")
    assert r.returncode == 0, r.stderr
    assert v == {"PROJECT_ID": "my-project-for-pas", "REGION": "australia-southeast2", "SCHED_REGION": "australia-southeast1",
                 "SERVICE": "prego-cafe", "BUCKET": "my-project-for-pas-prego-data", "SA_NAME": "prego-cafe-run",
                 "KEY_SECRET": "prego-secret-key", "ADMIN_SECRET": "prego-admin-password",
                 "REMINDER_SECRET": "prego-reminder-token", "SHOP": "pregocafe"}


def test_every_deploy_script_refuses_to_run_without_a_shop():
    for name in SCRIPTS + ["undeploy.sh"]:
        r = run(["bash", os.path.join(ROOT, "deploy", name)])
        assert r.returncode != 0, name
        assert "Say which shop" in r.stderr or "LOCKED" in r.stdout, name        # undeploy.sh has its own lock too


def test_every_deploy_script_refuses_an_unknown_shop():
    for name in SCRIPTS:
        r = run(["bash", os.path.join(ROOT, "deploy", name), "no-such-shop"])
        assert r.returncode != 0 and "not a shop" in r.stderr, name


def test_stray_settings_in_the_shell_are_ignored():
    env = dict(os.environ, PROJECT_ID="some-other-project", SERVICE="some-other-service", BUCKET="elsewhere")
    r, v = load("pregocafe", env=env)
    assert r.returncode == 0
    assert (v["PROJECT_ID"], v["SERVICE"], v["BUCKET"]) == ("my-project-for-pas", "prego-cafe", "my-project-for-pas-prego-data")


def test_a_shop_with_a_missing_name_is_refused(tmp_path):
    sandbox(tmp_path)
    new_shop(tmp_path, ADMIN_SECRET=None)
    r, _ = load("coffeeco", root=str(tmp_path))
    assert r.returncode != 0 and "does not set ADMIN_SECRET" in r.stderr


def test_a_shop_without_a_deploy_env_is_refused(tmp_path):
    sandbox(tmp_path)
    (tmp_path / "shops" / "coffeeco.json").write_text("{}")
    r, _ = load("coffeeco", root=str(tmp_path))
    assert r.returncode != 0 and "deploy.env" in r.stderr


def test_a_good_second_shop_loads(tmp_path):
    sandbox(tmp_path)
    new_shop(tmp_path)
    r, v = load("coffeeco", root=str(tmp_path))
    assert r.returncode == 0, r.stderr
    assert v["SERVICE"] == "coffeeco-cafe" and v["SHOP"] == "coffeeco"


def test_a_copied_file_that_reuses_prego_names_is_refused(tmp_path):
    """The mistake this guards: copy pregocafe.deploy.env, forget to change a name, deploy over Prego."""
    sandbox(tmp_path)
    for key, prego_value in [("SERVICE", "prego-cafe"), ("BUCKET", "my-project-for-pas-prego-data"),
                             ("SA_NAME", "prego-cafe-run"), ("KEY_SECRET", "prego-secret-key"),
                             ("ADMIN_SECRET", "prego-admin-password"), ("REMINDER_SECRET", "prego-reminder-token")]:
        new_shop(tmp_path, **{key: prego_value})
        r, _ = load("coffeeco", root=str(tmp_path))
        assert r.returncode != 0 and "also used by pregocafe" in r.stderr, key


def test_the_same_name_in_a_different_project_is_allowed(tmp_path):
    sandbox(tmp_path)
    new_shop(tmp_path, PROJECT_ID="another-project", SERVICE="prego-cafe")
    r, _ = load("coffeeco", root=str(tmp_path))
    assert r.returncode == 0, r.stderr


def test_a_bad_service_account_name_is_refused_before_anything_runs(tmp_path):
    sandbox(tmp_path)
    new_shop(tmp_path, SA_NAME="x")
    r, _ = load("coffeeco", root=str(tmp_path))
    assert r.returncode != 0 and "SA_NAME" in r.stderr


def test_no_deploy_script_has_prego_names_written_into_it():
    """The names live only in shops/pregocafe.deploy.env, so no script can quietly fall back to Prego."""
    for path in glob.glob(os.path.join(ROOT, "deploy", "*.sh")):
        text = open(path, encoding="utf-8").read()
        for needle in ("my-project-for-pas", "prego-cafe-run", "prego-secret-key", "prego-data", ":-prego-cafe"):
            assert needle not in text, f"{os.path.basename(path)} still contains {needle}"


def test_the_example_file_lists_every_setting():
    text = open(os.path.join(ROOT, "shops", "new-shop.deploy.env.example"), encoding="utf-8").read()
    for k in KEYS:
        assert f"\n{k}=" in text, k


def test_all_deploy_scripts_are_valid_bash():
    for path in glob.glob(os.path.join(ROOT, "deploy", "*.sh")):
        assert subprocess.run(["bash", "-n", path]).returncode == 0, path


def test_a_name_missing_from_the_file_is_not_filled_in_from_the_shell(tmp_path):
    """A stray `export SERVICE=prego-cafe` must not quietly stand in for a line the file forgot."""
    sandbox(tmp_path)
    new_shop(tmp_path, SERVICE=None)
    r, _ = load("coffeeco", root=str(tmp_path), env=dict(os.environ, SERVICE="prego-cafe"))
    assert r.returncode != 0 and "does not set SERVICE" in r.stderr


def test_undeploy_never_deletes_the_shared_image_repository():
    """Every shop's images live in one repository (cloud-run-source-deploy); deleting it would break the other shops."""
    text = open(os.path.join(ROOT, "deploy", "undeploy.sh"), encoding="utf-8").read()
    assert "repositories delete" not in text
    assert 'packages delete "$SERVICE" --repository=cloud-run-source-deploy' in text      # only this shop's images


def test_local_demo_shops_are_kept_out_of_git_and_out_of_every_deploy_upload():
    """A prospect's demo shop (shops/demo-<name>.*, static/demo-<name>/) is for this computer only: it must never be
    committed to the public repo or uploaded with a deploy."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for name in (".gitignore", ".gcloudignore", ".dockerignore"):
        lines = open(os.path.join(root, name)).read().split()
        assert "shops/demo-*" in lines and "static/demo-*" in lines, name

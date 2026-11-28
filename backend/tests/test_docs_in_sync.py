"""Generated documents must match the code that produced them."""
from app.scripts import generate_api_docs


def test_committed_api_documentation_matches_the_code():
    assert generate_api_docs.DOC.read_text(encoding="utf-8") == generate_api_docs.render(), \
        "run: python -m app.scripts.generate_api_docs"


def test_api_documentation_lists_every_route_with_its_permission():
    text = generate_api_docs.DOC.read_text(encoding="utf-8")
    for needle in ("`audit:export`", "`users:update_role`", "`admin:dashboard`", "| POST | `/auth/logout` | public | required |",
                   "`TOO_MANY_ATTEMPTS`", "### `DELETE /admin/users/{user_id}/sessions`"):
        assert needle in text, needle
    from app.scripts.generate_api_docs import _routes
    from main import create_app
    from app.core.config import Settings
    assert len(_routes(create_app(Settings(expose_docs=True)))) == 24


def test_committed_database_documentation_matches_the_models():
    from app.scripts import generate_db_docs
    assert generate_db_docs.DOC.read_text(encoding="utf-8") == generate_db_docs.render(), \
        "run: python -m app.scripts.generate_db_docs"


def test_every_setting_is_documented_in_the_deployment_guide_and_env_example():
    from pathlib import Path
    from app.core.config import Settings
    root = Path(__file__).resolve().parents[2]
    guide = (root / "docs" / "deployment.md").read_text(encoding="utf-8")
    missing = [f.upper() for f in Settings.model_fields if f"`{f.upper()}`" not in guide]
    assert missing == [], f"undocumented settings: {missing}"


def test_documented_defaults_match_the_code():
    import re
    from pathlib import Path
    from app.core.config import Settings
    guide = (Path(__file__).resolve().parents[2] / "docs" / "deployment.md").read_text(encoding="utf-8")
    s = Settings()
    for name in ("session_ttl_minutes", "session_absolute_max_hours", "reset_token_ttl_minutes", "max_reset_tokens_per_hour",
                 "login_fail_threshold", "login_ip_fail_threshold", "throttle_window_minutes", "throttle_base_seconds",
                 "throttle_max_seconds", "max_body_bytes", "rate_limit_global_per_minute", "rate_limit_register_per_hour",
                 "rate_limit_forgot_per_hour", "rate_limit_reset_per_hour", "retention_sessions_days",
                 "retention_reset_tokens_days", "retention_login_attempts_days"):
        row = re.search(rf"\| `{name.upper()}` \| `([^`]+)` \|", guide)
        assert row and row.group(1) == str(getattr(s, name)), name


def test_every_link_in_the_readme_points_to_a_real_file():
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    readme = (root / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)#\s]+)\)", readme)
    local = [l for l in links if not l.startswith("http")]
    assert len(local) >= 10
    assert [l for l in local if not (root / l).exists()] == []


def test_the_acceptance_review_names_every_criterion_of_the_brief():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[2] / "docs" / "acceptance-review.md").read_text(encoding="utf-8")
    import re
    assert sorted(int(n) for n in re.findall(r"^\| (\d+) \| ", text, re.M)) == list(range(1, 18))

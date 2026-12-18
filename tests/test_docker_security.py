from pathlib import Path


def test_dockerfile_enforces_non_root_user():
    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
    assert "USER quranai" in dockerfile
    assert "useradd" in dockerfile


def test_docker_compose_enforces_sandbox_controls():
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    assert "no-new-privileges:true" in compose
    assert "cap_drop:" in compose
    assert "- ALL" in compose
    assert "noexec,nosuid" in compose


def test_dockerfile_disables_untrusted_proxy_headers():
    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
    assert "--no-proxy-headers" in dockerfile

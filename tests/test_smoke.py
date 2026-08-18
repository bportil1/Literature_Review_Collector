from paper_searcher.web.app import create_app


def test_health_and_provider_shell():
    app = create_app()
    client = app.test_client()

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.get_json()["service"] == "paper_searcher"

    providers = client.get("/api/providers")
    assert providers.status_code == 200
    payload = providers.get_json()
    assert any(p["id"] == "openalex" for p in payload["automated"])
    assert any(p["id"] == "google_scholar" for p in payload["manual"])

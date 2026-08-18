from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from paper_searcher.config import load_config
from paper_searcher.models import SearchRequest
from paper_searcher.providers.crossref import CrossrefProvider
from paper_searcher.providers.ieee import IEEEProvider
from paper_searcher.query_builder import compile_query


BUILDER = {
    "clauses": [
        {
            "text": "interactive machine learning",
            "field": "title",
            "join": "AND",
            "priority": "high",
            "exact": True,
            "exclude": False,
        },
        {
            "text": "visualization",
            "field": "keywords",
            "join": "AND",
            "priority": "medium",
            "exact": False,
            "exclude": False,
        },
        {
            "text": "survey",
            "field": "any",
            "join": "AND",
            "priority": "low",
            "exact": False,
            "exclude": True,
        },
    ]
}


def test_ieee_builder_generates_boolean_query_and_native_fields():
    compiled = compile_query("ieee", BUILDER)
    assert '"interactive machine learning"' in compiled.query
    assert "AND visualization" in compiled.query
    assert "NOT survey" in compiled.query
    assert compiled.provider_parameters["article_title"] == '"interactive machine learning"'
    assert compiled.provider_parameters["index_terms"] == "visualization"
    assert compiled.builder["clauses"][0]["priority"] == "high"


def test_springer_builder_generates_constraints():
    compiled = compile_query("springer", BUILDER)
    assert 'title:"interactive machine learning"' in compiled.query
    assert "keyword:visualization" in compiled.query
    assert "NOT survey" in compiled.query


def test_crossref_builder_generates_provider_parameters():
    compiled = compile_query("crossref", BUILDER)
    assert compiled.provider_parameters["query.title"] == "interactive machine learning"
    assert "visualization" in compiled.query


def test_semantic_scholar_builder_translates_boolean_and_priority():
    compiled = compile_query("semantic_scholar", BUILDER)
    assert '+"interactive machine learning"' in compiled.query
    assert "-survey" in compiled.query
    assert compiled.warnings


def test_openalex_preserves_field_scope_as_warning():
    compiled = compile_query("openalex", BUILDER)
    assert '"interactive machine learning"' in compiled.query
    assert compiled.warnings
    assert compiled.builder["clauses"][1]["field"] == "keywords"


def test_ieee_adapter_merges_builder_fields_but_protects_paging_and_key(monkeypatch, tmp_path: Path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({
        "output_dir": str(tmp_path),
        "provider_api_keys": {"ieee": "secret"},
    }))
    config = load_config(config_path)
    compiled = compile_query("ieee", BUILDER)
    request = SearchRequest(
        provider_id="ieee",
        query=compiled.query,
        max_results=10,
        provider_parameters={
            **compiled.provider_parameters,
            "apikey": "malicious",
            "start_record": "999999",
        },
        query_builder=compiled.builder,
        query_mode="builder",
    )
    params = IEEEProvider()._query_params(request, config, cursor="201")
    assert params["article_title"] == '"interactive machine learning"'
    assert params["apikey"] == "secret"
    assert params["start_record"] == "201"


def test_crossref_adapter_merges_structured_fields(monkeypatch, tmp_path: Path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"output_dir": str(tmp_path)}))
    config = load_config(config_path)
    compiled = compile_query("crossref", BUILDER)
    request = SearchRequest(
        provider_id="crossref",
        query=compiled.query,
        max_results=10,
        provider_parameters=compiled.provider_parameters,
        query_builder=compiled.builder,
        query_mode="builder",
    )
    params = CrossrefProvider()._params(request, config, cursor="*")
    assert params["query.title"] == "interactive machine learning"
    assert params["query.bibliographic"] == compiled.query


def test_search_request_round_trips_builder_state():
    compiled = compile_query("ieee", BUILDER)
    request = SearchRequest.from_mapping({
        "provider_id": "ieee",
        "query": compiled.query,
        "provider_parameters": compiled.provider_parameters,
        "query_builder": compiled.builder,
        "query_mode": "builder",
        "max_results": 100,
    })
    payload = request.to_dict()
    assert payload["query_mode"] == "builder"
    assert payload["provider_parameters"]["article_title"] == '"interactive machine learning"'
    assert payload["query_builder"]["clauses"][0]["text"] == "interactive machine learning"

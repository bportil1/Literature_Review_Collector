from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

VALID_FIELDS = {"any", "title", "abstract", "keywords", "author", "venue"}
VALID_JOINS = {"AND", "OR"}
VALID_PRIORITIES = {"high", "medium", "low"}


@dataclass(slots=True, frozen=True)
class QueryClause:
    text: str
    field: str = "any"
    join: str = "AND"
    exclude: bool = False
    exact: bool = False
    priority: str = "medium"

    @classmethod
    def from_mapping(cls, data: dict[str, Any], index: int) -> "QueryClause":
        text = str(data.get("text", "") or "").strip()
        field_name = str(data.get("field", "any") or "any").strip().lower()
        join = str(data.get("join", "AND") or "AND").strip().upper()
        priority = str(data.get("priority", "medium") or "medium").strip().lower()

        if not text:
            raise ValueError(f"Query clause {index + 1} has no search text.")
        if field_name not in VALID_FIELDS:
            raise ValueError(
                f"Query clause {index + 1} uses unsupported field {field_name!r}."
            )
        if join not in VALID_JOINS:
            raise ValueError(f"Query clause {index + 1} join must be AND or OR.")
        if priority not in VALID_PRIORITIES:
            raise ValueError(
                f"Query clause {index + 1} priority must be high, medium, or low."
            )

        return cls(
            text=text,
            field=field_name,
            join=join,
            exclude=bool(data.get("exclude", False)),
            exact=bool(data.get("exact", False)),
            priority=priority,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True, frozen=True)
class QueryBuilderSpec:
    clauses: tuple[QueryClause, ...]
    schema_version: int = 1

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "QueryBuilderSpec":
        raw_clauses = data.get("clauses")
        if not isinstance(raw_clauses, list) or not raw_clauses:
            raise ValueError("Query builder requires at least one clause.")
        clauses = tuple(
            QueryClause.from_mapping(item, index)
            for index, item in enumerate(raw_clauses)
            if isinstance(item, dict)
        )
        if not clauses:
            raise ValueError("Query builder requires at least one valid clause.")
        return cls(clauses=clauses)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "clauses": [clause.to_dict() for clause in self.clauses],
        }


@dataclass(slots=True, frozen=True)
class CompiledQuery:
    provider_id: str
    query: str
    provider_parameters: dict[str, str] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    builder: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "query": self.query,
            "provider_parameters": dict(self.provider_parameters),
            "warnings": list(self.warnings),
            "builder": self.builder,
        }


def _quote(text: str, exact: bool) -> str:
    clean = " ".join(str(text).split()).replace('"', '\\"')
    return f'"{clean}"' if exact or " " in clean else clean


def _generic_expression(
    spec: QueryBuilderSpec,
    *,
    semantic_scholar: bool = False,
) -> str:
    parts: list[str] = []
    for index, clause in enumerate(spec.clauses):
        term = _quote(clause.text, clause.exact)

        if semantic_scholar:
            if clause.exclude:
                term = "-" + term
            elif clause.priority == "high":
                # Semantic Scholar bulk search supports '+' for a required token.
                term = "+" + term
            join = " | " if clause.join == "OR" else " "
        else:
            if clause.exclude:
                term = f"NOT {term}"
            join = f" {clause.join} "

        parts.append(term if index == 0 else join + term)
    return "".join(parts).strip()


def _native_and_clauses(spec: QueryBuilderSpec) -> list[QueryClause]:
    result: list[QueryClause] = []
    for index, clause in enumerate(spec.clauses):
        if clause.field == "any" or clause.exclude:
            continue
        if index > 0 and clause.join != "AND":
            continue
        result.append(clause)
    return result


def _append_param(params: dict[str, str], name: str, value: str) -> None:
    if not value:
        return
    params[name] = f"{params[name]} AND {value}" if params.get(name) else value


def _field_scope_warning(
    provider_name: str,
    clause: QueryClause,
) -> str:
    return (
        f"{provider_name} field scope for {clause.field!r} cannot be represented "
        "as a separate narrowing parameter for this OR/exclusion relationship; "
        "the term remains in the provider's Boolean text query."
    )


def _compile_ieee(spec: QueryBuilderSpec) -> CompiledQuery:
    mapping = {
        "title": "article_title",
        "abstract": "abstract",
        "keywords": "index_terms",
        "author": "author",
        "venue": "publication_title",
    }
    params: dict[str, str] = {}
    warnings: list[str] = []

    for clause in _native_and_clauses(spec):
        param = mapping.get(clause.field)
        if param:
            _append_param(params, param, _quote(clause.text, clause.exact))

    for index, clause in enumerate(spec.clauses):
        if clause.field != "any" and (
            clause.exclude or (index > 0 and clause.join == "OR")
        ):
            warnings.append(_field_scope_warning("IEEE", clause))

    return CompiledQuery(
        provider_id="ieee",
        query=_generic_expression(spec),
        provider_parameters=params,
        warnings=tuple(dict.fromkeys(warnings)),
        builder=spec.to_dict(),
    )


def _compile_springer(spec: QueryBuilderSpec) -> CompiledQuery:
    constraints = {
        "title": "title",
        "keywords": "keyword",
        "author": "name",
        "venue": "pub",
    }
    warnings: list[str] = []
    parts: list[str] = []

    for index, clause in enumerate(spec.clauses):
        term = _quote(clause.text, clause.exact)
        constraint = constraints.get(clause.field)
        if clause.field == "abstract":
            warnings.append(
                "Springer has no equivalent abstract-only constraint in this "
                "collector; the clause is searched broadly."
            )
        elif constraint:
            term = f"{constraint}:{term}"

        if clause.exclude:
            term = f"NOT {term}"
        parts.append(term if index == 0 else f" {clause.join} {term}")

    return CompiledQuery(
        provider_id="springer",
        query="".join(parts).strip(),
        provider_parameters={},
        warnings=tuple(dict.fromkeys(warnings)),
        builder=spec.to_dict(),
    )


def _compile_crossref(spec: QueryBuilderSpec) -> CompiledQuery:
    mapping = {
        "title": "query.title",
        "author": "query.author",
        "venue": "query.container-title",
    }
    params: dict[str, str] = {}
    warnings: list[str] = []

    for clause in _native_and_clauses(spec):
        param = mapping.get(clause.field)
        if param:
            _append_param(params, param, clause.text)
        elif clause.field in {"abstract", "keywords"}:
            warnings.append(
                f"Crossref has no equivalent dedicated {clause.field} query "
                "parameter in this workflow; the term remains in query.bibliographic."
            )

    for index, clause in enumerate(spec.clauses):
        if clause.field != "any" and (
            clause.exclude or (index > 0 and clause.join == "OR")
        ):
            warnings.append(_field_scope_warning("Crossref", clause))

    return CompiledQuery(
        provider_id="crossref",
        query=_generic_expression(spec),
        provider_parameters=params,
        warnings=tuple(dict.fromkeys(warnings)),
        builder=spec.to_dict(),
    )


def _compile_openalex(spec: QueryBuilderSpec) -> CompiledQuery:
    warnings: list[str] = []
    if any(clause.field != "any" for clause in spec.clauses):
        warnings.append(
            "OpenAlex field selections are preserved in history, but this "
            "collector currently submits those clauses through OpenAlex full-text "
            "search rather than inventing unverified field-filter syntax."
        )
    return CompiledQuery(
        provider_id="openalex",
        query=_generic_expression(spec),
        warnings=tuple(warnings),
        builder=spec.to_dict(),
    )


def _compile_semantic_scholar(spec: QueryBuilderSpec) -> CompiledQuery:
    warnings: list[str] = []
    if any(clause.field != "any" for clause in spec.clauses):
        warnings.append(
            "Semantic Scholar bulk search does not provide equivalent field scoping "
            "for these builder fields. Field selections remain in history while the "
            "terms are compiled into the bulk-search Boolean query."
        )
    return CompiledQuery(
        provider_id="semantic_scholar",
        query=_generic_expression(spec, semantic_scholar=True),
        warnings=tuple(warnings),
        builder=spec.to_dict(),
    )


def compile_query(provider_id: str, raw_builder: dict[str, Any]) -> CompiledQuery:
    provider_id = str(provider_id or "").strip()
    spec = QueryBuilderSpec.from_mapping(raw_builder)
    compilers = {
        "openalex": _compile_openalex,
        "ieee": _compile_ieee,
        "springer": _compile_springer,
        "semantic_scholar": _compile_semantic_scholar,
        "crossref": _compile_crossref,
    }
    try:
        return compilers[provider_id](spec)
    except KeyError as exc:
        raise ValueError(
            f"Structured query compilation is not available for provider {provider_id!r}."
        ) from exc

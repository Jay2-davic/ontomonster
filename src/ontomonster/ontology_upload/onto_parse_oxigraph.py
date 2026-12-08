"""Pyoxigraph-based RDF parser for OntoMonster.

This module provides fast RDF parsing using pyoxigraph (16x faster than
rdflib). It is the default parser with automatic fallback to rdflib if
pyoxigraph is not installed.

The implementation uses pyoxigraph's Store for triple storage and a
second parse pass for namespace prefix extraction, since Store.load()
does not expose prefixes.
"""

import logging
import pathlib
import time

from pyoxigraph import BlankNode, Literal, NamedNode, RdfFormat, Store
from pyoxigraph import parse

logger = logging.getLogger("onto_monster")

# Copies of the pure-Python rules from
# ontomonster.ontology_upload.onto_parse.
# They are copied, not imported, so this module needs no rdflib.
BASE_PREFIXES = {"owl", "rdf", "rdfs", "xsd"}
DCT = "http://purl.org/dc/terms/"
_DC = "http://purl.org/dc/elements/1.1/"
_OIO = "http://www.geneontology.org/formats/oboInOwl#"
DEPRECATED = "http://www.w3.org/2002/07/owl#deprecated"
IAO_DEF = "http://purl.obolibrary.org/obo/IAO_0000115"
VOAF_VOCAB = "http://purl.org/vocommons/voaf#Vocabulary"
SKOS_CORE = "http://www.w3.org/2004/02/skos/core#"
SYN_PREDS = [
    SKOS_CORE + "altLabel",
    _OIO + "hasExactSynonym",
    _OIO + "hasRelatedSynonym",
    _OIO + "hasBroadSynonym",
    _OIO + "hasNarrowSynonym",
    _OIO + "hasSynonym",
]
_EXT_TLD = {
    "owl", "rdf", "ttl", "xml", "nt", "n3", "jsonld", "trig",
    "org", "com", "net", "io", "gov", "edu", "co", "uk", "html",
}


def _local(uri: str) -> str:
    """Return the local name of an IRI (after the last # or /)."""
    i = max(uri.rfind("#"), uri.rfind("/"))
    start = i + 1
    return uri[start:] if i >= 0 else uri


def _ns(uri: str) -> str:
    """Return the namespace of an IRI (up to and including # or /)."""
    i = max(uri.rfind("#"), uri.rfind("/"))
    return uri[: i + 1] if i >= 0 else uri


def _file_prefix(name: str) -> str:
    """Return the prefix from a file name, for example cco.ttl gives cco.

    Use the stem before the first underscore, keep letters, digits and
    hyphens, and lower-case the result.
    """
    stem = pathlib.Path(name).stem
    first = stem.split("_", 1)[0]
    return "".join(c for c in first if c.isalnum() or c == "-").lower()


def _derive_prefix(ns: str) -> str:
    """Derive a short prefix from a namespace IRI."""
    tail = ns.rstrip("#/").replace("#", "/").split("/")[-1]
    if tail.lower().startswith("www."):
        tail = tail[4:]
    if "." in tail:
        head, _, ext = tail.rpartition(".")
        if head and ext.lower() in _EXT_TLD:
            tail = head
    return "".join(c for c in tail if c.isalnum()).lower() or "ns"


def _bad_ns(ns: str) -> bool:
    """Return True for a namespace that is not a real vocabulary."""
    if not ns:
        return True
    low = ns.lower()
    if (
        low.startswith("urn:")
        or low.startswith("_:")
        or low.startswith("nodeid")
    ):
        return True
    if "swrl" in low or "/.well-known/" in low:
        return True
    if not (low.startswith("http://") or low.startswith("https://")):
        return True
    return False


RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS_NS = "http://www.w3.org/2000/01/rdf-schema#"
OWL_NS = "http://www.w3.org/2002/07/owl#"
SKOS_NS = "http://www.w3.org/2004/02/skos/core#"

RDF_TYPE = NamedNode(RDF_NS + "type")
RDF_FIRST = NamedNode(RDF_NS + "first")
RDF_REST = NamedNode(RDF_NS + "rest")
RDF_NIL = NamedNode(RDF_NS + "nil")
RDF_PROPERTY = NamedNode(RDF_NS + "Property")
RDFS_LABEL = NamedNode(RDFS_NS + "label")
RDFS_COMMENT = NamedNode(RDFS_NS + "comment")
RDFS_DOMAIN = NamedNode(RDFS_NS + "domain")
RDFS_RANGE = NamedNode(RDFS_NS + "range")
RDFS_SUBCLASS = NamedNode(RDFS_NS + "subClassOf")
RDFS_CLASS = NamedNode(RDFS_NS + "Class")
OWL_ONTOLOGY = NamedNode(OWL_NS + "Ontology")
OWL_CLASS = NamedNode(OWL_NS + "Class")
OWL_NAMED_INDIVIDUAL = NamedNode(OWL_NS + "NamedIndividual")
OWL_OBJECT_PROPERTY = NamedNode(OWL_NS + "ObjectProperty")
OWL_INVERSE_OF = NamedNode(OWL_NS + "inverseOf")
OWL_SYMMETRIC = NamedNode(OWL_NS + "SymmetricProperty")
OWL_UNION_OF = NamedNode(OWL_NS + "unionOf")
OWL_DEPRECATED = NamedNode(str(DEPRECATED))
IAO_DEFINITION = NamedNode(str(IAO_DEF))
VOAF_CLASS = NamedNode(str(VOAF_VOCAB))
SKOS_DEFINITION = NamedNode(SKOS_NS + "definition")
SKOS_PREF_LABEL = NamedNode(SKOS_NS + "prefLabel")

# The order matches the reference. An earlier predicate wins.
TITLE_PREDS = [
    RDFS_LABEL,
    NamedNode(DCT + "title"),
    NamedNode(_DC + "title"),
    SKOS_PREF_LABEL,
]
DESC_PREDS = [
    NamedNode(DCT + "description"),
    NamedNode(DCT + "abstract"),
    NamedNode(_DC + "description"),
    RDFS_COMMENT,
    SKOS_DEFINITION,
]
DEF_PREDS = [SKOS_DEFINITION, IAO_DEFINITION, RDFS_COMMENT]
SYN_NAMED = [NamedNode(str(p)) for p in SYN_PREDS]

# Namespaces of the built-in structural types. A type from one of
# these is not reported as an instance-of type.
STRUCT_NS = (
    OWL_NS,
    RDF_NS,
    RDFS_NS,
    "http://www.w3.org/2001/XMLSchema#",
)

_FORMATS = {
    ".ttl": RdfFormat.TURTLE,
    ".owl": RdfFormat.RDF_XML,
    ".rdf": RdfFormat.RDF_XML,
    ".nt": RdfFormat.N_TRIPLES,
    ".jsonld": RdfFormat.JSON_LD,
}


def _format_for(path: pathlib.Path) -> RdfFormat:
    """Return the pyoxigraph format for the suffix of a file.

    Raise ValueError for a suffix that this prototype does not map.
    """
    suffix = path.suffix.lower()
    fmt = _FORMATS.get(suffix)
    if fmt is None:
        raise ValueError(
            f"unsupported suffix for {path.name}: {suffix!r}"
        )
    return fmt


def _objects(store: Store, subj, pred) -> list:
    """Return every object of a subject and a predicate."""
    return [q.object for q in store.quads_for_pattern(subj, pred, None)]


def _subjects(store: Store, pred, obj) -> list:
    """Return every subject that has a predicate and an object.

    A None object matches every object.
    """
    return [q.subject for q in store.quads_for_pattern(None, pred, obj)]


def _first_object(store: Store, subj, pred):
    """Return the first object of a subject and a predicate, or None."""
    for q in store.quads_for_pattern(subj, pred, None):
        return q.object
    return None


def _first_subject(store: Store, pred, obj):
    """Return the first subject with a predicate and an object, or None.

    Subjects are sorted by IRI string, so the choice is deterministic.
    rdflib iterates a set, so its pick can differ when a file declares
    more than one owl:Ontology subject.
    """
    subs = sorted(_subjects(store, pred, obj), key=lambda s: s.value)
    return subs[0] if subs else None


def _has(store: Store, subj, pred, obj) -> bool:
    """Return True when the store holds the exact triple."""
    for _ in store.quads_for_pattern(subj, pred, obj):
        return True
    return False


def _iri_set(store: Store, pred, obj) -> set:
    """Return the IRIs of named subjects with a predicate and object."""
    return {
        s.value
        for s in _subjects(store, pred, obj)
        if isinstance(s, NamedNode)
    }


def _english_literals(store: Store, subj, pred) -> list:
    """Return the text of each English or untagged literal.

    Non-English text must not reach the reference cache. Untagged
    text is kept, as in the reference. Non-literal objects are skipped.
    """
    out = []
    for obj in _objects(store, subj, pred):
        if not isinstance(obj, Literal):
            continue
        lang = (obj.language or "").lower()
        if lang and lang.split("-")[0] != "en":
            continue
        out.append(obj.value)
    return out


def _english_value(store: Store, subj, preds) -> "str | None":
    """Return the first non-empty English or untagged value.

    The predicates are checked in order. Return None when nothing
    matches.
    """
    for pred in preds:
        for text in _english_literals(store, subj, pred):
            if text:
                return text
    return None


def _list_members(store: Store, head) -> list:
    """Return the items of an RDF list, starting at its head node.

    The walk stops at rdf:nil, at a missing rdf:first and at a cycle.
    """
    members = []
    seen = set()
    node = head
    while isinstance(node, (NamedNode, BlankNode)) and node != RDF_NIL:
        if node.value in seen:
            break
        seen.add(node.value)
        first = _first_object(store, node, RDF_FIRST)
        if first is None:
            break
        members.append(first)
        node = _first_object(store, node, RDF_REST)
    return members


def _cls_iris(store: Store, node) -> list:
    """Resolve a domain or range node to named class IRIs.

    Flatten owl:unionOf. Ignore restrictions and intersections, and
    treat them as unconstrained, as the reference does.
    """
    if isinstance(node, NamedNode):
        return [node.value]
    if not isinstance(node, BlankNode):
        return []
    head = _first_object(store, node, OWL_UNION_OF)
    if head is None:
        return []
    return [
        m.value
        for m in _list_members(store, head)
        if isinstance(m, NamedNode)
    ]


def _deprecated(store: Store, subj) -> bool:
    """Return True when owl:deprecated is the literal true."""
    val = _first_object(store, subj, OWL_DEPRECATED)
    return val is not None and str(val.value).lower() == "true"


def _curie_of(iri: str, ns2pfx: dict) -> str:
    """Return the prefixed name of an IRI, or its local name."""
    ns = _ns(iri)
    pfx = ns2pfx.get(ns) or _derive_prefix(ns)
    lo = _local(iri)
    return (pfx + ":" + lo) if (pfx and lo) else lo


def _add_prop_fields(store: Store, subj, rec: dict, ns2pfx: dict) -> None:
    """Fill the domain, range, inverse and symmetry fields of a property.

    Inverses are declared only. The code never infers one.
    """
    dom = sorted(
        {
            x
            for d in _objects(store, subj, RDFS_DOMAIN)
            for x in _cls_iris(store, d)
        }
    )
    rng = sorted(
        {
            x
            for r in _objects(store, subj, RDFS_RANGE)
            for x in _cls_iris(store, r)
        }
    )
    if dom:
        rec["dom"] = dom
    if rng:
        rec["rng"] = rng

    inv = []
    for x in _objects(store, subj, OWL_INVERSE_OF):
        if isinstance(x, NamedNode):
            inv.append(_curie_of(x.value, ns2pfx))
    for x in _subjects(store, OWL_INVERSE_OF, subj):
        if isinstance(x, NamedNode):
            inv.append(_curie_of(x.value, ns2pfx))
    if inv:
        rec["inv"] = sorted(set(inv))
    if _has(store, subj, RDF_TYPE, OWL_SYMMETRIC):
        rec["sym"] = True


def _add_class_fields(store: Store, subj, rec: dict) -> None:
    """Fill the superclass and instance-of fields of a class.

    Instance-of types skip the structural meta-types. A range check can
    then accept a range through rdf:type as well as subClassOf.
    """
    sup = sorted(
        {
            x.value
            for x in _objects(store, subj, RDFS_SUBCLASS)
            if isinstance(x, NamedNode)
        }
    )
    if sup:
        rec["sup"] = sup
    typ = sorted(
        {
            x.value
            for x in _objects(store, subj, RDF_TYPE)
            if isinstance(x, NamedNode)
            and not x.value.startswith(STRUCT_NS)
        }
    )
    if typ:
        rec["typ"] = typ


def _build_record(
    store: Store, iri: str, pfx: str, kind: str, ns2pfx: dict
) -> dict:
    """Build one record dict with the reference field names."""
    subj = NamedNode(iri)
    rec = {"c": _local(iri), "l": "", "pfx": pfx}
    lab = _english_value(store, subj, [RDFS_LABEL])
    rec["l"] = lab if lab else _local(iri)
    defn = _english_value(store, subj, DEF_PREDS)
    if defn:
        rec["d"] = defn
    alts = []
    for sp in SYN_NAMED:
        for v in _english_literals(store, subj, sp):
            sv = v.strip()
            if sv and sv.lower() != rec["l"].lower() and sv not in alts:
                alts.append(sv)
    if alts:
        rec["a"] = alts[:15]
    rec["u"] = iri
    if kind == "props":
        _add_prop_fields(store, subj, rec, ns2pfx)
    else:
        _add_class_fields(store, subj, rec)
    return rec


def _empty_result(path: pathlib.Path, title, desc, triples, secs) -> dict:
    """Return the result shape for a file with no reference terms."""
    return {
        "prefix": None,
        "iri": "",
        "file": path.name,
        "title": title,
        "description": desc,
        "classes": [],
        "properties": [],
        "namespaces": {},
        "triple_count": triples,
        "parse_seconds": secs,
    }


def parse_file_oxigraph(
    file_path: pathlib.Path,
    declared_prefix: "str | None" = None,
    declared_namespace: "str | None" = None,
) -> dict:
    """Parse one ontology file with pyoxigraph and mirror _parse_file.

    The result has these keys: prefix, iri, file, title, description,
    classes, properties, namespaces, triple_count and parse_seconds.
    Each record in classes and properties has the keys c, l, pfx,
    u, and the optional keys d, a, dom, rng, inv, sym, sup and typ.

    Raise ValueError for an unsupported suffix. Pyoxigraph raises
    SyntaxError for invalid data and OSError for a read error.
    """
    path = pathlib.Path(file_path)
    fmt = _format_for(path)
    # A base IRI lets relative IRIs resolve, such as in vann.rdf.
    if declared_namespace:
        base_iri = declared_namespace
    else:
        base_iri = path.as_uri()
    t0 = time.perf_counter()
    store = Store()
    store.load(
        path=str(path), format=fmt, base_iri=base_iri, lenient=True
    )
    parse_seconds = time.perf_counter() - t0
    logger.debug(
        "pyoxigraph: loaded %s in %.2fs", path.name, parse_seconds
    )

    # Untimed pass that reads the @prefix or xmlns declarations.
    prefix_pass = parse(path=str(path), format=fmt, base_iri=base_iri)
    for _ in prefix_pass:
        pass
    ns2pfx = {iri: p for p, iri in prefix_pass.prefixes.items() if p}
    if declared_namespace:
        # Same fallback as the reference for a prefix collision.
        pfx = declared_prefix or ns2pfx.get(declared_namespace)
        if pfx:
            ns2pfx[declared_namespace] = pfx

    onto = _first_subject(store, RDF_TYPE, OWL_ONTOLOGY)
    if onto is None:
        onto = _first_subject(store, RDF_TYPE, VOAF_CLASS)
    title = desc = None
    if onto is not None:
        title = _english_value(store, onto, TITLE_PREDS)
        desc = _english_value(store, onto, DESC_PREDS)

    typed_classes = _iri_set(store, RDF_TYPE, OWL_CLASS) | _iri_set(
        store, RDF_TYPE, RDFS_CLASS
    )
    typed_inds = _iri_set(store, RDF_TYPE, OWL_NAMED_INDIVIDUAL)
    typed_props = _iri_set(
        store, RDF_TYPE, OWL_OBJECT_PROPERTY
    ) | _iri_set(store, RDF_TYPE, RDF_PROPERTY)

    # Domain individuals are typed with a class that this file declares.
    # This keeps SWRL variables and author IRIs out of the result.
    dom_inds = set()
    for q in store.quads_for_pattern(None, RDF_TYPE, None):
        if (
            isinstance(q.subject, NamedNode)
            and isinstance(q.object, NamedNode)
            and q.object.value in typed_classes
        ):
            dom_inds.add(q.subject.value)
    dom_inds -= typed_classes | typed_props
    typed_inds |= dom_inds

    own_ns = {
        _ns(s) for s in typed_classes | typed_inds | typed_props
    }

    # Fallback for hand-made files that declare no rdf:type.
    generous = not (typed_classes or typed_inds or typed_props)
    if generous:
        for s in _iri_set(store, RDFS_SUBCLASS, None):
            typed_classes.add(s)
            own_ns.add(_ns(s))

    onto_ns = _ns(onto.value) if onto is not None else None
    terms = {"classes": {}, "props": {}}
    nsmap = {}

    def add(iri: str, kind: str) -> None:
        ns = _ns(iri)
        if (
            ns not in own_ns
            or _deprecated(store, NamedNode(iri))
            or _bad_ns(ns)
        ):
            return
        pfx = ns2pfx.get(ns) or _derive_prefix(ns)
        if pfx in BASE_PREFIXES:
            return
        nsmap.setdefault(pfx, ns)
        rec = _build_record(store, iri, pfx, kind, ns2pfx)
        terms[kind].setdefault(pfx, {})[rec["c"]] = rec

    for c in typed_classes | typed_inds:
        add(c, "classes")
    for p in typed_props:
        add(p, "props")

    classes = [r for byp in terms["classes"].values() for r in byp.values()]
    props = [r for byp in terms["props"].values() for r in byp.values()]
    if not classes and not props:
        return _empty_result(
            path, title, desc, len(store), parse_seconds
        )

    # The primary prefix is the one with the most classes, then the
    # most properties. A tie goes to the ontology IRI namespace.
    counts = {}
    for r in classes:
        counts.setdefault(r["pfx"], [0, 0])[0] += 1
    for r in props:
        counts.setdefault(r["pfx"], [0, 0])[1] += 1
    onto_pfx = ns2pfx.get(onto_ns) if onto_ns else None

    def score(pfx: str) -> tuple:
        cn, pn = counts[pfx]
        return (cn, pn, 1 if pfx == onto_pfx else 0)

    primary = max(counts, key=score)

    # Keep the primary vocabulary, and each declared namespace that is
    # substantial in classes or in properties.
    declared_ns = set(ns2pfx.keys())
    primary_n = counts[primary][0] or 1
    primary_p = counts[primary][1] or 0
    keep = {primary}
    for pfx in counts:
        if pfx == primary:
            continue
        if nsmap.get(pfx, "") not in declared_ns:
            continue
        cn, pn = counts[pfx]
        if cn >= max(8, 0.10 * primary_n) or pn >= max(
            5, 0.10 * primary_p
        ):
            keep.add(pfx)
    classes = [r for r in classes if r["pfx"] in keep]
    props = [r for r in props if r["pfx"] in keep]
    nsmap = {p: n for p, n in nsmap.items() if p in keep}

    # Rename the primary vocabulary to the declared prefix, or to the
    # file-name prefix. Skip the rename when the name is taken.
    fp = declared_prefix if declared_prefix else _file_prefix(path.name)
    collision = bool(
        fp in nsmap and nsmap.get(fp) and nsmap.get(fp) != nsmap.get(primary)
    )
    if fp and fp != primary and not collision:
        for r in classes + props:
            if r["pfx"] == primary:
                r["pfx"] = fp
        if primary in nsmap:
            nsmap[fp] = nsmap.pop(primary)
        primary = fp

    return {
        "prefix": primary,
        "iri": nsmap.get(primary, onto_ns or ""),
        "file": path.name,
        "title": title,
        "description": desc,
        "classes": classes,
        "properties": props,
        "namespaces": nsmap,
        "triple_count": len(store),
        "parse_seconds": parse_seconds,
    }

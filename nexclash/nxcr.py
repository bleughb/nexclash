"""Produce a data-only NXCR 1.0 companion from this build's actual NXC and input media."""

import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import tempfile

from . import nxc

SCHEMA = Path(__file__).resolve().parents[1] / "docs/formats/NXCR-1.0.schema.json"
KINDS = {**nxc.KIND_NAMES_SET, nxc.KIND_TOGGLE_LOGIC: "toggle-logic"}
CATEGORIES = "sprites masks animations tiles maps playfields palettes hud inventory title menus fonts text translations music sfx trainers options".split()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def binding(entry):
    return dict(
        stream=entry["stream"],
        kind=KINDS[entry["kind"]],
        name=entry["name"].decode("ascii"),
    )


def selections(entries, rules):
    """Use the menu's alternatives and dependencies, including soft requirements."""
    colours = [e for e in entries if e["kind"] == nxc.KIND_COLOURS]
    languages = [e for e in entries if e["kind"] == nxc.KIND_LANGUAGE]
    toggles = [e for e in entries if e["kind"] in nxc.TOGGLE_KINDS]
    for colour, language in itertools.product([None, *colours], [None, *languages]):
        for count in range(len(toggles) + 1):
            for subset in itertools.combinations(toggles, count):
                selected = sorted(
                    [e for e in (colour, language, *subset) if e],
                    key=lambda e: e["stream"],
                )
                if not nxc.broken_rules(
                    rules, {(e["kind"], e["choice"]) for e in selected}
                ):
                    yield selected


def layout_hash(banks, mask):
    masked = dict(banks)
    for span in mask:
        bank, off, size = (span[k] for k in ("bank", "offset", "length"))
        if bank not in banks or not 0 <= off < off + size <= len(banks[bank]):
            raise ValueError("NXCR span outside the reconstructed view: %s" % span)
        if not isinstance(masked[bank], bytearray):
            masked[bank] = bytearray(masked[bank])
        masked[bank][off : off + size] = bytes(size)
    h = hashlib.sha256()
    for k, data in sorted(masked.items()):
        h.update(bytes([k]))
        h.update(data)
    return h.hexdigest()


def inventory(entries, declarations, descriptions):
    """Resolve engine-declared features against the options actually packaged."""
    features = {}
    for e in entries:
        b = binding(e)
        label = b["name"]
        effect, categories = {
            "colours": ("display", ["palettes"]),
            "language": ("language", ["translations"]),
            "toggle-logic": ("logic", []),
        }.get(b["kind"], ("other", []))
        if "music" in label.lower().split():
            effect, categories = "audio", ["music"]
        features["stream-%d" % e["stream"]] = dict(
            label=label,
            binding=b,
            effect=effect,
            categories=categories,
            description=descriptions.get(label) or label,
            verification="Reconstruct the listed view from the matching original and verify its layout hash.",
        )
    mapped_ids = set()
    for key, declaration in declarations.items():
        if key in features:
            raise ValueError("Duplicate NXCR feature: " + key)
        feature = dict(declaration)
        for asset_id in feature.get("mapped", {}):
            if asset_id in mapped_ids:
                raise ValueError("Duplicate mapped NXCR asset: " + asset_id)
            mapped_ids.add(asset_id)
        owner = feature["binding"]
        if owner != "base":
            matches = [
                binding(e) for e in entries if e["name"].decode("ascii") == owner
            ]
            if len(matches) != 1:
                raise ValueError("Unresolved NXCR feature option: " + owner)
            feature["binding"] = matches[0]
        features[key] = feature
    return features


def create(name, patch, paths, *, declarations=None, descriptions=None, packs=None, pending=None, coverage=None,
           credits=None):
    """paths are the actual player input(s), in target order, never the private tape start snapshot. packs: the
    picture packs (.nxb) the patch reads beside it, each a record of what it is, how it is rebuilt and its SHA-256
    (the pack's own header never holds that). pending: {id: asset}, assets the nxc tools do not read yet (a picture
    pack's entries, a codec they lack): NXCR assets in every field, view included, kept as pending_assets until the
    format and tools take them (nexclash/recipe_codecs.py); an editable one's spans are masked in every view its owner
    (base, or a set's stream) reaches, as a mapped asset's are. coverage: (view's sets, its coverage) -> the coverage to
    write, for a builder that knows which categories its assets cover completely. credits: more {who, role, assets}
    than INF1's patch_by, colours_by and text_by (whose work an asset was made from). A declared feature may name
    categories it covers completely (complete: [category]): every view it applies to then says complete for them. An
    asset with an owner of its own (an owner object: a trainer table, for one) keeps it."""
    from jsonschema import Draft202012Validator

    media = [Path(p).read_bytes() for p in paths]
    game = (
        media[0]
        if len(media) == 1
        else nxc.FileSet(media, [nxc.kind_of_name(p) for p in paths])
    )
    opened = nxc.check_key(patch, game)
    t = opened.target
    snap = nxc.game_snapshot(opened, game)
    tid = "target-%d" % t["index"]
    files = [
        dict(name=n, kind=nxc.KIND_NAMES[k], size=size, sha256=digest(data))
        for (n, k, size), data in zip(t["files"], media, strict=True)
    ]
    title = (t["title"] or b"").decode("ascii") or name
    slug = re.sub("[^a-z0-9]+", "-", title.lower()).strip("-") or digest(media[0])[:12]
    entries = nxc.sets(patch) + nxc.big_sets(patch)
    rules = nxc.rules_of(patch) or []
    trainers = [
        dict(number=i, name=n) for i, (_, n, _) in enumerate(nxc.trainers(patch), 1)
    ]
    blocks = dict(opened[1])

    def fields(tag):
        return dict(
            line.split("=", 1)
            for line in blocks.get(tag, b"").decode("ascii").splitlines()
            if "=" in line
        )

    patch_info, proof_fields = fields(b"INF1"), fields(b"PRF1")
    details = dict(descriptions or {})
    for e in entries:
        if e["kind"] == nxc.KIND_COLOURS:
            text = proof_fields.get("enhanced_%d" % e["choice"])
            if text:
                details.setdefault(e["name"].decode("ascii"), text)
    features = inventory(entries, declarations or {}, details)
    views, assets = {}, {}
    coverage_of = coverage

    def record(vid, base, selected, banks):
        sets = [binding(e) for e in selected]
        coverage = {"trainers": "unmapped" if trainers else "not-applicable"}
        mask = []
        complete = []
        for f in features.values():
            owner = f["binding"]
            if base == "plain" or (owner != "base" and owner not in sets):
                continue
            complete += f.get("complete", [])
            f.setdefault("views", []).append(vid)
            for cat in f.get("categories", []):
                coverage.setdefault(cat, "unmapped")
            for key, item in f.get("mapped", {}).items():
                if key not in assets:
                    asset = dict(item, view=vid)
                    if asset["access"] == "editable" and "owner" not in asset:
                        asset["owner"] = "base" if owner == "base" else owner["stream"]
                    assets[key] = asset
                spans = item["spans"]
                for s in spans:
                    if (
                        s["bank"] not in banks
                        or not 0 <= s["offset"] < s["offset"] + s["length"] <= nxc.BANK
                    ):
                        raise ValueError("Invalid NXCR asset span: " + key)
                if item["access"] == "editable":
                    mask.extend(s for s in spans if s not in mask)
                coverage[item["kind"]] = "partial"
        streams = [s["stream"] for s in sets]
        for key, item in (pending or {}).items():   # a pending asset's footprint, as a mapped one's: masked in every
            owner = item.get("owner")               # view its owner reaches (an editor refuses an unmasked edit)
            if base == "plain" or item.get("access") != "editable" or not (owner == "base" or owner in streams):
                continue
            for s in item.get("spans", []):
                if s["bank"] not in banks or not 0 <= s["offset"] < s["offset"] + s["length"] <= nxc.BANK:
                    raise ValueError("Invalid NXCR asset span: " + key)
                if s not in mask:
                    mask.append(s)
        if entries and base != "plain":
            coverage["options"] = "unmapped"
        for cat in complete:
            coverage[cat] = "complete"
        if coverage_of and base != "plain":
            coverage = coverage_of(sets, coverage)
        views[vid] = dict(
            base=base,
            sets=sets,
            targets=[tid],
            mask=mask,
            banks_sha256=layout_hash(banks, mask),
            coverage=coverage,
        )

    if not getattr(snap, "extra", ()) and not nxc.stock_graphics(patch):
        record("plain", "plain", [], snap.banks)
    for selected in selections(entries, rules):
        options = {"toggles": []}
        for e in selected:
            b = binding(e)
            if e["kind"] in nxc.TOGGLE_KINDS:
                options["toggles"].append(b["name"])
            else:
                options[b["kind"]] = b["name"]
        vid = (
            "set-" + "-".join(str(e["stream"]) for e in selected)
            if selected
            else "base"
        )
        record(
            vid,
            "enhanced",
            selected,
            nxc.nex_banks(nxc.apply(patch, game=game, **options)),
        )
    for key, f in features.items():
        if "views" not in f:
            raise ValueError("No valid NXCR view for feature: " + key)
        f.pop("complete", None)
        mapped = f.pop("mapped", {})
        if mapped:
            f["assets"] = list(mapped)
    proof = blocks.get(b"PRF1", b"")
    catalogue = dict(
        sets=[binding(e) for e in entries],
        trainers=trainers,
        option_rules=[nxc.rule_text(patch, r) for r in rules],
        patch_version=nxc.patch_version(patch),
        patch_sha256=digest(patch),
        unassessed_categories=[
            c for c in CATEGORIES if not any(c in v["coverage"] for v in views.values())
        ],
    )
    catalogue["patch_info"] = patch_info
    if proof:
        catalogue["patch_proof_sha256"] = digest(proof)
        catalogue["patch_proof"] = proof_fields
    doc = dict(
        format="NXCR",
        format_version="1.0",
        recipe_id="nxc." + slug,
        revision=1,
        game=dict(id=slug if slug[0].isalpha() else "game-" + slug, title=title),
        engine=dict(family=dict(status="unknown"), components={}),
        targets={
            tid: dict(
                release=patch_info.get("publisher") or title,
                files=files,
                machine="spectrum-128k" if snap.is128 else "spectrum-48k",
            )
        },
        views=views,
        features=features,
        assets=assets,
        catalogue=catalogue,
        checks=[],
        credits=[
            dict(who=patch_info[k], role=r)
            for k, r in [
                ("patch_by", "Patch"),
                ("colours_by", "Colours"),
                ("text_by", "Translation"),
            ]
            if patch_info.get(k)
        ]
        + list(credits or []),
    )
    if packs:
        doc["packs"] = list(packs)
    schema = json.loads(SCHEMA.read_text())
    error = next(Draft202012Validator(schema).iter_errors(doc), None)
    if error:
        raise ValueError(
            "Invalid build recipe at %s: %s" % (error.json_path, error.message)
        )
    if pending:
        check = Draft202012Validator({"$defs": schema["$defs"], "$ref": "#/$defs/asset"})
        for key, item in pending.items():
            error = next(check.iter_errors(item), None)
            if error or key in assets or item["view"] not in views:
                raise ValueError("Invalid pending NXCR asset %s: %s" % (key, error.message if error else "id or view"))
        doc["pending_assets"] = dict(pending)
    return doc


def create_all(name, patch, paths, **kwargs):
    """create() for every dump a patch accepts: paths, one list of the player's file(s) for each target. One recipe with
    all of them: a view names each target that gives it, and a target whose own banks differ (the plain game of another
    dump) gets a view of its own, plain-N."""
    doc = None
    for own in paths:
        one = create(name, patch, own, **kwargs)
        if doc is None:
            doc = one
            continue
        (tid, target), = one["targets"].items()
        if tid in doc["targets"]:
            raise ValueError("Two files of one target: " + tid)
        doc["targets"][tid] = target
        for vid, view in one["views"].items():
            same = next((v for v in doc["views"].values()
                         if all(v[k] == view[k] for k in ("base", "sets", "mask", "banks_sha256"))), None)
            if same:
                same["targets"].append(tid)
            elif view["base"] == "plain":
                doc["views"]["plain-" + tid.split("-")[1]] = view
            else:
                raise ValueError("%s: %s gives another build" % (tid, vid))
    return doc


def seal(doc):
    """Detect contributor edits, including edits to informational fields."""
    return digest(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode())


def publish(destination, patch, paths, **kwargs):
    """Stage and verify both files before replacing either. Preserve hand-authored recipes."""
    from filelock import FileLock

    dst = Path(destination)
    recipe = dst.with_suffix(".nxcr")
    doc = create(dst.stem, patch, paths, **kwargs)
    with tempfile.TemporaryDirectory(dir=dst.parent) as folder:
        tmp = Path(folder)
        (tmp / "new.nxc").write_bytes(patch)
        cache = (
            Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
            / "nexclash"
            / "pair-locks"
        )
        cache.mkdir(parents=True, exist_ok=True)
        lock = cache / digest(os.fsencode(os.path.normcase(str(dst.resolve()))))
        with FileLock(str(lock)):
            old = recipe.read_bytes() if recipe.exists() else None
            if old is not None:
                previous = json.loads(old)
                if not isinstance(previous, dict):
                    raise ValueError("Existing NXCR is not a recipe object: " + str(recipe))
                signature = previous.pop("nexclash_export_sha256", None)
                if signature != seal(previous):
                    raise ValueError(
                        "Keeping existing contributor recipe. Choose a different output folder: "
                        + str(recipe)
                    )
                if dst.exists() and digest(dst.read_bytes()) != previous["catalogue"]["patch_sha256"]:
                    raise ValueError(
                        "Keeping existing patch: its contents have changed since export. "
                        "Choose a different output folder: " + str(dst)
                    )
                doc["revision"] = previous["revision"]
                # A fresh NXC uses a random key even for byte-identical game layouts.
                previous["catalogue"]["patch_sha256"] = doc["catalogue"]["patch_sha256"]
                if doc != previous:
                    doc["revision"] += 1
            doc["nexclash_export_sha256"] = seal(doc)
            (tmp / "new.nxcr").write_text(
                json.dumps(doc, indent=2, ensure_ascii=True) + "\n", encoding="utf8"
            )
            if old is not None:
                (tmp / "previous.nxcr").write_bytes(old)
            os.replace(tmp / "new.nxcr", recipe)
            try:
                os.replace(tmp / "new.nxc", dst)
            except OSError:
                if old is None:
                    recipe.unlink()
                else:
                    os.replace(tmp / "previous.nxcr", recipe)
                raise
    return recipe

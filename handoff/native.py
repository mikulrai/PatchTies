"""Native VILLA ingestion, linking and loss-view checks. Operates only on a fresh scratch store."""

from __future__ import annotations

from contextlib import redirect_stdout
import io
from pathlib import Path
import subprocess
import tempfile

from contract import FRAME, need, digest, pins, write_obj
from surfaces import copy_selected
import seams

NAMESPACE = "29b6fc18-8750-4986-b884-bc9109992589"


def settings(window):
    return dict(
        fit_volume_uuid=FRAME,
        fit_volume_level=0,
        z_begin=window[0],
        z_end=window[1],
        patch_loss_z_margin=0,
        patch_erode_patches=1,
        object_store_author="named-review",
        object_store_refresh_links=False,
        input_use_verified_patches=True,
        input_use_pcl_relative=True,
        input_use_outer_shell=False,
        input_use_fibers=False,
        input_use_tracks=False,
        input_use_patch_overlaps=False,
    )


def check_views(inputs, views, anchors):
    import numpy as np

    snap = inputs.snapshot
    title_to_source = {a["name_" + s]: a["patch_" + s] for a in anchors for s in "ab"}
    names = {s.uuid: s.name for s in snap.objects_of("surface")}
    need(
        len(names) == len(title_to_source) and set(names.values()) == set(title_to_source),
        "VILLA loaded the wrong surface names",
    )
    need(set(inputs.patches) == set(names), "The fit dropped at least one requested surface")
    by_id = {uid: title_to_source[name] for uid, name in names.items()}
    patch_by_source = {by_id[k]: p for k, p in inputs.patches.items()}
    pcls = {s.uuid: i for i, s in enumerate(snap.objects_of("point_collection"))}
    need(
        len(pcls) == len(anchors) and set(pcls) == {a["uuid"] for a in anchors},
        "Native collection identities changed",
    )
    cross = [view["id"] for view in views.cross_patch]
    need(
        len(cross) == len(anchors) and set(cross) == set(pcls.values()),
        "One or more candidates did not reach a cross-patch view",
    )
    need(len(views.strips) == 0, "At least one row produced an unintended unattached strip")
    edges = {e.uuid: e.meta["point_collection_surface"] for e in snap.relationships_of("pcl_patch")}
    need(len(edges) == len(anchors) * 2, "Expected exactly two native relationships per row")
    seen = set()
    audit = []
    for row in anchors:
        group = inputs.point_collections[pcls[row["uuid"]]]
        need(group["metadata"]["winding_is_absolute"] is False, "Unexpected absolute winding role")
        need(
            group["name"] == "between_surfaces__" + row["name_a"] + "__" + row["name_b"],
            "Collection title mismatch",
        )
        need(
            len(group["points_by_patch"]) == 2 and len(group["points"]) == 2,
            "Each row must reach two different patches",
        )
        ordered = "ab" if row["steps"] > 0 else "ba"
        points = dict(zip(ordered, group["points"].values(), strict=True))
        need(
            points["b"]["winding_annotation"] - points["a"]["winding_annotation"] == row["steps"],
            "Signed winding mismatch",
        )
        for pos, side in enumerate(ordered):
            r = row["row"]
            p = points[side]
            need(
                p["id"] == row["point_start"] + pos
                and p["winding_annotation"] == pos * abs(row["steps"]),
                f"Point identity or value changed at row {r}",
            )
            expected = np.array([row[side + k] for k in "zyx"], dtype=np.float32)
            need(np.array_equal(p["zyx"], expected), f"Point coordinates changed at row {r}")
            link = p.get("on_patch")
            need(link is not None and link["edge_uuid"] in edges, f"Missing attachment at row {r}")
            edge = edges[link["edge_uuid"]]
            need(link["edge_uuid"] not in seen, "Repeated native edge")
            seen.add(link["edge_uuid"])
            need(edge["selection"] == "nearest_named_pair", f"General fallback at row {r}")
            need(by_id[link["id"]] == row["patch_" + side], f"Wrong named surface at row {r}")
            ij = (row["i_" + side], row["j_" + side])
            need(
                np.array_equal(
                    inputs.patches[link["id"]].zyxs[ij].detach().cpu().numpy(), expected
                ),
                f"Geometry mismatch at row {r}",
            )
            delta = float(np.max(np.abs(np.asarray(link["ij"], float) - ij)))
            distance = float(edge["distance"])
            need(
                0 <= distance <= 1.0e-3 and 0 <= delta <= 1.0e-4,
                f"Attachment too far from nominated vertex at row {r}",
            )
            audit.append(
                dict(
                    row=r,
                    side=side,
                    collection_uuid=row["uuid"],
                    point_id=p["id"],
                    surface_title=names[link["id"]],
                    i=ij[0],
                    j=ij[1],
                    selection=edge["selection"],
                    projection_distance=distance,
                    max_ij_error=delta,
                )
            )
    return audit, patch_by_source


def verify(deps, source, request, doc, anchors, axis):
    ObjectStore, osi, Config, binary = deps
    names = {a["patch_" + k] for a in anchors for k in "ab"}
    need(bool(names), "No accepted names")
    cfg = settings(request["window"])
    with tempfile.TemporaryDirectory(prefix="wb-native-") as scratch:
        root = Path(scratch).resolve()
        surfaces = root / "patches"
        copy_selected(source, request, names, surfaces)
        pcl = root / "named.json"
        write_obj(pcl, doc)
        fingerprint = digest(pcl)
        store = root / "review.vcobj"
        cmd = [
            str(binary),
            "--db",
            str(store),
            "--author",
            "named-review",
            "--volume-uuid",
            FRAME,
            "--scale-factor",
            "1",
            "--derive-uuids",
            NAMESPACE,
            "--no-progress",
            "--surface",
            str(surfaces),
            "--point-collections",
            str(pcl),
        ]
        response = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
        need(response.returncode == 0, "Native ingestion failed: " + response.stderr[-1000:])
        with ObjectStore.open(str(store), author="named-review", reader_pool_size=1) as db:
            report = db.link_point_collections_to_surfaces()
            need(not report.get("problems"), "VILLA reported a linking issue")
            need(report["edges_created"] == 2 * len(anchors), "Not every endpoint attached")
        config = Config().as_dict()
        config.update(cfg, object_store_location=str(store))
        with redirect_stdout(io.StringIO()):
            inputs = osi.load_fit_inputs(config, log=lambda line: None)
            views = osi.derive_point_views(inputs, inputs.patches, config)
        audit, patches = check_views(inputs, views, anchors)
        graph = seams.verify(patches, anchors, axis)
    return dict(
        status="verified_for_manual_review",
        source=pins()["villa_commit"],
        scale_factor=1.0,
        fit=cfg,
        named_sha256=fingerprint,
        surfaces=len(names),
        pairs=len(anchors),
        cross_patch=len(views.cross_patch),
        strips=len(views.strips),
        verified_endpoints=len(audit),
        readback_policy="nearest_named_pair",
        max_grid_error=max(x["max_ij_error"] for x in audit),
        max_projection_distance=max(x["projection_distance"] for x in audit),
        graph=graph,
    ), audit

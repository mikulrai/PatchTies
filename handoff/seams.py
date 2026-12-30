"""Integer winding consistency on the actual fit mask and only the supplied candidate edges."""

from __future__ import annotations

from collections import defaultdict, deque
from contract import need, pins, parse, sha


SHIFTS = ((0, 0), (16, 0), (-16, 0), (0, 16), (0, -16))


def axis_function(path):
    """Use the fixed Paris 4 axis. Extrapolation follows the fit setup."""
    import numpy as np
    from scipy.interpolate import interp1d

    raw = path.read_bytes()
    need(
        sha(raw) == pins()["axis"],
        "Use the unmodified 9.6 µm umbilicus.json from this spiral release",
    )
    pts = sorted(parse(raw)["control_points"], key=lambda point: point["z"])
    return interp1d(
        np.asarray([r["z"] for r in pts], np.float32),
        np.asarray([[r["x"], r["y"]] for r in pts], np.float32),
        axis=0,
        fill_value="extrapolate",
    )


def turns_branch(a, b):
    """Integer to add to b−a to follow the unique short angular path."""
    import numpy as np

    return np.where(a - b > 0.5, 1, np.where(a - b < -0.5, -1, 0))


def field(grid, good, vertices, axis):
    """Lift the retained quad mesh, testing every grid edge including non-tree edges."""
    import numpy as np
    from scipy import sparse

    mask = np.asarray(good, dtype=bool)
    need(
        mask.shape == (grid.shape[0] - 1, grid.shape[1] - 1) and mask.any(),
        "No connected retained mesh",
    )
    height, width = grid.shape[:2]
    top = np.flatnonzero(mask.ravel())
    corner = top + top // (width - 1)
    src = np.concatenate([corner, corner, corner + 1, corner + width])
    dst = np.concatenate([corner + 1, corner + width, corner + width + 1, corner + width + 1])
    active, reduced = np.unique(np.stack((src, dst)), return_inverse=True)
    i, j = reduced.reshape(2, -1)
    xyz = grid.reshape(-1, 3)[active].astype(float)
    need(np.all(np.isfinite(xyz)) and np.all(xyz != -1), "Invalid sampled grid")
    xy = xyz[:, :2] - axis(xyz[:, 2])
    shifted = xy[:, None, :] - np.asarray(SHIFTS)[None, :, :]
    radius = np.linalg.norm(shifted, axis=2)
    need(np.min(radius) >= 8, "Surface too close to the winding axis")
    angle = np.arctan2(shifted[:, :, 1], shifted[:, :, 0]) / (2 * np.pi) % 1.0
    edge = turns_branch(angle[i], angle[j])
    err = abs(angle[j] - angle[i] + edge)
    need(np.max(err) < 0.25, "Ambiguous angular grid step")
    graph = sparse.csr_matrix(
        (np.ones(i.shape, dtype=np.int8), (i, j)), shape=(len(active), len(active))
    )
    order, parent = sparse.csgraph.breadth_first_order(
        graph, 0, directed=False, return_predecessors=True
    )
    need(len(order) == len(active), "Disconnected retained mesh")
    parent[0] = 0
    potential = turns_branch(angle[parent], angle)
    while not np.array_equal(parent, parent[parent]):
        potential = potential + potential[parent]
        parent = parent[parent]
    need(
        np.array_equal(potential[j] - potential[i], edge), "A retained surface has a winding cycle"
    )
    # Remove arbitrary changes in the reference branch after moving the axis.
    potential += turns_branch(angle[0, 0], angle[0])[None, :]
    keep = {}
    for r, c in vertices:
        need(0 <= r < height and 0 <= c < width, "Missing raw vertex")
        need(mask[min(r, height - 2), min(c, width - 2)], "Requested vertex is off retained quads")
        idx = int(np.searchsorted(active, r * width + c))
        need(idx < len(active) and active[idx] == r * width + c, "Vertex is disconnected")
        keep[r, c] = (angle[idx].copy(), potential[idx].copy())
    stats = dict(min_radius=float(np.min(radius)), max_quad_edge_turns=float(np.max(err)))
    return keep, stats


def solve(edges):
    """Return a witness for each connected component, with a free integer at its first patch."""
    graph = defaultdict(list)
    for row, a, b, offset in edges:
        graph[a].append((b, offset, row))
        graph[b].append((a, -offset, row))
    components = 0
    offsets = {}
    for start in sorted(graph):
        if start in offsets:
            continue
        components += 1
        offsets[start] = 0
        remaining = deque([start])
        while remaining:
            u = remaining.popleft()
            for v, delta, row in graph[u]:
                expected = offsets[u] + delta
                if v in offsets:
                    need(
                        offsets[v] == expected,
                        f"Conflicting winding cycle involving candidate row {row}",
                    )
                else:
                    offsets[v] = expected
                    remaining.append(v)
    return offsets, components


def verify(patches, anchors, axis):
    """Check only the proposed links, without inferring continuity across separate sheets."""
    import numpy as np

    requested = defaultdict(set)
    for a in anchors:
        for k in "ab":
            requested[a["patch_" + k]].add((a["i_" + k], a["j_" + k]))
    stats = []
    active = {}
    for name, vertices in requested.items():
        p = patches[name]
        xyz = p.zyxs.detach().cpu().numpy()[:, :, ::-1]
        active[name], summary = field(xyz, p._sampling_valid_quad_mask_np, vertices, axis)
        stats.append(summary)
    edges = []
    highest = 0.0
    for a in anchors:
        ua, ub = a["patch_a"], a["patch_b"]
        angle_a, branch_a = active[ua][a["i_a"], a["j_a"]]
        angle_b, branch_b = active[ub][a["i_b"], a["j_b"]]
        crossing = turns_branch(angle_a, angle_b)
        largest = float(np.max(abs(angle_b - angle_a + crossing)))
        need(largest < 0.25, f"Ambiguous link angle at row {a['row']}")
        highest = max(highest, largest)
        lift = a["steps"] + crossing + branch_a - branch_b
        need(np.all(lift == lift[0]), f"Axis-sensitive winding link at row {a['row']}")
        edges.append((a["row"], ua, ub, int(lift[0])))
    solution, n = solve(edges)
    need(all(solution[b] - solution[a] == v for _, a, b, v in edges), "Offset witness check failed")
    return dict(
        scope="Chosen rows and continuity within retained native patches. No external overlaps or labels.",
        equations=len(edges),
        components=n,
        independent_cycles=len(edges) - len(solution) + n,
        axis_shifts_xy=SHIFTS,
        min_radius=min(p["min_radius"] for p in stats),
        max_quad_edge_turns=max(p["max_quad_edge_turns"] for p in stats),
        max_link_angle_turns=highest,
        checks="All candidate equations and sampled grid adjacencies close for all five axis positions.",
    )

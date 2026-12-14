#!/usr/bin/env python3
"""Reproduce the #238 stack boundary and conflict counts without changing refs."""

import subprocess
import sys


MAIN = "89aee4c75d0fcfc61aec987359e27d28b3112d67"
WALL = "caa509e921e071d6bf28f5706c5544162b1552a2"
LAYOUT = "24f1703ba29d62fe10ea28a309749f61959ada3e"

TARGETS = {
    "#230": ("82329decb6ee7ae238042fa256ab4f87926cc8eb", 68),
    "#231": ("e213deff30a1def3612bed34a6605f02fb3816a1", 2),
    "#232": ("740a93f65554d3aea78f3887fbdc5ba7150bc407", 0),
    "#236": ("9a89aa829fca8bf29982ea04f6562b4abd1bd34e", 12),
    "review/dev": ("f778c5caa5facbd83a087724938d2beb121bf4ac", 15),
    "review/extras": ("f07604e28388bbe982323073aac00fa799fd7544", 16),
    "review/ai-receipt": ("0722af9b0fe23b54ffb787926a3d9858e15ddaad", 16),
    "review/proof-privacy": ("a8a4c23aab5ad4319a29e9134788130eb2d61f24", 16),
    "review/qq": ("8589308188324fb6b6bba083d3d15eeec86091f7", 16),
    "review/manual-refund": ("ce0173b891e9acc798feb57c6e3e65af7b1e99f2", 16),
    "review/manual-coupon": ("bf11453b745250df9af8fd2da0fd942212fa503d", 16),
    "review/focus-session": ("c0bfff9c425a4fc28d894793a5123146b6ca59f6", 16),
    "review/guest-migration": ("4b9cb1d56879118e3831b8e754716f356a27a7b2", 16),
    "review/mobile-fit": ("0fb4da41a97b8a457e907e0101f81b5b0265f262", 16),
}

EXACT_CONFLICTS = {
    "#231": {
        "web/public/previews/ai-neural.html",
        "web/src/assets/styles/ai-neural.css",
    },
    "#232": set(),
    "#236": {
        "web/src/assets/styles/home-redesign.css",
        "web/src/components/DesktopNav.vue",
        "web/src/components/SchoolHero.vue",
        "web/src/components/WorkspaceSection.vue",
        "web/src/main.js",
        "web/src/views/AdminView.vue",
        "web/src/views/DreamWallView.vue",
        "web/src/views/HomeView.vue",
        "web/src/views/MeView.vue",
        "web/src/views/StatsView.vue",
        "web/tests/dream-wall.test.js",
        "web/tests/school-hero.test.js",
    },
}


def git(*args, check=True):
    return subprocess.run(
        ["git", *args], check=check, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=False,
    )


def lines(*args):
    return git(*args).stdout.decode().splitlines()


def conflicts(left, right):
    result = git(
        "merge-tree", "--write-tree", "-z", "--name-only", "--no-messages",
        left, right, check=False,
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stderr.decode().strip())
    fields = [field.decode() for field in result.stdout.split(b"\0") if field]
    if not fields:
        raise RuntimeError("git merge-tree did not return a tree")
    return fields[1:]


def main():
    problems = []
    ancestor = git("merge-base", "--is-ancestor", WALL, LAYOUT, check=False)
    if ancestor.returncode != 0:
        problems.append("#238 no longer contains the fixed #237 tip")
    commits = len(lines("rev-list", f"{WALL}..{LAYOUT}"))
    main_paths = lines("diff", "--name-only", MAIN, LAYOUT)
    layout_paths = lines("diff", "--name-only", WALL, LAYOUT)
    if commits != 2:
        problems.append(f"expected 2 layout commits after #237, found {commits}")
    if len(main_paths) != 46:
        problems.append(f"expected 46 paths against main, found {len(main_paths)}")
    if len(layout_paths) != 36:
        problems.append(f"expected 36 layout-only paths, found {len(layout_paths)}")

    print(f"stack: #237 + {commits} layout commits")
    print(f"paths: main..#238={len(main_paths)}, #237..#238={len(layout_paths)}")
    for label, (ref, expected) in TARGETS.items():
        paths = conflicts(LAYOUT, ref)
        print(f"{label}: {len(paths)} conflict paths")
        for path in paths:
            print(f"  {path}")
        if len(paths) != expected:
            problems.append(f"{label}: expected {expected} conflicts, found {len(paths)}")
        if label in EXACT_CONFLICTS and set(paths) != EXACT_CONFLICTS[label]:
            missing = sorted(EXACT_CONFLICTS[label] - set(paths))
            added = sorted(set(paths) - EXACT_CONFLICTS[label])
            problems.append(f"{label}: conflict set changed; missing={missing}, added={added}")

    if problems:
        print("ERROR: " + "; ".join(problems), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

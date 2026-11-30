import json
import os
import re
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "gerardlke")
README_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md")
START_MARKER = "<!-- RECENT_ACTIVITY:START -->"
END_MARKER = "<!-- RECENT_ACTIVITY:END -->"
MAX_ITEMS = 5


def fetch_events(username: str) -> list:
    url = f"https://api.github.com/users/{username}/events/public?per_page=40"
    headers = {
        "User-Agent": f"{username}-readme-updater",
        "Accept": "application/vnd.github+json",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def truncate(text: str, limit: int = 72) -> str:
    clean = " ".join(text.strip().splitlines()[:1]).strip()
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3].rstrip() + "..."


def format_events(events: list) -> list[str]:
    lines = []
    seen = set()
    sorted_events = sorted(events, key=lambda e: e.get("created_at", ""), reverse=True)

    for ev in sorted_events:
        repo = ev.get("repo", {}).get("name", "")
        if not repo or repo.lower() == f"{USERNAME.lower()}/{USERNAME.lower()}":
            continue

        ev_type = ev.get("type", "")
        date_str = ev.get("created_at", "")[:10]
        payload = ev.get("payload", {})
        repo_link = f"[{repo}](https://github.com/{repo})"
        entry = None
        dedupe_key = None

        if ev_type == "PullRequestEvent":
            pr = payload.get("pull_request", {})
            action = payload.get("action", "")
            number = pr.get("number") or payload.get("number")
            title = truncate(pr.get("title", "")) if pr.get("title") else ""
            merged = pr.get("merged", False)
            if action == "closed" and merged:
                verb = "Merged"
            elif action == "opened":
                verb = "Opened"
            elif action == "closed":
                verb = "Closed"
            else:
                continue

            dedupe_key = ("pr", repo, number)
            pr_url = pr.get("html_url") or f"https://github.com/{repo}/pull/{number}"
            pr_label = f"[#{number}]({pr_url})" if number else "PR"
            suffix = f": {title}" if title else ""
            entry = f"- `{date_str}` &nbsp; {verb} {pr_label} in **{repo_link}**{suffix}"

        elif ev_type == "PushEvent":
            dedupe_key = ("push", date_str, repo)
            commits = payload.get("commits", [])
            msg = ""
            for c in reversed(commits):
                m = c.get("message", "")
                if m and not m.lower().startswith("merge "):
                    msg = truncate(m)
                    break
            suffix = f": {msg}" if msg else ""
            entry = f"- `{date_str}` &nbsp; Pushed to **{repo_link}**{suffix}"

        elif ev_type == "ReleaseEvent" and payload.get("action") == "published":
            rel = payload.get("release", {})
            tag = rel.get("tag_name", "")
            dedupe_key = ("release", repo, tag)
            entry = f"- `{date_str}` &nbsp; Released `{tag}` on **{repo_link}**"

        elif ev_type == "CreateEvent" and payload.get("ref_type") == "repository":
            dedupe_key = ("create", repo)
            entry = f"- `{date_str}` &nbsp; Created repository **{repo_link}**"

        if entry and dedupe_key not in seen:
            seen.add(dedupe_key)
            lines.append(entry)
            if len(lines) >= MAX_ITEMS:
                break

    return lines


def update_readme(lines: list[str]) -> bool:
    with open(README_PATH, "r", encoding="utf-8") as f:
        content = f.read()

    if START_MARKER not in content or END_MARKER not in content:
        raise RuntimeError("Activity markers not found in README.md")

    if lines:
        body = "\n".join(lines)
    else:
        body = f"- No recent public activity found for [{USERNAME}](https://github.com/{USERNAME})."

    replacement = f"{START_MARKER}\n{body}\n\n<sub>Auto-updated via GitHub Actions</sub>\n{END_MARKER}"

    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        flags=re.DOTALL,
    )
    new_content = pattern.sub(replacement, content, count=1)

    if new_content == content:
        return False

    with open(README_PATH, "w", encoding="utf-8") as f:
        f.write(new_content)
    return True


def main() -> None:
    events = fetch_events(USERNAME)
    lines = format_events(events)
    changed = update_readme(lines)
    print(f"Fetched {len(events)} events, wrote {len(lines)} lines (changed={changed}).")


if __name__ == "__main__":
    main()

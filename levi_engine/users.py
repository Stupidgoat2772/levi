"""Local user registry and personal notebooks.

The registry is a small JSON table at ``data/users.json``.  It is *not* an
authentication database: there are no passwords, API keys, or session tokens
in it.  Identity is resolved from the process environment or the operating
system, so a secret never has to pass through an LLM prompt.

Each user can have one Markdown notebook under ``data/users/``.  The notebook
is ordinary study Markdown: ``##`` sections are indexed by the Sefirot
scanner, and every explicit scripture reference becomes a verse anchor.  That
is how personal context and the study threads a person walked through with
Levi become part of the same relational web.
"""
from __future__ import annotations

import getpass
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from .config import DATA_DIR, DEFAULT_USER_ID, ROOT, USER_DIR, USERS_PATH


class UserError(ValueError):
    """Raised when a registry or an explicitly requested user is invalid."""


def _registry_path(path=None) -> Path:
    return Path(path) if path is not None else Path(USERS_PATH)


def _user_dir(path=None) -> Path:
    return Path(path) if path is not None else Path(USER_DIR)


def _default_registry() -> dict:
    uid = str(DEFAULT_USER_ID or "damian").strip() or "damian"
    notebook = _user_dir() / f"{uid}.md"
    try:
        notebook_value = str(notebook.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        notebook_value = str(notebook.resolve())
    return {
        "version": 1,
        "default_user": uid,
        "users": {
            uid: {
                "id": uid,
                "display_name": "Damian" if uid == "damian" else uid.title(),
                "aliases": ["me", "owner"] if uid == "damian" else [],
                "notebook": notebook_value,
                "role": "owner",
                "active": True,
                "created": "2026-10-23",
            }
        },
    }


def ensure_registry(path=None) -> dict:
    """Read the JSON table, creating the default Damian table if absent."""
    p = _registry_path(path)
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(_default_registry(), ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    return load_registry(p)


def load_registry(path=None) -> dict:
    """Load and normalize the user table.

    ``users`` may be a mapping keyed by id or a list of records.  The returned
    mapping is always keyed by the canonical id.
    """
    p = _registry_path(path)
    if not p.exists():
        return _default_registry()
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise UserError(f"cannot read user registry {p}: {exc}") from exc
    if not isinstance(raw, dict):
        raise UserError(f"user registry must be a JSON object: {p}")

    source = raw.get("users") or {}
    if isinstance(source, list):
        source = {
            str(item.get("id") or "").strip(): item
            for item in source
            if isinstance(item, dict) and str(item.get("id") or "").strip()
        }
    if not isinstance(source, dict):
        raise UserError(f"user registry 'users' must be an object or list: {p}")

    users: dict[str, dict] = {}
    for key, item in source.items():
        if not isinstance(item, dict):
            continue
        uid = str(item.get("id") or key or "").strip()
        if not uid:
            continue
        aliases = item.get("aliases") or []
        if isinstance(aliases, str):
            aliases = [aliases]
        aliases = [str(a).strip() for a in aliases if str(a).strip()]
        notebook = str(item.get("notebook") or f"data/users/{uid}.md").strip()
        users[uid] = {
            "id": uid,
            "display_name": str(item.get("display_name") or uid.title()).strip(),
            "aliases": aliases,
            "notebook": notebook,
            "role": str(item.get("role") or "reader").strip(),
            "active": bool(item.get("active", True)),
            "created": str(item.get("created") or "").strip(),
            "meta": item.get("meta") if isinstance(item.get("meta"), dict) else {},
        }
    if not users:
        raise UserError(f"user registry has no users: {p}")
    default = str(raw.get("default_user") or DEFAULT_USER_ID or "").strip()
    if default not in users:
        raise UserError(f"default user '{default}' is not in {p}")
    return {
        "version": int(raw.get("version") or 1),
        "default_user": default,
        "users": users,
        "path": str(p.resolve()),
    }


def _lookup(registry: dict, value: str | None) -> dict | None:
    wanted = str(value or "").strip().lower()
    if not wanted:
        return None
    for user in registry["users"].values():
        keys = [user["id"], user["display_name"], *user.get("aliases", [])]
        if any(str(key).strip().lower() == wanted for key in keys):
            return user
    return None


def _notebook_path_for(record: dict) -> Path:
    raw = Path(str(record.get("notebook") or "")).expanduser()
    path = raw if raw.is_absolute() else ROOT / raw
    path = path.resolve()
    allowed = [ROOT.resolve(), Path(DATA_DIR).resolve(), _user_dir().resolve()]
    if not any(path == root or root in path.parents for root in allowed):
        raise UserError(f"user notebook escapes the Levi data roots: {path}")
    return path


def _public(record: dict, resolved_by: str, warnings: list[str] | None = None) -> dict:
    warnings = warnings or []
    path = _notebook_path_for(record)
    try:
        relative = str(path.relative_to(ROOT.resolve()))
    except ValueError:
        relative = str(path)
    out = {
        "ok": True,
        "id": record["id"],
        "display_name": record["display_name"],
        "aliases": list(record.get("aliases") or []),
        "role": record.get("role") or "reader",
        "active": bool(record.get("active", True)),
        "notebook": str(path),
        "notebook_rel": relative,
        "notebook_exists": path.exists(),
        "resolved_by": resolved_by,
    }
    if warnings:
        out["warning"] = " ".join(warnings)
    return out


def resolve_user(explicit: str | None = None, registry: dict | None = None,
                 environ: dict | None = None, os_user: str | None = None,
                 strict: bool = False) -> dict:
    """Resolve the current local user without asking an LLM for a key.

    Precedence:

    1. an explicitly supplied id (trusted server-side caller),
    2. ``LEVI_USER`` / ``LEVI_USER_ID`` in the process environment,
    3. the operating-system account name,
    4. the registry's ``default_user`` (Damian by default).

    No password, token, or key is read or returned.  Unknown explicit ids are
    rejected when ``strict`` is true; an unknown environment value falls back
    to the default with a visible warning unless ``LEVI_USER_STRICT`` is set.
    """
    reg = registry or ensure_registry()
    warnings: list[str] = []
    env = os.environ if environ is None else environ

    if explicit:
        found = _lookup(reg, explicit)
        if found:
            return _public(found, "explicit")
        message = f"explicit user '{explicit}' is not in the registry"
        if strict:
            raise UserError(message)
        warnings.append(message + "; using the default user.")

    env_user = env.get("LEVI_USER") or env.get("LEVI_USER_ID")
    if env_user:
        found = _lookup(reg, env_user)
        if found:
            return _public(found, "env")
        message = f"LEVI_USER='{env_user}' is not in the registry"
        if strict or str(env.get("LEVI_USER_STRICT", "")).lower() in ("1", "true", "yes"):
            raise UserError(message)
        warnings.append(message + "; using the default user.")

    account = os_user
    if account is None:
        account = env.get("USER") or env.get("LOGNAME")
    if not account:
        try:
            account = getpass.getuser()
        except Exception:
            account = ""
    if account:
        found = _lookup(reg, account)
        if found:
            return _public(found, "os", warnings)

    default = reg["users"].get(reg["default_user"])
    if not default:
        raise UserError(f"default user not found: {reg['default_user']}")
    return _public(default, "default", warnings)


def current_user() -> dict:
    return resolve_user()


def current_user_id() -> str:
    return current_user()["id"]


def list_users(registry: dict | None = None) -> list[dict]:
    reg = registry or ensure_registry()
    return [
        {
            "id": user["id"],
            "display_name": user["display_name"],
            "aliases": list(user.get("aliases") or []),
            "role": user.get("role") or "reader",
            "active": bool(user.get("active", True)),
            "notebook_rel": str(user.get("notebook") or ""),
        }
        for user in reg["users"].values()
    ]


def get_user(user_id: str, registry: dict | None = None) -> dict | None:
    reg = registry or ensure_registry()
    found = _lookup(reg, user_id)
    return _public(found, "lookup") if found else None


def notebook_path(user: dict | str | None = None) -> Path:
    if isinstance(user, dict):
        return _notebook_path_for(user)
    if user:
        found = get_user(str(user))
        if not found:
            raise UserError(f"user not found: {user}")
        return _notebook_path_for(found)
    return _notebook_path_for(resolve_user())


def notebook_template(user: dict) -> str:
    name = user.get("display_name") or user["id"]
    uid = user["id"]
    return (
        f"# {name} — user notebook\n\n"
        f"<!-- levi:user {uid} -->\n"
        "This is Levi's personal context file for this user. It is not doctrine and it is not\n"
        "a public profile. It is indexed into Sefirot: each `##` section is a memory chunk,\n"
        "and every explicit scripture reference becomes a verse anchor in the relational web.\n"
        "Record only what the user confirms. Do not invent personal facts.\n\n"
        "## Profile\n\n"
        f"- Name: {name}\n"
        f"- Local user id: `{uid}`\n"
        f"- Default local user: {'yes' if uid == str(DEFAULT_USER_ID) else 'no'}\n\n"
        "## Personal context\n\n"
        "_No verified personal context recorded yet._\n\n"
        "## Study history\n\n"
        "_No study sessions recorded yet. A dated `###` entry may cite scripture; those\n"
        "references are indexed and appear in the verse mesh._\n"
    )


def ensure_notebook(user: dict | str | None = None) -> dict:
    """Create the user's Markdown notebook if it does not exist."""
    record = user if isinstance(user, dict) else resolve_user(explicit=user, strict=True)
    path = _notebook_path_for(record)
    created = False
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(notebook_template(record), encoding="utf-8")
        created = True
    return {"ok": True, "path": str(path), "created": created,
            "user_id": record["id"], "text": path.read_text(encoding="utf-8")}


def read_notebook(user: dict | str | None = None, ensure: bool = False) -> dict:
    record = user if isinstance(user, dict) else resolve_user(explicit=user, strict=True)
    if ensure:
        ensured = ensure_notebook(record)
        path = Path(ensured["path"])
    else:
        path = _notebook_path_for(record)
    exists = path.exists()
    return {
        "ok": True,
        "user_id": record["id"],
        "display_name": record["display_name"],
        "path": str(path),
        "exists": exists,
        "text": path.read_text(encoding="utf-8") if exists else "",
        "bytes": path.stat().st_size if exists else 0,
    }


def _sanitize_heading(value: str, fallback: str) -> str:
    text = " ".join(str(value or "").split()).strip().lstrip("#").strip()
    return text or fallback


def _sanitize_body(value: str) -> str:
    """Keep user prose inside its section; never let it create a new ``##``."""
    text = str(value or "").replace("\r\n", "\n").strip()
    return re.sub(r"(?m)^(#{1,2})[ \t]+", r"### ", text)


def _section_bounds(lines: list[str], section: str) -> tuple[int, int] | None:
    target = section.strip().lower()
    for idx, line in enumerate(lines):
        match = re.match(r"^##[ \t]+(.+?)[ \t]*#*[ \t]*$", line)
        if not match or match.group(1).strip().lower() != target:
            continue
        end = len(lines)
        for j in range(idx + 1, len(lines)):
            if re.match(r"^##[ \t]+", lines[j]):
                end = j
                break
        return idx, end
    return None


def append_notebook(user: dict | str | None, text: str, section: str = "Personal context",
                    title: str = "", refs=(), tags=(), conn=None) -> dict:
    """Append one dated entry to the user's Markdown notebook.

    The entry is a ``###`` subsection, so it stays inside its ``##`` section.
    The notebook is not scanned here; call :func:`remember` or
    ``sefirot.scan_user_notebook`` when the index should be refreshed.
    """
    record = user if isinstance(user, dict) else resolve_user(explicit=user, strict=True)
    body = _sanitize_body(text)
    if not body:
        raise UserError("notebook entry text is required")
    section = _sanitize_heading(section, "Personal context")
    title = _sanitize_heading(title, "") if title else ""
    if isinstance(refs, str):
        refs = [refs]
    refs = [str(r).strip() for r in (refs or []) if str(r).strip()]
    if isinstance(tags, str):
        tags = [tags]
    tags = [str(t).strip() for t in (tags or []) if str(t).strip()]

    ensured = ensure_notebook(record)
    path = Path(ensured["path"])
    current = path.read_text(encoding="utf-8")
    lines = current.splitlines()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    heading = f"### {stamp}" + (f" — {title}" if title else "")
    block = [heading, "", body]
    if refs:
        block += ["", "Refs: " + "; ".join(refs)]
    if tags:
        block += ["", "Tags: " + ", ".join(tags)]

    bounds = _section_bounds(lines, section)
    if bounds is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [f"## {section}", ""] + block + [""]
    else:
        idx, end = bounds
        existing = "\n".join(lines[idx + 1:end]).strip()
        placeholder = bool(re.fullmatch(r"_.*?_", existing, flags=re.S))
        if not existing or placeholder:
            lines = lines[:idx + 1] + [""] + block + [""] + lines[end:]
        else:
            prefix = lines[:end]
            while prefix and not prefix[-1].strip():
                prefix.pop()
            lines = prefix + [""] + block + [""] + lines[end:]
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return {
        "ok": True,
        "user_id": record["id"],
        "path": str(path),
        "section": section,
        "title": title,
        "refs": refs,
        "tags": tags,
        "stamp": stamp,
        "bytes": path.stat().st_size,
    }


def remember(user: dict | str | None, text: str, section: str = "Personal context",
             title: str = "", refs=(), tags=(), conn=None) -> dict:
    """Append a notebook entry and immediately re-index it into Sefirot."""
    record = user if isinstance(user, dict) else resolve_user(explicit=user, strict=True)
    result = append_notebook(record, text, section=section, title=title,
                             refs=refs, tags=tags)
    from . import sefirot  # local import avoids a module cycle
    scan = sefirot.scan_user_notebook(record, conn=conn)
    result["scan"] = scan
    return result


def whoami(user: dict | None = None) -> dict:
    record = user or resolve_user()
    path = _notebook_path_for(record)
    indexed = False
    thread_id = None
    try:
        from . import query
        c = query.conn()
        row = c.execute(
            "SELECT id FROM sefirot_nodes WHERE kind='study' AND source_path=? AND archived=0",
            (str(path.resolve()),),
        ).fetchone()
        if row:
            indexed = True
            thread_id = int(row["id"])
    except Exception:
        pass
    out = dict(record)
    out.update({
        "notebook": str(path),
        "notebook_exists": path.exists(),
        "notebook_indexed": indexed,
        "notebook_thread_id": thread_id,
    })
    return out

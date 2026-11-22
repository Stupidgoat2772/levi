# User notebooks

`data/users.json` is the local user table. It contains identity and notebook
metadata only: no passwords, API keys, or session tokens belong here.

```json
{
  "default_user": "damian",
  "users": {
    "damian": {
      "id": "damian",
      "display_name": "Damian",
      "aliases": ["me", "owner"],
      "notebook": "data/users/damian.md",
      "role": "owner",
      "active": true
    }
  }
}
```

Each user may have one Markdown notebook. The notebook is for personal context
and for the study threads that the user and Levi walked through together. It is
ordinary study Markdown, so the Sefirot scanner indexes it:

- each `##` heading is a section (a memory chunk);
- a `###` heading stays inside its parent section;
- explicit scripture citations become verse anchors;
- `mesh` can then attach the memory to its verses and follow Bible
  cross-references outward.

Levi writes dated `###` entries under a section. It must record only what the
user confirms, and it must not treat the notebook as doctrine or as a public
profile. A user message such as “remember this” is enough to justify an entry;
unrequested sensitive details are not.

## Identity without a key

The local backend resolves the user on its own:

1. a trusted server-side explicit id (used by the HTTP API only when
   `LEVI_TRUST_USER_HEADER=1`);
2. `LEVI_USER` or `LEVI_USER_ID`;
3. the operating-system account name;
4. the registry's `default_user` (Damian).

No secret is placed in an LLM prompt. `bin/levi whoami` and the MCP tool
`levi_whoami` show the resolved identity. The MCP initialize instructions also
name the current user at session start.

### Identity options considered

- **Ambient local identity (chosen).** The OS account or `LEVI_USER` names the
  user. Nothing is typed into chat and no secret is stored.
- **Trusted gateway header.** An authenticated local proxy or Ritual server
  validates the account and passes the user id server-side. The browser never
  sets it directly, and `LEVI_TRUST_USER_HEADER=1` is only safe behind that
  gateway.
- **Unix socket peer credentials.** A local daemon can read `SO_PEERCRED` and
  use the OS uid, avoiding a header entirely.
- **OS keyring or a per-install token.** A keyring entry can prove a persistent
  local session without putting the secret in a prompt.
- **Passkeys / WebAuthn or OAuth for Ritual accounts.** The website
  authenticates its own accounts, then passes the authenticated user id to Levi
  on the server side. This is the intended multi-user path.
- **mTLS client certificates.** Suitable for machine-to-machine clients, not
  for a local CLI.

Do not compare a password or shared key pasted into chat, let a browser set
`X-Levi-User` directly, or let the LLM choose an identity. Those cross the
trust boundary in the wrong direction.

Later, the Ritual website should authenticate its own accounts and pass the
authenticated user id to Levi server-side. The browser and the LLM should never
supply an identity header directly.

## Commands

```bash
bin/levi whoami
bin/levi user show
bin/levi user remember "Damian is working through the bread discourse." \
  --section "Study history" --title "Bread discourse" --ref "John 6:35"
bin/levi sefirot scan          # also re-indexes registered notebooks
bin/levi sefirot mesh "John 6:35"
```

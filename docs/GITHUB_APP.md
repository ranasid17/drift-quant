# Bot-authored pull requests

The `drift-quant-agent` GitHub App opens and maintains PRs under its bot identity.
ranasid17 reviews and merges them. Git commits and pushes continue through the
existing signed-commit setup; the app receives no write access to repository
contents, workflows, checks, administration or merge-rule bypass.

## One-time GitHub registration

Register a private app owned by ranasid17 with webhooks disabled and no OAuth,
device flow, redirect URI, setup URL, organization or account permissions.
Grant only repository Contents read, Issues write, Pull requests write, and
mandatory Metadata read. Install on selected repositories: drift-quant only.
Download a private key from the app settings and note the App ID.

The helper requires Python 3.15, GitHub CLI and OpenSSL. No new Python packages,
server, scheduled job, OpenAI API key or GitHub Actions secret is required.

```sh
conda activate drift
cd /Users/sidrana/Projects/drift
chmod 600 /absolute/path/to/downloaded-app-key.pem
python scripts/github_app.py configure --app-id APP_ID --private-key /absolute/path/to/downloaded-app-key.pem
python scripts/github_app.py status
```

Configure validates the app owner/permissions and selected-repository installation,
mints a token restricted to Drift, verifies its repository list, and revokes it
before storing credentials. It refuses to overwrite existing credentials. App
configuration and the copied PEM live only in `~/.config/drift/github-app/`
(directory 0700, files 0600). After successful configuration/status validation,
remove the original downloaded PEM copy, retaining the protected copy. Never
commit, upload or paste the PEM or an installation token into a PR, issue or chat.

## Publish as the bot

Push the signed branch with the normal Git setup, then:

```sh
python scripts/github_app.py gh pr create --base main --head codex/example --title 'Concrete change' --body-file /private/tmp/pr-description.md --draft
python scripts/github_app.py gh pr edit PR_NUMBER --add-reviewer ranasid17
```

Use `Closes #ISSUE` in the body to create a verified Development link. For work
spanning multiple PRs, the final completion PR closes the implementation issue;
use a dedicated bounded issue for each independently accepted packet. Add the PR
to Project 3 using the owner's existing CLI authentication, and attach it to the
Codex chat. Personal-project management and administrator changes continue under
the owner identity; never give the app broader access to solve a project-field
permission error.

The helper scopes a fresh installation token to Drift and the exact approved
permissions for each invocation, sets GH_TOKEN only for that child gh process,
and revokes the token afterward. It never changes gh's saved login, writes a token
to disk, or exposes it through command-line arguments. GitHub API redirects are
blocked and gh debug/tracing and alternate-host socket settings are removed.
Approved commands cover PR/issue creation, editing and inspection; review,
approval, merge, arbitrary API, auth and administration commands are excluded.

If setup/credential verification fails, the command stops with a sanitized error;
there is no fallback to publishing as the owner. If token revocation fails after
a successful publication, inspect the existing PR before retrying creation (the
PR may already exist). Installation tokens also have GitHub's own expiration.

## Acceptance and recovery

Offline tests verify actual RS256 signing, bounded JWT lifetime, private-file and
symlink restrictions, repository/permission boundaries, token revocation, safe
errors and isolation from the owner login. Full offline tests and GitHub CI must
pass. These do not prove the external app is configured: separately verify live
`status`, bot authorship, requested human review, Development linkage and fresh CI
on a small draft PR. Do not claim the identity switch complete until these pass.

The app has no merge bypass. Existing technical gates remain mandatory and the
human approves/merges. Suspending the app installation or revoking its private key
in GitHub disables bot publication; the owner's existing CLI access remains.

Official references:
- https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-using-url-parameters
- https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-json-web-token-jwt-for-a-github-app
- https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app

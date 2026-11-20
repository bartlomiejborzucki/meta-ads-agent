# Agent guidance

Contributor rules live in [CONTRIBUTING.md](CONTRIBUTING.md); follow them for all changes. Report vulnerabilities as described in [SECURITY.md](SECURITY.md).

- GitHub scanning: CodeQL code scanning runs in GitHub's default setup (no workflow file) on `master`, pull requests to it, and weekly; secret scanning blocks pushes containing secrets. Check open alerts with `gh api repos/bartlomiejborzucki/meta-ads-agent/code-scanning/alerts` and `.../dependabot/alerts` before a release.

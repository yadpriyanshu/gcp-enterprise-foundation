# Contributing

Nobody pushes to `main` directly. Every change goes through a pull request.

## Make a change

1. Fork the repository, or create a branch if you have write access.
2. Install the pinned tools and run the checks. They need no cloud access:

   ```bash
   make tools
   make check
   ```

3. Open a pull request against `main` and fill in the template.
4. Resolve every review comment. A new push dismisses earlier approvals.

A pull request can merge when:

- the `python`, `terraform` and `scan` checks pass on an up-to-date branch
- a [code owner](.github/CODEOWNERS) has approved it. Pull requests merged by the code owner need no separate approval
- all conversations are resolved

Pull requests are squashed into one commit, so give yours a clear title. For outside contributors, a maintainer must approve each workflow run first.

## Rules

- Never commit credentials, Terraform state, plan files or customer data.
- Pin every GitHub Action to a full commit SHA.
- Explain any new permission, and add a test of what remains denied.
- Discuss large changes in an issue first.

Report security problems [privately](SECURITY.md), not in an issue.
